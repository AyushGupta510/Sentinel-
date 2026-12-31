from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from packages.core.config import get_settings
from packages.core.logging import get_logger
from packages.core.models import ModelCatalogEntry, ModelPriceSnapshot

logger = get_logger(__name__)

# Baseline seed catalog covering major providers so cost accounting and model
# recommendations work accurately out-of-the-box and stay versioned over time.
# Pricing values are USD per 1M tokens (source="seed_reference") and can be
# updated live via LiteLLM's public model_cost_map sync.
SEED_MODELS: list[dict[str, Any]] = [
    {
        "provider": "openai",
        "model_id": "gpt-4o",
        "display_name": "GPT-4o",
        "capabilities": ["chat", "structured_output", "tool_calling", "vision", "reasoning"],
        "context_window": 128000,
        "max_output_tokens": 16384,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.93,
        "baseline_latency_ms": 920.0,
        "baseline_reliability": 0.992,
        "input_per_1m_usd": 2.50,
        "output_per_1m_usd": 10.00,
        "cached_input_per_1m_usd": 1.25,
    },
    {
        "provider": "openai",
        "model_id": "gpt-4o-mini",
        "display_name": "GPT-4o mini",
        "capabilities": ["chat", "structured_output", "tool_calling", "vision"],
        "context_window": 128000,
        "max_output_tokens": 16384,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.86,
        "baseline_latency_ms": 510.0,
        "baseline_reliability": 0.995,
        "input_per_1m_usd": 0.15,
        "output_per_1m_usd": 0.60,
        "cached_input_per_1m_usd": 0.075,
    },
    {
        "provider": "anthropic",
        "model_id": "claude-3-5-sonnet-20241022",
        "display_name": "Claude 3.5 Sonnet",
        "capabilities": ["chat", "structured_output", "tool_calling", "vision", "coding", "reasoning"],
        "context_window": 200000,
        "max_output_tokens": 8192,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.95,
        "baseline_latency_ms": 1150.0,
        "baseline_reliability": 0.991,
        "input_per_1m_usd": 3.00,
        "output_per_1m_usd": 15.00,
        "cached_input_per_1m_usd": 0.30,
    },
    {
        "provider": "anthropic",
        "model_id": "claude-3-5-haiku-20241022",
        "display_name": "Claude 3.5 Haiku",
        "capabilities": ["chat", "structured_output", "tool_calling", "coding"],
        "context_window": 200000,
        "max_output_tokens": 8192,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.85,
        "baseline_latency_ms": 480.0,
        "baseline_reliability": 0.994,
        "input_per_1m_usd": 0.80,
        "output_per_1m_usd": 4.00,
        "cached_input_per_1m_usd": 0.08,
    },
    {
        "provider": "google",
        "model_id": "gemini-2.0-flash",
        "display_name": "Gemini 2.0 Flash",
        "capabilities": ["chat", "structured_output", "tool_calling", "vision", "coding"],
        "context_window": 1000000,
        "max_output_tokens": 8192,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.88,
        "baseline_latency_ms": 430.0,
        "baseline_reliability": 0.996,
        "input_per_1m_usd": 0.10,
        "output_per_1m_usd": 0.40,
        "cached_input_per_1m_usd": 0.025,
    },
    {
        "provider": "google",
        "model_id": "gemini-2.5-pro",
        "display_name": "Gemini 2.5 Pro",
        "capabilities": ["chat", "structured_output", "tool_calling", "vision", "coding", "reasoning"],
        "context_window": 1000000,
        "max_output_tokens": 65536,
        "regions": ["global", "us", "eu"],
        "baseline_quality_score": 0.94,
        "baseline_latency_ms": 1240.0,
        "baseline_reliability": 0.993,
        "input_per_1m_usd": 1.25,
        "output_per_1m_usd": 10.00,
        "cached_input_per_1m_usd": 0.3125,
    },
    {
        "provider": "groq",
        "model_id": "openai/gpt-oss-120b",
        "display_name": "GPT-OSS 120B (Groq)",
        "capabilities": ["chat", "structured_output", "tool_calling", "reasoning"],
        "context_window": 131072,
        "max_output_tokens": 32768,
        "regions": ["global", "us"],
        "baseline_quality_score": 0.89,
        "baseline_latency_ms": 280.0,
        "baseline_reliability": 0.992,
        "input_per_1m_usd": 0.15,
        "output_per_1m_usd": 0.60,
        "cached_input_per_1m_usd": 0.0,
    },
    {
        "provider": "groq",
        "model_id": "openai/gpt-oss-20b",
        "display_name": "GPT-OSS 20B (Groq)",
        "capabilities": ["chat", "structured_output", "tool_calling"],
        "context_window": 131072,
        "max_output_tokens": 32768,
        "regions": ["global", "us"],
        "baseline_quality_score": 0.84,
        "baseline_latency_ms": 170.0,
        "baseline_reliability": 0.994,
        "input_per_1m_usd": 0.08,
        "output_per_1m_usd": 0.30,
        "cached_input_per_1m_usd": 0.0,
    },
    {
        "provider": "mistral",
        "model_id": "mistral-small-latest",
        "display_name": "Mistral Small",
        "capabilities": ["chat", "structured_output", "tool_calling"],
        "context_window": 32000,
        "max_output_tokens": 8192,
        "regions": ["global", "eu"],
        "baseline_quality_score": 0.81,
        "baseline_latency_ms": 390.0,
        "baseline_reliability": 0.990,
        "input_per_1m_usd": 0.10,
        "output_per_1m_usd": 0.30,
        "cached_input_per_1m_usd": 0.0,
    },
]


def seed_model_catalog(db: Session) -> int:
    created = 0
    for item in SEED_MODELS:
        existing = db.scalar(
            select(ModelCatalogEntry).where(
                ModelCatalogEntry.provider == item["provider"],
                ModelCatalogEntry.model_id == item["model_id"],
            )
        )
        if existing:
            continue
        entry = ModelCatalogEntry(
            provider=item["provider"],
            model_id=item["model_id"],
            display_name=item["display_name"],
            capabilities=item["capabilities"],
            context_window=item["context_window"],
            max_output_tokens=item["max_output_tokens"],
            regions=item["regions"],
            baseline_quality_score=item["baseline_quality_score"],
            baseline_latency_ms=item["baseline_latency_ms"],
            baseline_reliability=item["baseline_reliability"],
            active=True,
        )
        db.add(entry)
        db.flush()
        snap = ModelPriceSnapshot(
            model_catalog_id=entry.id,
            input_per_1m_usd=item["input_per_1m_usd"],
            output_per_1m_usd=item["output_per_1m_usd"],
            cached_input_per_1m_usd=item["cached_input_per_1m_usd"],
            source="seed_reference",
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        )
        db.add(snap)
        created += 1
    if created:
        db.commit()
    return created


def get_active_price_snapshot(
    db: Session,
    provider: str,
    model_id: str,
    at_time: datetime | None = None,
) -> ModelPriceSnapshot | None:
    ts = at_time or datetime.now(UTC)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)

    entry = db.scalar(
        select(ModelCatalogEntry).where(
            ModelCatalogEntry.provider == provider.lower(),
            ModelCatalogEntry.model_id == model_id,
        )
    )
    if not entry:
        # Match by model_id alone if provider label differs (e.g. "gemini" vs "google").
        entry = db.scalar(select(ModelCatalogEntry).where(ModelCatalogEntry.model_id == model_id))
    if not entry:
        return None

    return db.scalar(
        select(ModelPriceSnapshot)
        .where(
            ModelPriceSnapshot.model_catalog_id == entry.id,
            ModelPriceSnapshot.effective_from <= ts,
            or_(ModelPriceSnapshot.effective_to.is_(None), ModelPriceSnapshot.effective_to >= ts),
        )
        .order_by(ModelPriceSnapshot.effective_from.desc())
        .limit(1)
    )


def estimate_event_cost(
    db: Session,
    provider: str,
    model_id: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    retry_count: int = 0,
    at_time: datetime | None = None,
) -> tuple[float, str]:
    snap = get_active_price_snapshot(db, provider, model_id, at_time)
    if not snap:
        return 0.0, ""
    safe_in = max(0, input_tokens)
    safe_cached = min(max(0, cached_tokens), safe_in)
    billable_in = safe_in - safe_cached
    base_cost = (
        (billable_in / 1_000_000.0) * snap.input_per_1m_usd
        + (safe_cached / 1_000_000.0) * snap.cached_input_per_1m_usd
        + (max(0, output_tokens) / 1_000_000.0) * snap.output_per_1m_usd
    )
    # Include retry overhead multiplier when a single logical event records N retries.
    multiplier = 1.0 + max(0, retry_count)
    return round(base_cost * multiplier, 8), snap.id


async def sync_litellm_cost_map(db: Session, url: str | None = None, max_models: int = 500) -> dict[str, Any]:
    """Fetch LiteLLM's public model_cost_map JSON and record versioned price snapshots."""
    target_url = (url or get_settings().litellm_cost_map_url).strip()
    if not target_url.startswith("https://"):
        raise ValueError("LiteLLM cost map URL must use https://")
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(target_url)
        resp.raise_for_status()
        cost_map = resp.json()

    allowed_providers = (
        "openai",
        "anthropic",
        "google",
        "vertex_ai",
        "groq",
        "mistral",
        "bedrock",
        "deepseek",
        "xai",
        "cohere",
        "together_ai",
        "fireworks_ai",
    )
    now = datetime.now(UTC)
    updated = 0
    added = 0
    for model_key, meta in cost_map.items():
        if model_key == "sample_spec" or not isinstance(meta, dict):
            continue
        provider = str(meta.get("litellm_provider") or "").lower()
        in_cost = meta.get("input_cost_per_token")
        out_cost = meta.get("output_cost_per_token")
        if not provider or in_cost is None or out_cost is None:
            continue
        if provider not in allowed_providers:
            continue
        if added + updated >= max_models:
            break

        norm_provider = "google" if provider == "vertex_ai" else provider
        model_id = model_key.split("/")[-1]
        entry = db.scalar(
            select(ModelCatalogEntry).where(
                ModelCatalogEntry.provider == norm_provider,
                ModelCatalogEntry.model_id == model_id,
            )
        )
        caps = ["chat"]
        if meta.get("supports_function_calling"):
            caps.append("tool_calling")
        if meta.get("supports_response_schema"):
            caps.append("structured_output")
        if meta.get("supports_vision"):
            caps.append("vision")
        if meta.get("supports_reasoning"):
            caps.append("reasoning")

        if not entry:
            entry = ModelCatalogEntry(
                provider=norm_provider,
                model_id=model_id,
                display_name=model_id,
                capabilities=caps,
                context_window=int(meta.get("max_input_tokens") or meta.get("max_tokens") or 128000),
                max_output_tokens=int(meta.get("max_output_tokens") or 4096),
                regions=["global"],
            )
            db.add(entry)
            db.flush()
            added += 1
        else:
            updated += 1

        in_1m = round(float(in_cost) * 1_000_000, 6)
        out_1m = round(float(out_cost) * 1_000_000, 6)
        cached_1m = round(float(meta.get("cache_read_input_token_cost") or 0.0) * 1_000_000, 6)

        latest = db.scalar(
            select(ModelPriceSnapshot)
            .where(ModelPriceSnapshot.model_catalog_id == entry.id, ModelPriceSnapshot.effective_to.is_(None))
            .order_by(ModelPriceSnapshot.effective_from.desc())
            .limit(1)
        )
        if (
            latest
            and latest.input_per_1m_usd == in_1m
            and latest.output_per_1m_usd == out_1m
            and latest.cached_input_per_1m_usd == cached_1m
        ):
            continue
        if latest:
            latest.effective_to = now
        db.add(
            ModelPriceSnapshot(
                model_catalog_id=entry.id,
                input_per_1m_usd=in_1m,
                output_per_1m_usd=out_1m,
                cached_input_per_1m_usd=cached_1m,
                source="litellm_cost_map",
                effective_from=now,
            )
        )

    db.commit()
    return {"added": added, "updated": updated, "source": target_url}
