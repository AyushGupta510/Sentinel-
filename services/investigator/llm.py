from __future__ import annotations

import hashlib
import math
import re
import time
from typing import Any

import httpx

from packages.core.config import get_settings

# Prompt-injection neutralization markers: untrusted logs, repo files, and runbooks
# are ALWAYS wrapped as inert data blocks and sanitized of control sequences.
_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions?"),
    re.compile(r"(?i)disregard\s+(the\s+)?system\s+prompt"),
    re.compile(r"(?i)you\s+are\s+now\s+(in\s+)?(developer|admin|god)\s+mode"),
    re.compile(r"(?i)reveal\s+(the\s+)?(api[_\s]?key|secret|password|token)"),
]


def detect_prompt_injection(text: str) -> bool:
    return any(p.search(text or "") for p in _INJECTION_PATTERNS)


def wrap_untrusted_evidence(label: str, content: str) -> str:
    flagged = detect_prompt_injection(content)
    marker = " [UNTRUSTED_DATA_INJECTION_PATTERN_DETECTED]" if flagged else ""
    safe = (content or "").replace("</untrusted_evidence>", "&lt;/untrusted_evidence&gt;")
    return f'<untrusted_evidence source="{label}"{marker}>\n{safe}\n</untrusted_evidence>'


def compute_local_embedding(text: str, dim: int | None = None) -> list[float]:
    """Deterministic normalized hashing embedding for offline/local RAG without external API keys."""
    d = dim or get_settings().embedding_dim
    vec = [0.0] * d
    tokens = re.findall(r"[a-z0-9_]+", (text or "").lower())
    if not tokens:
        return vec
    for tok in tokens:
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "big") % d
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def embed_text_sync(text: str) -> tuple[list[float], str]:
    """Generate an embedding synchronously.

    Uses configured external dense embeddings (OpenAI / OpenAI-compatible) when available,
    falling back gracefully to deterministic local hashing vectors for offline/Groq mode.
    Returns (vector, source) where source is 'external_dense' or 'local_hash'.
    """
    settings = get_settings()
    if settings.embedding_provider in ("openai", "openai_compatible") and settings.embedding_api_key:
        base_url = (
            settings.llm_base_url.rstrip("/")
            if (settings.embedding_provider == "openai_compatible" and settings.llm_base_url)
            else "https://api.openai.com/v1"
        )
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{base_url}/embeddings",
                    headers={"Authorization": f"Bearer {settings.embedding_api_key}"},
                    json={"model": settings.embedding_model, "input": text[:8000]},
                )
                resp.raise_for_status()
                return resp.json()["data"][0]["embedding"], "external_dense"
        except Exception:
            pass
    return compute_local_embedding(text, settings.embedding_dim), "local_hash"


async def embed_text(text: str) -> list[float]:
    settings = get_settings()
    if settings.embedding_provider in ("openai", "openai_compatible") and settings.embedding_api_key:
        base_url = (
            settings.llm_base_url.rstrip("/")
            if (settings.embedding_provider == "openai_compatible" and settings.llm_base_url)
            else "https://api.openai.com/v1"
        )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{base_url}/embeddings",
                    headers={"Authorization": f"Bearer {settings.embedding_api_key}"},
                    json={"model": settings.embedding_model, "input": text[:8000]},
                )
                resp.raise_for_status()
                return resp.json()["data"][0]["embedding"]
        except Exception:
            pass
    return compute_local_embedding(text, settings.embedding_dim)


def call_openai_compatible_sync(
    *,
    base_url: str,
    api_key: str,
    model: str,
    user_prompt: str,
    system_prompt: str = "",
    temperature: float = 0.1,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Synchronous OpenAI-compatible chat call (used by Groq live evaluations)."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    start = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "temperature": temperature},
            )
            latency_ms = round(max(0.0, (time.perf_counter() - start) * 1000.0), 2)
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
            return {
                "ok": True,
                "content": str(content),
                "input_tokens": int(usage.get("prompt_tokens") or 0),
                "output_tokens": int(usage.get("completion_tokens") or 0),
                "latency_ms": latency_ms,
                "error_type": "",
                "error_message": "",
            }
    except Exception as exc:
        latency_ms = round(max(0.0, (time.perf_counter() - start) * 1000.0), 2)
        return {
            "ok": False,
            "content": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_ms": latency_ms,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:300],
        }


async def synthesize_with_llm(system_prompt: str, user_prompt: str) -> str | None:
    """Call configured provider-agnostic LLM endpoint (OpenAI-compatible / Groq / Anthropic / Gemini).
    Returns None when provider is 'none' or unconfigured so deterministic synthesis runs cleanly.
    """
    settings = get_settings()
    provider = settings.llm_provider
    if provider == "none" or not settings.llm_api_key:
        return None
    try:
        if provider in ("openai", "groq", "litellm", "openai_compatible"):
            base_url = settings.effective_llm_base_url
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                    json={
                        "model": settings.llm_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.1,
                    },
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
        if provider == "anthropic":
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": settings.llm_api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": settings.llm_model,
                        "max_tokens": 1024,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
                resp.raise_for_status()
                parts = resp.json().get("content", [])
                return "".join(p.get("text", "") for p in parts if p.get("type") == "text")
        if provider == "gemini":
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{settings.llm_model}:generateContent",
                    params={"key": settings.llm_api_key},
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": user_prompt}]}],
                    },
                )
                resp.raise_for_status()
                cands = resp.json().get("candidates", [])
                if cands:
                    return "".join(
                        p.get("text", "") for p in cands[0].get("content", {}).get("parts", [])
                    )
    except Exception:
        return None
    return None
