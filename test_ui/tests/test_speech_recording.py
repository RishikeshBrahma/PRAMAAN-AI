import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from speech_recording import convert_wav, load_guide, recording_path, save_recording


def wav(rate=48000, channels=2, seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        f.writeframes(b"\x00\x10" * (rate * seconds * channels))
    return out.getvalue()


class RecordingTests(unittest.TestCase):
    def test_conversion(self):
        with wave.open(io.BytesIO(convert_wav(wav())), "rb") as f:
            self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 16000))
            self.assertAlmostEqual(f.getnframes() / 16000, 1, places=3)
        with self.assertRaises(ValueError):
            convert_wav(wav(rate=8000, seconds=31))

    def test_filenames_and_overwrite(self):
        self.assertEqual(len(load_guide()), 10)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("../escape.wav", "multilingual_speech-11.wav", "x.wav"):
                with self.assertRaises(ValueError):
                    recording_path(name, root)
            name = load_guide()[0]["filename"]
            path = save_recording(name, wav(), directory=root)
            original = path.read_bytes()
            with self.assertRaises(FileExistsError):
                save_recording(name, wav(), directory=root)
            self.assertEqual(path.read_bytes(), original)
            save_recording(name, wav(), overwrite=True, directory=root)
