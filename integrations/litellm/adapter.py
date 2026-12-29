from __future__ import annotations

from typing import Any


def normalize_litellm_callback(payload: dict[str, Any]) -> dict[str, Any]:
    """Map a LiteLLM Proxy success/failure callback payload to a Sentinel canonical event."""
    params = payload.get("litellm_params") or {}
    meta = params.get("metadata") or payload.get("metadata") or {}
    usage = payload.get("usage") or {}
    err = payload.get("exception") or payload.get("error") or ""
    status = "error" if err else "ok"
    return {
        "environment": str(meta.get("environment") or "production"),
        "service_name": "litellm-proxy",
        "trace_id": str(payload.get("call_id") or meta.get("trace_id") or ""),
        "source": "litellm",
        "feature": str(meta.get("feature") or meta.get("user_api_key_alias") or "gateway"),
        "operation": str(payload.get("call_type") or "completion"),
        "provider": str(payload.get("custom_llm_provider") or params.get("custom_llm_provider") or "unknown"),
        "model": str(payload.get("model") or "unknown"),
        "input_tokens": int(usage.get("prompt_tokens") or payload.get("prompt_tokens") or 0),
        "output_tokens": int(usage.get("completion_tokens") or payload.get("completion_tokens") or 0),
        "cached_tokens": int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
        "latency_ms": float(payload.get("response_time_ms") or (float(payload.get("response_time") or 0) * 1000)),
        "status": "timeout" if "timeout" in str(err).lower() else status,
        "error_type": "ProviderError" if err else "",
        "error_message": str(err)[:500],
        "attributes": {"gateway": "litellm", "cache_hit": str(bool(payload.get("cache_hit", False)))},
    }
