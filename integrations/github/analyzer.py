from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx

# STRICT SECURITY RULE: Never read, inspect, or transmit .env files or credential files.
_FORBIDDEN_FILE_PATTERNS = (".env", ".pem", ".key", "id_rsa", "credentials.json", "secrets.")

_INSPECTABLE_FILES = {
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "setup.py",
    "vercel.json",
    "dockerfile",
    "streamlit_app.py",
    "app.py",
    "main.py",
    "config.toml",
}

_MODEL_ID_REGEX = re.compile(
    r"\b(gpt-4o-mini|gpt-4o|gpt-4-turbo|gpt-3\.5-turbo|claude-3-5-sonnet[^\s'\"`]*|"
    r"claude-3-5-haiku[^\s'\"`]*|claude-3-opus[^\s'\"`]*|gemini-2\.5-pro|gemini-2\.0-flash|"
    r"gemini-1\.5-pro|gemini-1\.5-flash|llama-3\.3-70b[^\s'\"`]*|mistral-small[^\s'\"`]*)\b"
)


def is_forbidden_file(filename: str) -> bool:
    name = filename.lower().split("/")[-1]
    return any(name == p or name.startswith(p) or name.endswith(p) for p in _FORBIDDEN_FILE_PATTERNS)


def analyze_repository_files(files: dict[str, str], repo_url: str = "") -> dict[str, Any]:
    """Inspect permitted dependency/config/code file contents (never .env or secrets)."""
    safe_files = {path: content for path, content in files.items() if not is_forbidden_file(path)}
    paths_lower = [p.lower() for p in safe_files.keys()]
    combined_lower = "\n".join(safe_files.values()).lower()
    combined_raw = "\n".join(safe_files.values())

    # Language detection
    if any(p.endswith(".py") or p.endswith("pyproject.toml") or p.endswith("requirements.txt") for p in paths_lower):
        language = "Python"
    elif any(p.endswith(".ts") or p.endswith(".tsx") for p in paths_lower):
        language = "TypeScript"
    elif any(p.endswith(".js") or p.endswith("package.json") for p in paths_lower):
        language = "JavaScript"
    else:
        language = "unknown"

    # Framework detection
    framework = "unknown"
    if "streamlit" in combined_lower:
        framework = "Streamlit"
    elif "fastapi" in combined_lower:
        framework = "FastAPI"
    elif "next" in combined_lower and any("package.json" in p for p in paths_lower):
        framework = "Next.js"
    elif "flask" in combined_lower:
        framework = "Flask"
    elif "express" in combined_lower:
        framework = "Express"

    # AI library detection
    ai_libs = []
    for label, token in (
        ("OpenAI SDK", "openai"),
        ("Anthropic SDK", "anthropic"),
        ("Google Gemini SDK", "google-genai"),
        ("Google GenerativeAI", "google.generativeai"),
        ("LangChain", "langchain"),
        ("LangGraph", "langgraph"),
        ("LiteLLM", "litellm"),
        ("Vercel AI SDK", '"ai"'),
    ):
        if token in combined_lower:
            ai_libs.append(label)

    # Observability detection
    obs_libs = []
    for label, token in (
        ("OpenTelemetry", "opentelemetry"),
        ("Sentry", "sentry"),
        ("LangSmith", "langsmith"),
        ("Langfuse", "langfuse"),
        ("Sentinel SDK", "sentinel_sdk"),
        ("Sentinel TS SDK", "@sentinel/sdk"),
    ):
        if token in combined_lower:
            obs_libs.append(label)

    # Deployment target detection
    deployment = "unknown"
    if any("vercel.json" in p for p in paths_lower) or "vercel" in combined_lower:
        deployment = "Vercel"
    elif framework == "Streamlit":
        deployment = "Streamlit Cloud"
    elif any("dockerfile" in p for p in paths_lower):
        deployment = "Docker"
    elif "render.yaml" in " ".join(paths_lower):
        deployment = "Render"

    # Model identifier hints (never treated as proof of live usage!)
    model_ids = sorted(set(_MODEL_ID_REGEX.findall(combined_raw)))

    has_sentinel = any(x in obs_libs for x in ("Sentinel SDK", "Sentinel TS SDK", "OpenTelemetry"))
    has_health = "/health" in combined_lower or "healthz" in combined_lower

    setup_status = [
        {
            "item": "Runtime instrumentation",
            "configured": has_sentinel,
            "note": "Sentinel SDK or OpenTelemetry detected." if has_sentinel else "Not yet configured — install Sentinel SDK or OTLP exporter.",
        },
        {
            "item": "Model usage telemetry",
            "configured": False,
            "note": "Awaiting live runtime telemetry (configured model names in code are never treated as proof of live usage).",
        },
        {
            "item": "Application health endpoint",
            "configured": has_health,
            "note": "Health endpoint reference detected." if has_health else "No /health or /healthz endpoint detected.",
        },
    ]

    summary = (
        f"Detected {framework} ({language}) targeting {deployment}. "
        f"AI integrations: {', '.join(ai_libs) if ai_libs else 'none detected'}. "
        f"Model hints: {', '.join(model_ids) if model_ids else 'none detected'}."
    )

    return {
        "repo_url": repo_url,
        "language": language,
        "framework": framework,
        "ai_libraries": ai_libs,
        "model_identifiers": model_ids,
        "deployment_target": deployment,
        "observability_libs": obs_libs,
        "setup_status": setup_status,
        "summary": summary,
    }


def parse_github_repo_slug(repo_url: str) -> str | None:
    cleaned = (repo_url or "").strip().rstrip("/").removesuffix(".git")
    m = re.search(r"github\.com[:/]([^/]+/[^/]+)$", cleaned)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", cleaned):
        return cleaned
    return None


async def fetch_and_analyze_github_repo(repo_url: str, token: str = "") -> dict[str, Any]:
    """Fetch read-only repository file metadata & dependency manifests via GitHub REST API."""
    slug = parse_github_repo_slug(repo_url)
    if not slug:
        # Local filesystem analysis fallback (explicitly skips .env & secrets).
        path = Path(repo_url)
        if path.exists() and path.is_dir():
            files: dict[str, str] = {}
            for p in path.rglob("*"):
                if not p.is_file() or is_forbidden_file(p.name):
                    continue
                if any(part in ("node_modules", ".git", ".venv", "__pycache__") for part in p.parts):
                    continue
                if p.name.lower() in _INSPECTABLE_FILES or p.suffix in (".py", ".ts", ".tsx", ".js"):
                    try:
                        if p.stat().st_size < 100_000:
                            files[str(p.relative_to(path))] = p.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                if len(files) >= 40:
                    break
            return analyze_repository_files(files, repo_url=repo_url)
        return analyze_repository_files({}, repo_url=repo_url)

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Sentinel-Repo-Analyzer/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    files = {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"https://api.github.com/repos/{slug}/contents", headers=headers)
        if resp.is_success:
            for item in resp.json():
                name = item.get("name", "")
                if item.get("type") != "file" or is_forbidden_file(name):
                    continue
                if name.lower() in _INSPECTABLE_FILES and item.get("download_url"):
                    fresp = await client.get(item["download_url"], headers=headers)
                    if fresp.is_success and len(fresp.text) < 100_000:
                        files[name] = fresp.text
    return analyze_repository_files(files, repo_url=repo_url)


def parse_github_deployment_webhook(payload: dict[str, Any], event_type: str) -> dict[str, Any] | None:
    if event_type == "deployment_status":
        dep = payload.get("deployment") or {}
        st = payload.get("deployment_status") or {}
        return {
            "environment": dep.get("environment", "production"),
            "version": str(dep.get("ref") or dep.get("sha", "")[:8]),
            "commit_sha": str(dep.get("sha") or ""),
            "git_ref": str(dep.get("ref") or ""),
            "source": "github",
            "status": str(st.get("state") or "succeeded"),
            "url": str(st.get("environment_url") or st.get("target_url") or ""),
            "extra_metadata": {"creator": (dep.get("creator") or {}).get("login", "")},
        }
    if event_type == "push":
        return {
            "environment": "production" if str(payload.get("ref", "")).endswith(("main", "master")) else "staging",
            "version": str(payload.get("after") or "")[:8],
            "commit_sha": str(payload.get("after") or ""),
            "git_ref": str(payload.get("ref") or ""),
            "source": "github",
            "status": "pushed",
            "url": str(payload.get("compare") or ""),
            "extra_metadata": {"pusher": (payload.get("pusher") or {}).get("name", "")},
        }
    return None
