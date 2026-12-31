from __future__ import annotations

import json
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
    "docker-compose.yml",
    "docker-compose.yaml",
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

_SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target"}
_SECONDARY_DIRS = {"examples", "example", "demo", "demos", "tests", "test", "docs", "doc"}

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


def _is_secondary_path(rel_path: str) -> bool:
    parts = [p.lower() for p in rel_path.replace("\\", "/").split("/")[:-1]]
    return any(p in _SECONDARY_DIRS for p in parts)


def _path_weight(rel_path: str) -> float:
    norm = rel_path.replace("\\", "/")
    parts = norm.split("/")
    name = parts[-1].lower()
    if _is_secondary_path(norm):
        return 0.2
    if len(parts) == 1 and name in ("pyproject.toml", "requirements.txt", "package.json", "setup.py"):
        return 3.0
    if name in ("pyproject.toml", "requirements.txt", "package.json", "next.config.mjs", "next.config.ts"):
        return 2.0
    return 1.0


def _detect_frameworks(safe_files: dict[str, str]) -> str:
    """Score frameworks structurally so monorepos don't misclassify due to example/demo subfolders."""
    scores: dict[str, float] = {}

    def add(name: str, pts: float) -> None:
        scores[name] = scores.get(name, 0.0) + pts

    for rel_path, content in safe_files.items():
        w = _path_weight(rel_path)
        name = rel_path.replace("\\", "/").split("/")[-1].lower()
        low = content.lower()

        if name == "package.json":
            try:
                pkg = json.loads(content)
                deps: dict[str, Any] = {}
                if isinstance(pkg, dict):
                    for sec in ("dependencies", "devDependencies", "peerDependencies"):
                        val = pkg.get(sec)
                        if isinstance(val, dict):
                            deps.update(val)
                if "next" in deps:
                    add("Next.js", w * 1.5)
                if "express" in deps:
                    add("Express", w * 1.5)
            except ValueError:
                pass
            continue

        if name in ("next.config.mjs", "next.config.ts", "next.config.js"):
            add("Next.js", w * 1.5)
            continue

        if name == "streamlit_app.py":
            add("Streamlit", w * 1.5)

        if re.search(r"(?:^|\n)\s*(?:import|from)\s+fastapi\b|FastAPI\s*\(|\"fastapi\b|fastapi[>=<!\s]", content):
            add("FastAPI", w * 1.5)
        if re.search(r"(?:^|\n)\s*(?:import|from)\s+streamlit\b|\"streamlit\b|streamlit[>=<!\s]", content):
            add("Streamlit", w * 1.2)
        if re.search(r"(?:^|\n)\s*(?:import|from)\s+flask\b|Flask\s*\(|\"flask\b|flask[>=<!\s]", content):
            add("Flask", w * 1.2)
        if name.endswith((".js", ".ts")) and re.search(r"from\s+['\"]express['\"]|require\(['\"]express['\"]\)", low):
            add("Express", w * 1.2)

    if not scores:
        return "unknown"
    return max(scores.items(), key=lambda kv: kv[1])[0]


def _detect_deployment_target(safe_files: dict[str, str], framework: str) -> str:
    primary_paths = [p.replace("\\", "/").lower() for p in safe_files if not _is_secondary_path(p)]
    all_paths = [p.replace("\\", "/").lower() for p in safe_files]
    for paths in (primary_paths, all_paths):
        if any(p.endswith("render.yaml") for p in paths):
            return "Render"
        if any(p.endswith("vercel.json") for p in paths):
            return "Vercel"
        if any(p.endswith(("dockerfile", "docker-compose.yml", "docker-compose.yaml")) or "/dockerfile." in p for p in paths):
            return "Docker"
    if framework == "Streamlit":
        return "Streamlit Cloud"
    if framework == "Next.js":
        return "Vercel"
    return "unknown"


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

    framework = _detect_frameworks(safe_files)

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

    deployment = _detect_deployment_target(safe_files, framework)

    # Model identifier hints (never treated as proof of live usage!)
    model_ids = sorted(set(_MODEL_ID_REGEX.findall(combined_raw)))

    has_sentinel = any(x in obs_libs for x in ("Sentinel SDK", "Sentinel TS SDK"))
    has_health = "/health" in combined_lower or "healthz" in combined_lower

    setup_status = [
        {
            "item": "Runtime instrumentation",
            "configured": has_sentinel,
            "note": (
                "Sentinel SDK detected."
                if has_sentinel
                else "Not yet configured — install the Sentinel Python or TypeScript SDK."
            ),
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


def _is_candidate_filename(name: str) -> bool:
    low = name.lower()
    return low in _INSPECTABLE_FILES or low.startswith("dockerfile.")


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
                candidates: list[tuple[int, int, int, str, Path]] = []
                for p in path.rglob("*"):
                    if not p.is_file() or is_forbidden_file(p.name):
                        continue
                    rel_parts = p.relative_to(path).parts
                    if any(part in _SKIP_DIRS for part in rel_parts[:-1]):
                        continue
                    if _is_candidate_filename(p.name) or p.suffix in (".py", ".ts", ".tsx", ".js"):
                        try:
                            if p.stat().st_size >= 100_000:
                                continue
                        except OSError:
                            continue
                        rel_str = str(p.relative_to(path)).replace("\\", "/")
                        is_sec = 1 if _is_secondary_path(rel_str) else 0
                        not_manifest = 0 if _is_candidate_filename(p.name) else 1
                        candidates.append((is_sec, not_manifest, len(rel_parts), rel_str, p))

                candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
                files: dict[str, str] = {}
                for _is_sec, _nm, _depth, rel_str, p in candidates[:40]:
                    try:
                        files[rel_str] = p.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                res = analyze_repository_files(files, repo_url=repo_url)
                res["files_scanned"] = sorted(files.keys())
                res["error"] = None
                return res
        res = analyze_repository_files({}, repo_url=repo_url)
        res["files_scanned"] = []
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
            candidates_gh: list[tuple[int, int, str]] = []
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
                if _is_candidate_filename(name) and int(entry.get("size") or 0) < 100_000:
                    # Prefer primary root/app manifests over examples/demos/tests.
                    is_sec = 1 if _is_secondary_path(rel_path) else 0
                    candidates_gh.append((is_sec, len(parts), rel_path))
            candidates_gh.sort(key=lambda x: (x[0], x[1], x[2]))

            for _is_sec, _depth, rel_path in candidates_gh[:max_files]:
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
