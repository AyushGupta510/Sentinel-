from __future__ import annotations

from typing import Any

from services.normalization.normalizer import safe_float, safe_int


def normalize_litellm_callback(payload: dict[str, Any]) -> dict[str, Any]:
    """Map a LiteLLM Proxy success/failure callback payload to a Sentinel canonical event."""
    params = payload.get("litellm_params") if isinstance(payload.get("litellm_params"), dict) else {}
    meta = (
        params.get("metadata")
        if isinstance(params.get("metadata"), dict)
        else (payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {})
    )
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    pt_details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    err = payload.get("exception") or payload.get("error") or ""
    status = "error" if err else "ok"
    latency_ms = safe_float(payload.get("response_time_ms"), -1.0)
    if latency_ms < 0:
        latency_ms = max(0.0, safe_float(payload.get("response_time"), 0.0) * 1000.0)
    return {
        "environment": str(meta.get("environment") or "production").lower(),
        "service_name": "litellm-proxy",
        "trace_id": str(payload.get("call_id") or meta.get("trace_id") or ""),
        "source": "litellm",
        "feature": str(meta.get("feature") or meta.get("user_api_key_alias") or "gateway"),
        "operation": str(payload.get("call_type") or "completion"),
        "provider": str(payload.get("custom_llm_provider") or params.get("custom_llm_provider") or "unknown").lower(),
        "model": str(payload.get("model") or "unknown"),
        "input_tokens": max(0, safe_int(usage.get("prompt_tokens") or payload.get("prompt_tokens"), 0)),
        "output_tokens": max(0, safe_int(usage.get("completion_tokens") or payload.get("completion_tokens"), 0)),
        "cached_tokens": max(0, safe_int(pt_details.get("cached_tokens"), 0)),
        "latency_ms": round(latency_ms, 2),
        "status": "timeout" if "timeout" in str(err).lower() else status,
        "error_type": "ProviderError" if err else "",
        "error_message": str(err)[:500],
        "attributes": {"gateway": "litellm", "cache_hit": str(bool(payload.get("cache_hit", False)))},
    }
