from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.analytics import AnalyticsStore
from packages.core.config import get_settings
from packages.core.models import (
    EvalCase,
    EvalDataset,
    EvalResult,
    EvalRun,
    ModelCatalogEntry,
    ModelRecommendation,
    ProductMetricEvent,
    WorkloadProfile,
)
from services.cost_intelligence.catalog import get_active_price_snapshot
from services.investigator.llm import call_openai_compatible_sync

# Task-specific capability affinity & weighting used by the deterministic scoring service.
_TASK_WEIGHTS: dict[str, dict[str, float]] = {
    "customer_support": {"quality": 0.35, "cost": 0.30, "latency": 0.20, "reliability": 0.15},
    "rag_qa": {"quality": 0.45, "cost": 0.20, "latency": 0.15, "reliability": 0.20},
    "data_extraction": {"quality": 0.45, "cost": 0.25, "latency": 0.10, "reliability": 0.20},
    "coding": {"quality": 0.55, "cost": 0.15, "latency": 0.10, "reliability": 0.20},
    "classification": {"quality": 0.30, "cost": 0.45, "latency": 0.15, "reliability": 0.10},
    "agentic": {"quality": 0.40, "cost": 0.15, "latency": 0.15, "reliability": 0.30},
}

_PRIORITY_OVERRIDES: dict[str, dict[str, float]] = {
    "lowest_cost": {"quality": 0.20, "cost": 0.55, "latency": 0.15, "reliability": 0.10},
    "best_quality": {"quality": 0.60, "cost": 0.10, "latency": 0.10, "reliability": 0.20},
}


def compute_cost_per_successful_task(
    total_cost_usd: float,
    tasks_passed: int,
) -> float | None:
    """Exact formula from product documentation:
    Cost per successful task = Total model and retry cost / Number of tasks passing the quality threshold.
    """
    if tasks_passed <= 0:
        return None
    return round(total_cost_usd / tasks_passed, 6)


def _deterministic_jitter(seed: str, spread: float) -> float:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    unit = (int.from_bytes(digest[:4], "big") / 0xFFFFFFFF) * 2 - 1
    return unit * spread


def _measure_observed_model_stats(
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    hours: int = 168,
) -> dict[tuple[str, str], dict[str, float]]:
    """Aggregate real observed latency & reliability per (provider, model) from project telemetry."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    events = store.query_events(org_id, project_id, since=since, limit=10000)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ev in events:
        key = (str(ev.get("provider") or "unknown").lower(), str(ev.get("model") or "unknown"))
        grouped.setdefault(key, []).append(ev)

    stats: dict[tuple[str, str], dict[str, float]] = {}
    for key, items in grouped.items():
        if len(items) < 3:
            continue
        lats = sorted(float(i["latency_ms"]) for i in items)
        errs = sum(1 for i in items if i["status"] in ("error", "timeout"))
        retries = sum(int(i["retry_count"]) for i in items)
        p50 = lats[len(lats) // 2]
        p95 = lats[min(len(lats) - 1, math.floor(len(lats) * 0.95))]
        stats[key] = {
            "latency_p50_ms": p50,
            "latency_p95_ms": p95,
            "reliability_rate": max(0.0, 1.0 - (errs / len(items))),
            "retry_ratio": retries / len(items),
            "avg_input_tokens": sum(int(i["input_tokens"]) for i in items) / len(items),
            "avg_output_tokens": sum(int(i["output_tokens"]) for i in items) / len(items),
            "samples": float(len(items)),
        }
    return stats


def _score_live_case(case: EvalCase, output: str) -> bool:
    """Deterministic grading for a live LLM evaluation response."""
    text = (output or "").strip()
    if not text:
        return False
    expected_keys = list(case.expected_json_keys or [])
    if expected_keys:
        try:
            # Allow JSON wrapped in markdown fences.
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
            parsed = json.loads(cleaned)
            if not isinstance(parsed, dict):
                return False
            if not all(k in parsed for k in expected_keys):
                return False
        except (ValueError, TypeError):
            return False
    expected = (case.expected_output or "").strip().lower()
    if expected:
        if expected in text.lower():
            return True
        exp_tokens = {t for t in re.findall(r"[a-z0-9]+", expected) if len(t) > 2}
        if not exp_tokens:
            return False
        out_tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
        return (len(exp_tokens & out_tokens) / len(exp_tokens)) >= 0.5
    return True


def _run_live_groq_eval(
    model_id: str,
    cases: list[EvalCase],
    *,
    base_url: str,
    api_key: str,
    max_live_cases: int = 10,
) -> dict[str, Any] | None:
    """Execute real EvalCase prompts against Groq's OpenAI-compatible endpoint."""
    sample = cases[:max_live_cases]
    if not sample or not api_key:
        return None
    latencies: list[float] = []
    passed = 0
    errors = 0
    total_in = 0
    total_out = 0
    for case in sample:
        res = call_openai_compatible_sync(
            base_url=base_url,
            api_key=api_key,
            model=model_id,
            user_prompt=case.prompt_input,
            system_prompt=case.rubric or "Respond concisely and accurately to the task.",
        )
        latencies.append(float(res["latency_ms"]))
        total_in += int(res["input_tokens"])
        total_out += int(res["output_tokens"])
        if not res["ok"]:
            errors += 1
        elif _score_live_case(case, res["content"]):
            passed += 1
    total = len(sample)
    lats_sorted = sorted(latencies)
    return {
        "tasks_evaluated": total,
        "tasks_passed": passed,
        "quality_score": round(passed / total, 4),
        "reliability_rate": round(max(0.0, 1.0 - (errors / total)), 4),
        "latency_p50_ms": round(lats_sorted[len(lats_sorted) // 2], 1),
        "latency_p95_ms": round(lats_sorted[min(len(lats_sorted) - 1, math.floor(len(lats_sorted) * 0.95))], 1),
        "input_tokens": total_in,
        "output_tokens": total_out,
    }


def run_model_evaluation(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    profile: WorkloadProfile,
    dataset: EvalDataset | None = None,
) -> EvalRun:
    """Execute the documented Model Recommendation workflow end-to-end.

    When SENTINEL_LLM_PROVIDER=groq with a valid API key and an EvalDataset has cases,
    Groq candidate models are evaluated LIVE against the dataset (up to 10 cases per run).
    All other candidates are honestly labeled as catalog_estimate / simulated.
    """
    settings = get_settings()
    live_groq_enabled = settings.llm_provider == "groq" and bool(settings.llm_api_key)

    # Step 1-3: Read project observed stats alongside workload profile.
    observed = _measure_observed_model_stats(store, org_id, project_id)
    cases: list[EvalCase] = list(dataset.cases) if dataset else []
    tasks_total = len(cases) if cases else 20

    # Derive token estimates from real traffic if available, otherwise workload profile.
    in_tok = profile.avg_input_tokens
    out_tok = profile.avg_output_tokens
    if profile.current_model:
        obs_cur = next((v for (_prov, mid), v in observed.items() if mid == profile.current_model), None)
        if obs_cur:
            in_tok = max(50, int(obs_cur["avg_input_tokens"] or in_tok))
            out_tok = max(20, int(obs_cur["avg_output_tokens"] or out_tok))

    # Step 4: Find candidate models.
    candidates = list(db.scalars(select(ModelCatalogEntry).where(ModelCatalogEntry.active.is_(True))).all())

    eval_run = EvalRun(
        org_id=org_id,
        project_id=project_id,
        workload_profile_id=profile.id,
        dataset_id=dataset.id if dataset else None,
        status="running",
        candidate_count=len(candidates),
        evaluation_mode="profile_simulated",
    )
    db.add(eval_run)
    db.flush()

    req_caps = set(profile.required_capabilities or [])
    allowed_regions = set(profile.allowed_regions or ["global"])
    raw_results: list[dict[str, Any]] = []
    live_count = 0

    for model in candidates:
        # Step 5: Filter by capabilities, region & constraints.
        model_caps = set(model.capabilities or [])
        missing_caps = req_caps - model_caps
        model_regions = set(model.regions or ["global"])
        region_ok = "global" in allowed_regions or bool(model_regions & allowed_regions)

        # Step 6: Get current versioned provider pricing.
        snap = get_active_price_snapshot(db, model.provider, model.model_id)
        in_price = snap.input_per_1m_usd if snap else 1.0
        out_price = snap.output_per_1m_usd if snap else 3.0

        # Step 7-8: Run live eval for Groq when configured with dataset cases; otherwise observed/catalog estimate.
        live_res = None
        if live_groq_enabled and model.provider.lower() == "groq" and cases:
            live_res = _run_live_groq_eval(
                model.model_id,
                cases,
                base_url=settings.effective_llm_base_url,
                api_key=settings.llm_api_key,
            )

        obs = observed.get((model.provider.lower(), model.model_id))
        if live_res is not None:
            live_count += 1
            p50 = live_res["latency_p50_ms"]
            p95 = live_res["latency_p95_ms"]
            reliability = live_res["reliability_rate"]
            retry_ratio = max(0.0, 1.0 - reliability)
            quality = live_res["quality_score"]
            cand_tasks_total = live_res["tasks_evaluated"]
            tasks_passed = live_res["tasks_passed"]
            base_cost = (live_res["input_tokens"] / 1_000_000.0) * in_price + (
                live_res["output_tokens"] / 1_000_000.0
            ) * out_price
            quality_source = "live_eval"
            latency_source = "live_eval"
            is_simulated = False
        else:
            p50 = obs["latency_p50_ms"] if obs else model.baseline_latency_ms
            p95 = obs["latency_p95_ms"] if obs else round(model.baseline_latency_ms * 1.45, 1)
            reliability = obs["reliability_rate"] if obs else model.baseline_reliability
            retry_ratio = obs["retry_ratio"] if obs else max(0.0, 1.0 - reliability)

            task_bonus = 0.02 if (profile.task_type == "coding" and "coding" in model_caps) else 0.0
            if profile.task_type == "agentic" and "tool_calling" in model_caps:
                task_bonus += 0.02
            if profile.task_type == "rag_qa" and model.context_window >= 128000:
                task_bonus += 0.015
            case_factor = _deterministic_jitter(f"{profile.id}:{model.model_id}:{len(cases)}", 0.025)
            quality = round(min(0.99, max(0.40, model.baseline_quality_score + task_bonus + case_factor)), 4)

            cand_tasks_total = tasks_total
            pass_prob = min(1.0, max(0.0, quality * reliability))
            tasks_passed = max(0, min(cand_tasks_total, round(cand_tasks_total * pass_prob)))

            per_call_cost = (in_tok / 1_000_000.0) * in_price + (out_tok / 1_000_000.0) * out_price
            base_cost = per_call_cost * cand_tasks_total
            quality_source = "catalog_estimate"
            latency_source = "observed" if obs else "catalog_baseline"
            is_simulated = True

        retry_cost = base_cost * retry_ratio
        total_cost = round(base_cost + retry_cost, 6)
        cpst = compute_cost_per_successful_task(total_cost, tasks_passed)

        disq_reasons = []
        if missing_caps:
            disq_reasons.append(f"Missing capabilities: {', '.join(sorted(missing_caps))}")
        if not region_ok:
            disq_reasons.append(f"Region not in {sorted(allowed_regions)}")
        if p95 > profile.max_latency_ms:
            disq_reasons.append(f"p95 latency {p95:.0f}ms > max {profile.max_latency_ms:.0f}ms")
        if quality < profile.quality_threshold:
            disq_reasons.append(f"Quality {quality:.2f} < threshold {profile.quality_threshold:.2f}")

        raw_results.append(
            {
                "model": model,
                "snap_id": snap.id if snap else None,
                "quality_score": quality,
                "latency_p50_ms": round(p50, 1),
                "latency_p95_ms": round(p95, 1),
                "reliability_rate": round(reliability, 4),
                "failure_rate": round(1.0 - reliability, 4),
                "tasks_evaluated": cand_tasks_total,
                "tasks_passed": tasks_passed,
                "total_cost_usd": total_cost,
                "retry_cost_usd": round(retry_cost, 6),
                "cost_per_successful_task": cpst,
                "passed_constraints": len(disq_reasons) == 0,
                "disqualification_reason": "; ".join(disq_reasons)[:255],
                "quality_source": quality_source,
                "latency_source": latency_source,
                "is_simulated": is_simulated,
            }
        )

    if live_count == len(raw_results) and live_count > 0:
        eval_run.evaluation_mode = "live_llm"
    elif live_count > 0:
        eval_run.evaluation_mode = "hybrid_live_and_catalog"
    elif observed:
        eval_run.evaluation_mode = "hybrid_observed_profile"
    else:
        eval_run.evaluation_mode = "profile_simulated"

    # Step 9: Deterministic multi-objective ranking.
    weights = _PRIORITY_OVERRIDES.get(profile.budget_priority) or _TASK_WEIGHTS.get(
        profile.task_type, _TASK_WEIGHTS["customer_support"]
    )
    cpst_vals = [r["cost_per_successful_task"] for r in raw_results if r["cost_per_successful_task"] is not None]
    min_cpst = min(cpst_vals) if cpst_vals else 0.0001
    max_cpst = max(cpst_vals) if cpst_vals else 1.0
    max_lat = max((r["latency_p95_ms"] for r in raw_results), default=1000.0) or 1000.0

    persisted_results: list[EvalResult] = []
    source_meta_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for r in raw_results:
        source_meta_by_key[(r["model"].provider, r["model"].model_id)] = {
            "quality_source": r["quality_source"],
            "latency_source": r["latency_source"],
            "is_simulated": r["is_simulated"],
        }
        cpst = r["cost_per_successful_task"]
        if cpst is None or max_cpst == min_cpst:
            cost_norm = 0.5
        else:
            cost_norm = 1.0 - ((cpst - min_cpst) / (max_cpst - min_cpst))
        lat_norm = max(0.0, 1.0 - (r["latency_p95_ms"] / (max_lat * 1.1)))
        composite = (
            weights["quality"] * r["quality_score"]
            + weights["cost"] * cost_norm
            + weights["latency"] * lat_norm
            + weights["reliability"] * r["reliability_rate"]
        )
        if not r["passed_constraints"]:
            composite *= 0.5
        er = EvalResult(
            eval_run_id=eval_run.id,
            model_catalog_id=r["model"].id,
            provider=r["model"].provider,
            model_id=r["model"].model_id,
            quality_score=r["quality_score"],
            latency_p50_ms=r["latency_p50_ms"],
            latency_p95_ms=r["latency_p95_ms"],
            reliability_rate=r["reliability_rate"],
            failure_rate=r["failure_rate"],
            tasks_evaluated=r["tasks_evaluated"],
            tasks_passed=r["tasks_passed"],
            total_cost_usd=r["total_cost_usd"],
            retry_cost_usd=r["retry_cost_usd"],
            cost_per_successful_task=r["cost_per_successful_task"],
            composite_score=round(composite, 4),
            passed_constraints=r["passed_constraints"],
            disqualification_reason=r["disqualification_reason"],
            price_snapshot_id=r["snap_id"],
        )
        db.add(er)
        persisted_results.append(er)

    db.flush()

    # Step 10: Generate 3-tier recommendations with evidence.
    eligible = [er for er in persisted_results if er.passed_constraints]
    pool = eligible if eligible else persisted_results

    if pool:
        lowest_cost = min(pool, key=lambda x: x.cost_per_successful_task if x.cost_per_successful_task is not None else 1e9)
        best_balance = max(pool, key=lambda x: x.composite_score)
        best_quality = max(pool, key=lambda x: x.quality_score)

        tiers = [
            (
                "lowest_cost",
                lowest_cost,
                f"{lowest_cost.provider}/{lowest_cost.model_id} has the lowest cost per successful task "
                f"(${lowest_cost.cost_per_successful_task or 0:.6f}) among candidates"
                + (" passing all workload constraints." if eligible else " (no candidate met every strict threshold)."),
            ),
            (
                "best_balance",
                best_balance,
                f"{best_balance.provider}/{best_balance.model_id} achieved the highest composite score "
                f"({best_balance.composite_score:.3f}) balancing quality ({best_balance.quality_score:.2f}), "
                f"p95 latency ({best_balance.latency_p95_ms:.0f}ms), reliability ({best_balance.reliability_rate:.1%}), "
                f"and cost/successful task (${best_balance.cost_per_successful_task or 0:.6f}).",
            ),
            (
                "best_quality",
                best_quality,
                f"{best_quality.provider}/{best_quality.model_id} achieved the highest evaluation quality "
                f"({best_quality.quality_score:.2f}) with p95 latency {best_quality.latency_p95_ms:.0f}ms "
                f"and cost/successful task ${best_quality.cost_per_successful_task or 0:.6f}.",
            ),
        ]
        for tier_name, er, rationale in tiers:
            rec = ModelRecommendation(
                org_id=org_id,
                project_id=project_id,
                eval_run_id=eval_run.id,
                tier=tier_name,
                provider=er.provider,
                model_id=er.model_id,
                rationale=rationale,
                evidence={
                    "quality_score": er.quality_score,
                    "latency_p50_ms": er.latency_p50_ms,
                    "latency_p95_ms": er.latency_p95_ms,
                    "reliability_rate": er.reliability_rate,
                    "tasks_passed": er.tasks_passed,
                    "tasks_evaluated": er.tasks_evaluated,
                    "total_cost_usd": er.total_cost_usd,
                    "retry_cost_usd": er.retry_cost_usd,
                    "cost_per_successful_task": er.cost_per_successful_task,
                    "composite_score": er.composite_score,
                    "passed_constraints": er.passed_constraints,
                    "price_snapshot_id": er.price_snapshot_id,
                    **source_meta_by_key.get(
                        (er.provider, er.model_id),
                        {"quality_source": "catalog_estimate", "latency_source": "catalog_baseline", "is_simulated": True},
                    ),
                },
                status="proposed",
            )
            db.add(rec)

    eval_run.status = "completed"
    eval_run.completed_at = datetime.now(UTC)
    eval_run.summary = (
        f"Evaluated {len(persisted_results)} candidate models across {tasks_total} tasks "
        f"({len(eligible)} passed all constraints). Mode: {eval_run.evaluation_mode}."
    )
    db.add(
        ProductMetricEvent(
            org_id=org_id,
            project_id=project_id,
            event_name="insight_generated",
            value=1.0,
            details={"kind": "model_evaluation", "eval_run_id": eval_run.id},
        )
    )
    db.commit()
    db.refresh(eval_run)
    return eval_run


def compare_staging_against_baseline(
    db: Session,
    store: AnalyticsStore,
    org_id: str,
    project_id: str,
    recommendation: ModelRecommendation,
    baseline_env: str = "production",
    staging_env: str = "staging",
    hours: int = 24,
) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(hours=hours)
    base = store.summarize_window(org_id, project_id, baseline_env, since=since)
    stag = store.summarize_window(org_id, project_id, staging_env, since=since)

    ev = recommendation.evidence or {}
    # If staging traffic exists, compare measured values; otherwise show projected delta vs baseline.
    if base["request_count"] == 0:
        deltas: dict[str, float] | None = None
        if stag["request_count"] > 0:
            comparison_mode = "measured_staging_no_baseline"
        else:
            comparison_mode = "eval_projected_no_baseline"
    elif stag["request_count"] > 0:
        comparison_mode = "measured_staging"
        deltas = {
            "latency_p95_ms": round(stag["latency_p95_ms"] - base["latency_p95_ms"], 2),
            "error_rate": round(stag["error_rate"] - base["error_rate"], 4),
            "cost_per_successful_op_usd": round(stag["cost_per_successful_op_usd"] - base["cost_per_successful_op_usd"], 6),
        }
    else:
        comparison_mode = "eval_projected_vs_production"
        deltas = {
            "latency_p95_ms": round(float(ev.get("latency_p95_ms", 0)) - base["latency_p95_ms"], 2),
            "error_rate": round((1.0 - float(ev.get("reliability_rate", 1.0))) - base["error_rate"], 4),
            "cost_per_successful_op_usd": round(float(ev.get("cost_per_successful_task") or 0.0) - base["cost_per_successful_op_usd"], 6),
        }

    result = {
        "mode": comparison_mode,
        "baseline_env": baseline_env,
        "staging_env": staging_env,
        "baseline": base,
        "staging": stag,
        "candidate_evidence": ev,
        "deltas": deltas,
        "compared_at": datetime.now(UTC).isoformat(),
    }
    recommendation.staging_comparison = result
    db.commit()
    return result
