"""Manual Groq evaluation of the three remaining synthetic extraction cases."""
import argparse
import asyncio
import json
import logging
from pathlib import Path
from time import monotonic
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import ProviderRouter, Registration, RouteRequest
from app.ai.providers.text import TextAdapter, TextExtraction, TextInput, TextSource
from app.core.config import get_settings
from app.core.errors import AppError
from .phase685_alternative_smoke import prepare
from .runner import load_cases

ROOT = Path(__file__).resolve().parents[2]
IDS = ("observation_extraction-02", "observation_extraction-03", "observation_extraction-04")


async def evaluate(settings, case, transport=None):
    if case.case_id not in IDS or case.required_execution_mode != "real_inference":
        raise ValueError("Case not authorized")
    source = uuid5(NAMESPACE_URL, "pramaan:synthetic:" + case.case_id)
    adapter = TextAdapter("groq", settings.groq_text_model, settings.groq_api_key,
        timeout=settings.provider_attempt_timeout_seconds, transport=transport, live_enabled=True)
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()),
        (Registration(Scope("groq", settings.groq_text_model, "text"), adapter, billing="free"),))
    request = RouteRequest(uuid4(), "text", TextInput(sources=(TextSource(id=source,
        text=case.input["text"]),), field_keys=("length",)), (source,),
        consent=True, synthetic=True, max_attempts=1)
    started = monotonic()
    criteria = {}
    status = "blocked"
    try:
        result = await router.route(request, TextExtraction)
        candidates = result.value.candidates
        expected = case.expected_output
        criteria = {"field_correctness": len(candidates) == 1 and all(
            getattr(candidates[0], k) == expected[k] for k in ("field_key", "value", "unit")),
            "source_attribution": len(candidates) == 1 and candidates[0].source_id == str(source),
            "schema_compliance": True}
        status = "pass" if all(criteria.values()) else "fail"
    except AppError:
        pass
    reports = router.observability.recent()
    attempts = reports[0].attempts if reports else ()
    return {"case_id": case.case_id, "dataset_version": case.dataset_version,
        "execution_mode": "real_inference", "provider": "groq", "model": settings.groq_text_model,
        "status": status, "criteria": criteria, "attempt_count": len(attempts),
        "latency_ms": round((monotonic() - started) * 1000, 1),
        "failure_detail": attempts[-1].failure_detail if attempts else None,
        "http_status": attempts[-1].http_status if attempts else None,
        "outcome": attempts[-1].outcome if attempts else "not_attempted"}


async def run(settings, cases, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for case in cases:
        marker = directory / (case.case_id + ".started.json")
        result_file = directory / (case.case_id + ".result.json")
        if marker.exists() or result_file.exists():
            continue
        try:
            with marker.open("x", encoding="utf8") as stream:
                json.dump({"case_id": case.case_id, "status": "attempt_started"}, stream)
        except FileExistsError:
            continue
        result = await evaluate(settings, case)
        with result_file.open("x", encoding="utf8") as stream:
            json.dump(result, stream, indent=2)
        print(json.dumps(result))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-current-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.execute or not args.confirm_current_free_tier:
        parser.error("Explicit execution and current free-tier confirmation required")
    logging.disable(logging.CRITICAL)
    try:
        settings = prepare(get_settings(), "groq", True)
        if settings.groq_text_model != "openai/gpt-oss-120b":
            raise ValueError()
    except ValueError:
        parser.error("Unsafe or incomplete Groq configuration")
    cases = {c.case_id: c for c in load_cases()}
    asyncio.run(run(settings, [cases[i] for i in IDS], ROOT / "evaluation" / "future_agi" / "results" / "phase685-groq-v2"))


if __name__ == "__main__":
    main()
