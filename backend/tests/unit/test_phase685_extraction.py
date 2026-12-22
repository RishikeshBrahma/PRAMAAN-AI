import asyncio
import json
from uuid import NAMESPACE_URL, uuid5

import httpx
import pytest

from evaluation.future_agi.phase685_extraction import IDS, evaluate, run
from evaluation.future_agi.phase685_alternative_smoke import prepare
from evaluation.future_agi.runner import load_cases
from test_phase685_recovery import configured


def test_remaining_cases_only(tmp_path, monkeypatch):
    cases = {c.case_id: c for c in load_cases()}
    settings = prepare(configured().model_copy(update={"groq_text_model": "openai/gpt-oss-120b"}), "groq", True)
    calls = []

    async def fake_evaluate(settings, case):
        calls.append(case.case_id)
        return {"case_id": case.case_id, "status": "pass"}

    import evaluation.future_agi.phase685_extraction as module
    monkeypatch.setattr(module, "evaluate", fake_evaluate)
    (tmp_path / (IDS[0] + ".started.json")).write_text("{}")
    asyncio.run(run(settings, [cases[i] for i in IDS], tmp_path))
    asyncio.run(run(settings, [cases[i] for i in IDS], tmp_path))
    assert calls == list(IDS[1:])
    assert "observation_extraction-01" not in calls


def test_mocked_case_and_reject_successful_case():
    cases = {c.case_id: c for c in load_cases()}
    settings = prepare(configured().model_copy(update={"groq_text_model": "openai/gpt-oss-120b"}), "groq", True)
    source = uuid5(NAMESPACE_URL, "pramaan:synthetic:" + IDS[0])
    candidate = dict(field_key="length", value=150, unit="cm", source_id=str(source),
                     locator=None, uncertain=False)
    calls = []

    def respond(req):
        calls.append(1)
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps({"candidates": [candidate]})}}]})

    result = asyncio.run(evaluate(settings, cases[IDS[0]], httpx.MockTransport(respond)))
    assert result["status"] == "pass" and result["attempt_count"] == len(calls) == 1
    with pytest.raises(ValueError):
        asyncio.run(evaluate(settings, cases["observation_extraction-01"], httpx.MockTransport(respond)))
