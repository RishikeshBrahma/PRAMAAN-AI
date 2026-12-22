import asyncio
import io
import wave

import httpx
from pydantic import SecretStr

from app.core.config import Settings
from evaluation.future_agi.phase686_speech import (
    evaluate, noise_wav, score, speech_cases, word_errors,
)


def signal():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x00\x10" * 3200)
    return out.getvalue()


def test_fixture_conditions_and_unicode():
    cases = speech_cases()
    assert len(cases) == 10
    assert {c.input["language"] for c in cases} >= {"hi", "or", "en", "hi-en", "or-en"}
    assert word_errors("लंबाई बारह", "लंबाई बारह") == (0, 2)
    assert noise_wav(signal(), "test") == noise_wav(signal(), "test")
    assert noise_wav(signal(), "test") != signal()
    assert score(cases[1], "लंबाई बारह मीटर", "source")["critical_number_match"]
    assert score(cases[8], "बारह या तेरह", "source")["confirmation_required"]


def test_mock_stt_success_and_failure():
    settings = Settings(_env_file=None, app_env="test", ai_mode="live",
        enable_live_speech=True, sarvam_api_key=SecretStr("synthetic"),
        sarvam_speech_billing="free", provider_free_tier_allowlist="sarvam")
    case = speech_cases()[0]
    calls = []

    def success(request):
        calls.append(request)
        return httpx.Response(200, json={"transcript": "Synthetic length is twelve metres.",
                                         "language_code": "en-IN"})

    result = asyncio.run(evaluate(settings, case, signal(), httpx.MockTransport(success)))
    assert result["execution_mode"] == "mock_transport"
    assert result["metrics"]["wer"] == 0 and result["attempts"] == len(calls) == 1
    result = asyncio.run(evaluate(settings, case, signal(),
        httpx.MockTransport(lambda _: httpx.Response(503))))
    assert result["status"] == "blocked" and result["attempts"] == 1
