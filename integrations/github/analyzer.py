from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx

from packages.core.config import get_settings

# STRICT SECURITY RULE: Never read, inspect, or transmit .env files or credential files.
_FORBIDDEN_FILE_PATTERNS = (".env", ".pem", ".key", "id_rsa", "credentials.json", "secrets.")

_INSPECTABLE_FILES = {
    "requirements.txt",
    "pyproject.toml",
    "poetry.lock",
    "uv.lock",
    "package.json",
    "setup.py",
    "vercel.json",
    "render.yaml",
    "dockerfile",
    "streamlit_app.py",
    "app.py",
    "main.py",
    "llm.py",
    "model.py",
    "models.py",
    "chains.py",
    "agent.py",
    "config.py",
    "server.js",
    "server.ts",
    "index.ts",
    "index.tsx",
    "route.ts",
    "next.config.mjs",
    "next.config.ts",
    "config.toml",
}

_SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next"}

_MODEL_ID_REGEX = re.compile(
    r"\b(openai/gpt-oss-(?:120b|20b)|gpt-4\.1[^\s'\"`]*|gpt-4o-mini|gpt-4o|gpt-4-turbo|gpt-3\.5-turbo|o3-mini|o1-mini|"
    r"claude-3-5-sonnet[^\s'\"`]*|claude-3-5-haiku[^\s'\"`]*|claude-3-opus[^\s'\"`]*|"
    r"gemini-2\.5-pro|gemini-2\.5-flash|gemini-2\.0-flash|gemini-1\.5-pro|gemini-1\.5-flash|"
    r"llama-3\.3-70b[^\s'\"`]*|llama-3\.1-8b[^\s'\"`]*|mixtral-8x7b[^\s'\"`]*|"
    r"deepseek-[a-z0-9\-]+|mistral-small[^\s'\"`]*)\b"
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

    # Strip HuggingFace/Groq model-slug prefixes like "openai/gpt-oss-20b" so they don't falsely trigger "OpenAI SDK".
    lib_scan_lower = re.sub(r"openai/gpt-oss-(?:120b|20b)\b", "gpt-oss", combined_lower)

    # AI library detection
    ai_libs = []
    for label, token in (
        ("OpenAI SDK", "openai"),
        ("Anthropic SDK", "anthropic"),
        ("Groq SDK", "groq"),
        ("Google Gemini SDK", "google-genai"),
        ("Google GenerativeAI", "google.generativeai"),
        ("Cohere SDK", "cohere"),
        ("DeepSeek", "deepseek"),
        ("LangChain", "langchain"),
        ("LangGraph", "langgraph"),
        ("LiteLLM", "litellm"),
        ("Vercel AI SDK", '"ai"'),
    ):
        if token in lib_scan_lower:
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
    """Fetch read-only repository file metadata & dependency manifests via GitHub REST API.

    Uses the recursive Git tree API so nested repos (src/, app/, backend/, etc.) are inspected.
    Local filesystem fallback is strictly disabled in production.
    """
    slug = parse_github_repo_slug(repo_url)
    if not slug:
        # Local filesystem analysis fallback (development/test only; never allowed in production).
        if get_settings().env != "production":
            path = Path(repo_url)
            if path.exists() and path.is_dir():
                files: dict[str, str] = {}
                for p in path.rglob("*"):
                    if not p.is_file() or is_forbidden_file(p.name):
                        continue
                    if any(part in _SKIP_DIRS for part in p.parts):
                        continue
                    if p.name.lower() in _INSPECTABLE_FILES or p.suffix in (".py", ".ts", ".tsx", ".js"):
                        try:
                            if p.stat().st_size < 100_000:
                                files[str(p.relative_to(path))] = p.read_text(encoding="utf-8", errors="ignore")
                        except OSError:
                            continue
                    if len(files) >= 40:
                        break
                res = analyze_repository_files(files, repo_url=repo_url)
                res["error"] = None
                return res
        res = analyze_repository_files({}, repo_url=repo_url)
        res["error"] = "Invalid GitHub repository URL. Provide 'https://github.com/owner/repo' or 'owner/repo'."
        return res

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Sentinel-Repo-Analyzer/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    files: dict[str, str] = {}
    error_msg: str | None = None
    max_files = 18

    async with httpx.AsyncClient(timeout=15.0) as client:
        tree_resp = await client.get(
            f"https://api.github.com/repos/{slug}/git/trees/HEAD?recursive=1",
            headers=headers,
        )
        if tree_resp.status_code == 404:
            error_msg = (
                "Repository not found or is private. Check the URL or connect a GitHub token with read access."
            )
        elif tree_resp.status_code == 401:
            error_msg = "GitHub authentication failed. Check or rotate your GitHub token."
        elif tree_resp.status_code == 403:
            remaining = tree_resp.headers.get("x-ratelimit-remaining")
            if remaining == "0":
                error_msg = "GitHub API rate limit exceeded. Configure a GitHub token to raise the limit."
            else:
                error_msg = "Access forbidden by GitHub. Ensure the token has read access to this repository."
        elif not tree_resp.is_success:
            error_msg = f"GitHub API returned HTTP {tree_resp.status_code} while reading '{slug}'."
        else:
            tree = tree_resp.json().get("tree") or []
            candidates: list[tuple[int, str]] = []
            for entry in tree:
                if entry.get("type") != "blob":
                    continue
                rel_path = str(entry.get("path") or "")
                parts = rel_path.split("/")
                if any(part in _SKIP_DIRS for part in parts[:-1]):
                    continue
                name = parts[-1]
                if is_forbidden_file(name):
                    continue
                if name.lower() in _INSPECTABLE_FILES and int(entry.get("size") or 0) < 100_000:
                    # Prefer shallower manifest/entrypoint files first.
                    candidates.append((len(parts), rel_path))
            candidates.sort(key=lambda x: (x[0], x[1]))

            for _depth, rel_path in candidates[:max_files]:
                raw_resp = await client.get(
                    f"https://api.github.com/repos/{slug}/contents/{rel_path}",
                    headers={**headers, "Accept": "application/vnd.github.raw+json"},
                )
                if raw_resp.is_success and len(raw_resp.text) < 100_000:
                    files[rel_path] = raw_resp.text

    res = analyze_repository_files(files, repo_url=repo_url)
    res["files_scanned"] = sorted(files.keys())
    res["error"] = error_msg
    return res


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
