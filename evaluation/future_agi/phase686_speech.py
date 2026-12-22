"""Local speech fixture preparation and explicitly authorized Sarvam STT evaluation."""
import argparse
import asyncio
import hashlib
import io
import json
import logging
import random
import struct
import unicodedata
import wave
from pathlib import Path
from time import monotonic
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import ProviderRouter, Registration, RouteRequest
from app.ai.speech.sarvam import SarvamAdapter, SpeechInput, TranscriptResult, validate_wav
from app.core.config import get_settings
from app.core.errors import AppError
from .runner import load_cases

LANG = {"en": "en-IN", "hi": "hi-IN", "or": "od-IN", "hi-en": "hi-IN", "or-en": "od-IN"}
NOISY = {"multilingual_speech-04", "multilingual_speech-08"}
NUMBER_PHRASES = {
    12: ("twelve", "बारह", "बारह", "ବାର"),
    1.5: ("one point five", "डेढ़", "डेढ़", "एक दशमलव पाँच", "ଦେଢ଼", "ଏକ ଦଶମିକ ପାଞ୍ଚ"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def noise_wav(data, seed):
    validate_wav(data)
    rng = random.Random(seed)
    with wave.open(io.BytesIO(data), "rb") as src:
        params = src.getparams()
        raw = src.readframes(src.getnframes())
    samples = [max(-32768, min(32767, x + rng.randint(-700, 700)))
               for (x,) in struct.iter_unpack("<h", raw)]
    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams(params)
        dst.writeframes(struct.pack("<" + "h" * len(samples), *samples))
    return out.getvalue()


def speech_cases():
    return [c for c in load_cases() if c.category == "multilingual_speech"
            and c.required_execution_mode == "real_inference"]


def prepare_assets(source_dir, target):
    cases = speech_cases()
    for case in cases:
        src = source_dir / (case.case_id + ".wav")
        if not src.is_file():
            raise ValueError("Missing local recording: " + case.case_id)
        validate_wav(src.read_bytes())
        if (target / src.name).exists():
            raise ValueError("Existing asset: " + case.case_id)
    if (target / "manifest.json").exists():
        raise ValueError("Existing manifest")
    target.mkdir(parents=True, exist_ok=True)
    manifest = []
    for case in cases:
        src = source_dir / (case.case_id + ".wav")
        if not src.is_file():
            raise ValueError("Missing local recording: " + case.case_id)
        raw = src.read_bytes()
        validate_wav(raw)
        data = noise_wav(raw, case.case_id) if case.case_id in NOISY else raw
        path = target / src.name
        with path.open("xb") as f:
            f.write(data)
        manifest.append(dict(case_id=case.case_id, file=path.name, sha256=digest(data),
                             source_sha256=digest(raw), condition="noise" if case.case_id in NOISY else "clean",
                             reviewed=False))
    with (target / "manifest.json").open("x", encoding="utf8") as f:
        json.dump(manifest, f, indent=2)


def words(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    clean = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    return clean.split()


def word_errors(reference, actual):
    a, b = words(reference), words(actual)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j-1] + (x != y)))
        row = new
    return row[-1], len(a)


def score(case, transcript, source_id):
    ref = case.input["synthetic_speech_script"]
    errors, count = word_errors(ref, transcript)
    value = case.expected_output["value"]
    # Conservative lexical check. Spoken number variants require human review.
    normalized = "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in transcript)
    import re
    nums = re.findall(r"\d+(?:\.\d+)?", normalized)
    numeric_match = None
    if value is not None:
        numeric_match = (str(value).removesuffix(".0") in nums or any(
            words(phrase) == words(transcript)[i:i + len(words(phrase))]
            for phrase in NUMBER_PHRASES.get(value, ())
            for i in range(len(words(transcript)))))
    return dict(word_errors=errors, reference_words=count, wer=errors / count if count else None,
                critical_number_match=numeric_match, source_id=str(source_id),
                confirmation_required=value is None or numeric_match is not True,
                confirmation_basis="local conservative rule; human review required")


async def evaluate(settings, case, audio, transport=None):
    source = uuid5(NAMESPACE_URL, "pramaan:synthetic:" + case.case_id)
    validate_wav(audio)
    adapter = SarvamAdapter(settings.sarvam_api_key, "stt", enabled=True, transport=transport,
                           timeout=settings.provider_attempt_timeout_seconds)
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()),
        (Registration(Scope("sarvam", "saaras:v4", "stt"), adapter, billing="free"),))
    request = RouteRequest(uuid4(), "stt", SpeechInput(audio, LANG[case.input["language"]], True),
                           consent=True, synthetic=True, max_attempts=1)
    started = monotonic()
    metrics = None
    status = "blocked"
    try:
        result = await router.route(request, TranscriptResult)
        metrics = score(case, result.value.transcript, source)
        status = "scored"
    except AppError:
        pass
    report = router.observability.recent()[0]
    attempt = report.attempts[-1] if report.attempts else None
    return dict(case_id=case.case_id, dataset_version=case.dataset_version, status=status,
                execution_mode="mock_transport" if transport else "real_inference", provider="sarvam",
                latency_ms=round((monotonic() - started) * 1000, 1), metrics=metrics,
                attempts=len(report.attempts), outcome=attempt.outcome if attempt else "not_attempted",
                failure_detail=attempt.failure_detail if attempt else None,
                http_status=attempt.http_status if attempt else None)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("source", type=Path)
    prep.add_argument("target", type=Path)
    live = sub.add_parser("live")
    live.add_argument("assets", type=Path)
    live.add_argument("results", type=Path)
    live.add_argument("--execute", action="store_true")
    live.add_argument("--confirm-current-free-tier", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare_assets(args.source, args.target)
        return
    if not args.execute or not args.confirm_current_free_tier:
        parser.error("Explicit execution and current free allowance confirmation required")
    logging.disable(logging.CRITICAL)
    s = get_settings()
    if (s.enable_paid_llm or not s.sarvam_api_key or not s.sarvam_api_key.get_secret_value()
            or s.sarvam_speech_billing != "free"
            or "sarvam" not in ProviderRouter._order(s.provider_free_tier_allowlist,
                {"groq", "gemini", "openai", "sarvam", "freemodel"})):
        parser.error("Free billing, allowlist and credentials required")
    settings = s.model_copy(update=dict(ai_mode="live", enable_live_speech=True, enable_paid_llm=False,
        enable_live_llm=False, enable_live_vision=False, enable_freemodel=False,
        enable_future_agi=False, voice_provider_order="sarvam", llm_max_calls=1))
    manifest = json.loads((args.assets / "manifest.json").read_text(encoding="utf-8-sig"))
    cases = speech_cases()
    entries = {e["case_id"]: e for e in manifest}
    if len(entries) != len(manifest) or set(entries) != {c.case_id for c in cases}:
        parser.error("Manifest must contain exactly the speech cases")
    audio = {}
    for c in cases:
        e = entries[c.case_id]
        if e.get("reviewed") is not True or e["file"] != c.case_id + ".wav":
            parser.error("Reviewed audio required")
        data = (args.assets / e["file"]).read_bytes()
        if digest(data) != e["sha256"]:
            parser.error("Audio hash mismatch")
        validate_wav(data)
        audio[c.case_id] = data
    args.results.mkdir(parents=True, exist_ok=True)
    async def run():
        for c in cases:
            marker = args.results / (c.case_id + ".started.json")
            output = args.results / (c.case_id + ".result.json")
            if output.exists():
                continue
            try:
                with marker.open("x") as f:
                    json.dump({"status": "started"}, f)
            except FileExistsError:
                continue
            result = await evaluate(settings, c, audio[c.case_id])
            with output.open("x", encoding="utf8") as f:
                json.dump(result, f, indent=2)
            print(json.dumps(result))
    asyncio.run(run())


if __name__ == "__main__":
    main()
