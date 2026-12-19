"""Optional local Tesseract CLI adapter. No downloads or shell invocation."""
import csv
import io
import re
import shutil
import subprocess
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.intelligence.schemas import ImageRegion


class OCRSpan(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    text: str = Field(repr=False)
    region: ImageRegion | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class OCR(Protocol):
    model: str

    def extract(self, data: bytes, dimensions: tuple[int, int]) -> list[OCRSpan]: ...


class OCRUnavailable(Exception):
    pass


def parse_tsv(text: str, dimensions: tuple[int, int]) -> list[OCRSpan]:
    groups: dict[tuple[str, ...], list[tuple[str, ImageRegion, float | None]]] = {}
    width, height = dimensions
    try:
        for row in csv.DictReader(io.StringIO(text), delimiter='\t'):
            if row.get('level') != '5' or not (word := (row.get('text') or '').strip()):
                continue
            x, y, w, h = (int(row[k]) for k in ('left', 'top', 'width', 'height'))
            if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
                continue
            conf = float(row['conf'])
            confidence = conf / 100 if 0 <= conf <= 100 else None
            region = ImageRegion(x=x, y=y, width=w, height=h)
            key = tuple(row[k] for k in ('page_num', 'block_num', 'par_num', 'line_num'))
            groups.setdefault(key, []).append((word, region, confidence))
    except (ValueError, KeyError, TypeError):
        raise OCRUnavailable() from None
    spans = []
    for words in list(groups.values())[:500]:
        x, y = min(r.x for _, r, _ in words), min(r.y for _, r, _ in words)
        right, bottom = max(r.x + r.width for _, r, _ in words), max(r.y + r.height for _, r, _ in words)
        scores = [c for _, _, c in words if c is not None]
        spans.append(OCRSpan(text=' '.join(w for w, _, _ in words)[:2000],
            region=ImageRegion(x=x, y=y, width=right-x, height=bottom-y),
            confidence=sum(scores)/len(scores) if scores else None))
    return spans


class TesseractOCR:
    model = 'tesseract-local'

    def __init__(self, settings: Settings):
        self.settings = settings

    def extract(self, data: bytes, dimensions: tuple[int, int]) -> list[OCRSpan]:
        executable = shutil.which(self.settings.tesseract_executable)
        directory = Path(self.settings.tesseract_data_dir)
        languages = self.settings.tesseract_languages
        if (not self.settings.enable_local_ocr or not executable or not self.settings.tesseract_data_dir
                or not directory.is_dir()
                or any(not (directory / (lang + '.traineddata')).is_file() for lang in languages.split('+'))):
            raise OCRUnavailable()
        try:
            version = subprocess.run([executable, '--version'], capture_output=True, timeout=5, check=True)
            match = re.match(rb'tesseract v?([0-9][0-9.]{0,30})', version.stdout)
            if not match:
                raise OCRUnavailable()
            self.model = 'tesseract-' + match.group(1).decode('ascii') + '-' + languages.replace('+', '-')
            result = subprocess.run([executable, 'stdin', 'stdout', '--tessdata-dir', str(directory.resolve()),
                                     '-l', languages, '--psm', '3', 'tsv'], input=data,
                                    capture_output=True, timeout=15, check=True)
            if len(result.stdout) > 2_000_000:
                raise OCRUnavailable()
            return parse_tsv(result.stdout.decode('utf-8'), dimensions)
        except (OSError, subprocess.SubprocessError, UnicodeError):
            raise OCRUnavailable() from None
