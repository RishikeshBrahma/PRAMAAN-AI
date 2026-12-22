"""Local recording helpers. No provider or network imports."""
import audioop
import io
import json
import re
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "evaluation/future_agi/speech-recording-guide-v1.json"
RECORDINGS = ROOT / "recordings"


def load_guide():
    return json.loads(GUIDE.read_text(encoding="utf8"))["cases"]


def recording_path(filename, directory=RECORDINGS):
    if not re.fullmatch(r"multilingual_speech-(?:0[1-9]|10)\.wav", filename):
        raise ValueError("Invalid recording filename")
    if filename not in {c["filename"] for c in load_guide()}:
        raise ValueError("Filename absent from guide")
    return directory / filename


def convert_wav(data):
    with wave.open(io.BytesIO(data), "rb") as src:
        channels, width, rate, frames, compression, _ = src.getparams()
        if (channels not in (1, 2) or width not in (1, 2, 3, 4) or compression != "NONE"
                or not 8000 <= rate <= 192000 or not 0 < frames <= rate * 30):
            raise ValueError("Use uncompressed mono/stereo PCM audio up to 30 seconds")
        raw = src.readframes(frames)
        if len(raw) != frames * channels * width:
            raise ValueError("Truncated WAV")
    if width == 1:
        raw = audioop.bias(raw, 1, -128)
    raw = audioop.lin2lin(raw, width, 2)
    if channels == 2:
        raw = audioop.tomono(raw, 2, 0.5, 0.5)
    if rate != 16000:
        raw, _ = audioop.ratecv(raw, 2, 1, rate, 16000, None)
    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        dst.writeframes(raw)
    return out.getvalue()


def save_recording(filename, data, overwrite=False, directory=RECORDINGS):
    path = recording_path(filename, directory)
    converted = convert_wav(data)
    directory.mkdir(parents=True, exist_ok=True)
    with path.open("wb" if overwrite else "xb") as dst:
        dst.write(converted)
    return path
