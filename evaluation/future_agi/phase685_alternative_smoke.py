"""Explicit, single-attempt synthetic Groq or Gemini extraction smoke test."""
import argparse
import asyncio
import json
import logging
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import ProviderRouter, Registration, RouteRequest
from app.ai.providers.text import TextAdapter, TextExtraction, TextInput, TextSource
from app.core.config import get_settings
from app.core.errors import AppError
from .runner import load_cases


def prepare(settings, provider, confirmed):
    if provider not in {"groq", "gemini"} or not confirmed or settings.enable_paid_llm:
        raise ValueError("Explicit free-tier confirmation and paid-disabled configuration required")
    key = getattr(settings, provider + "_api_key")
    model = getattr(settings, provider + "_text_model")
    billing = getattr(settings, provider + "_text_billing")
    allowed = ProviderRouter._order(settings.provider_free_tier_allowlist,
                                    {"groq", "gemini", "openai", "sarvam", "freemodel"})
    if not key or not key.get_secret_value().strip() or not model or billing != "free" or provider not in allowed:
        raise ValueError("Configured credentials, model, free billing and allowlist are required")
    Scope(provider, model, "text")
    return settings.model_copy(update=dict(ai_mode="live", enable_live_llm=True,
        enable_paid_llm=False, enable_future_agi=False, enable_freemodel=False,
        enable_live_speech=False, enable_live_vision=False, llm_text_order=provider,
        provider_free_tier_allowlist=provider, llm_max_calls=1))


async def execute(settings, provider, transport=None):
    key = getattr(settings, provider + "_api_key")
    model = getattr(settings, provider + "_text_model")
    adapter = TextAdapter(provider, model, key, timeout=settings.provider_attempt_timeout_seconds,
                          transport=transport, live_enabled=True)
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()),
                            (Registration(Scope(provider, model, "text"), adapter, billing="free"),))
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
    parser.add_argument("--provider", choices=("groq", "gemini"), required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-current-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.execute or not args.confirm_current_free_tier:
        parser.error("Explicit execution and current free-tier confirmation are required")
    logging.disable(logging.CRITICAL)
    try:
        settings = prepare(get_settings(), args.provider, args.confirm_current_free_tier)
    except ValueError:
        parser.error("Unsafe or incomplete provider configuration")
    marker = Path(__file__).resolve().parents[2] / "tmp" / ("phase685-" + args.provider + "-smoke.json")
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        with marker.open("x", encoding="utf8") as stream:
            json.dump({"status": "attempt_started"}, stream)
    except FileExistsError:
        parser.error("Attempt marker exists; review provider usage before further action")
    result = asyncio.run(execute(settings, args.provider))
    marker.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
