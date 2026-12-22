"""One explicitly authorized synthetic FreeModel attempt. Never exports traces."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.ai.providers.freemodel import freemodel_registrations
from app.ai.providers.freemodel_budget import MemoryBudget, MODEL_MULTIPLIERS
from app.ai.providers.health import HealthRegistry, MemoryHealthStore
from app.ai.providers.router import ProviderRouter, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource
from app.core.config import get_settings
from app.core.errors import AppError
from .runner import load_cases

MARKER = Path(__file__).resolve().parents[2] / "tmp" / "phase685-smoke.json"


async def execute(settings, transport=None):
    # Transport injection is for offline tests only.
    from app.ai.providers.freemodel import FreeModelAdapter
    from app.ai.providers.health import Scope
    from app.ai.providers.router import Registration
    now = datetime.now(timezone.utc)
    budget = MemoryBudget(now, 0)
    if transport is None:
        registrations = freemodel_registrations(settings, budget)
    else:
        registrations = (Registration(Scope("freemodel", settings.freemodel_model, "text"),
            FreeModelAdapter(settings, budget, transport=transport), billing="free"),)
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), registrations)
    case = next(c for c in load_cases() if c.case_id == "observation_extraction-01")
    source = uuid5(NAMESPACE_URL, "pramaan:synthetic:" + case.case_id)
    request = RouteRequest(uuid4(), "text", TextInput(
        sources=(TextSource(id=source, text=case.input["text"]),), field_keys=("length",)),
        (source,), consent=True, synthetic=True, max_attempts=1)
    try:
        result = await router.route(request, TextExtraction)
        candidates = result.value.candidates
        expected = case.expected_output
        passed = (len(candidates) == 1 and candidates[0].field_key == expected["field_key"]
                  and candidates[0].value == expected["value"]
                  and candidates[0].unit == expected["unit"] and candidates[0].source_id == str(source))
        outcome = "pass" if passed else "fail"
    except AppError:
        outcome = "blocked"
    reports = router.observability.recent()
    return {"case_id": case.case_id, "status": outcome, "attempts": [
        {"provider": a.provider, "outcome": a.outcome, "failure_detail": a.failure_detail,
         "http_status": a.http_status, "latency_ms": a.latency_ms}
        for a in reports[0].attempts] if reports else []}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-current-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.execute or not args.confirm_current_free_tier:
        parser.error("Both explicit execution and current free-tier confirmation are required")
    logging.disable(logging.CRITICAL)
    base = get_settings()
    if (base.enable_paid_llm or not base.freemodel_api_key
            or base.freemodel_model not in MODEL_MULTIPLIERS
            or base.freemodel_base_url.rstrip("/") != "https://freemodel.in/v1"):
        parser.error("Unsafe or incomplete configuration")
    settings = base.model_copy(update=dict(ai_mode="live", enable_live_llm=True,
        enable_paid_llm=False, enable_freemodel=True, freemodel_account_confirmed_free=True,
        enable_future_agi=False, enable_live_speech=False, enable_live_vision=False,
        llm_text_order="freemodel", provider_free_tier_allowlist="freemodel", llm_max_calls=1))
    MARKER.parent.mkdir(parents=True, exist_ok=True)
    try:
        with MARKER.open("x", encoding="utf8") as f:
            json.dump({"status": "attempt_started"}, f)
    except FileExistsError:
        parser.error("Attempt marker exists; review it and provider usage before any recovery")
    result = asyncio.run(execute(settings))
    MARKER.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
