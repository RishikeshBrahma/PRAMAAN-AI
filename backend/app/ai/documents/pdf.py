"""Bounded local PDF inspection and page extraction. PDFs are never executed."""
import math
import time
from typing import Literal

import cv2
import numpy as np
import pymupdf
from pydantic import BaseModel, Field

from app.ai.vision.ocr import OCR, OCRUnavailable
from app.core.config import Settings
from app.core.errors import AppError
from app.intelligence.schemas import PageRegion

# MuPDF diagnostics may contain document content. Surface sanitized errors only.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class PageSpan(BaseModel):
    text: str = Field(repr=False)
    region: PageRegion | None = None
    method: Literal['pdf_text', 'pdf_ocr']
    confidence: float | None = Field(default=None, ge=0, le=1)


class PageResult(BaseModel):
    page_number: int
    status: Literal['embedded', 'ocr', 'needs_ocr', 'ocr_unavailable', 'limited']
    spans: list[PageSpan] = Field(default_factory=list, repr=False)


def open_pdf(data: bytes):
    if not data.startswith(b'%PDF-'):
        raise AppError(415, 'unsupported_media', 'A PDF document is required.')
    try:
        doc = pymupdf.open(stream=data, filetype='pdf')
        if doc.needs_pass or doc.is_encrypted or (doc.metadata or {}).get('encryption'):
            doc.close()
            raise AppError(422, 'encrypted_pdf', 'Password-protected PDFs are unsupported.')
        if doc.is_repaired or not doc.is_pdf or doc.page_count < 1:
            doc.close()
            raise AppError(422, 'invalid_pdf', 'PDF integrity could not be verified.')
        return doc
    except AppError:
        raise
    except Exception:
        raise AppError(422, 'invalid_pdf', 'PDF integrity could not be verified.') from None


def inspect_pdf(data: bytes, max_pages: int) -> dict:
    with open_pdf(data) as doc:
        if doc.page_count > max_pages:
            raise AppError(422, 'page_limit', 'PDF exceeds the configured page limit.')
        try:
            for page in doc:
                rect = page.rect
                if not all(math.isfinite(v) and 0 < v <= 14400 for v in (rect.width, rect.height)):
                    raise ValueError()
        except Exception:
            raise AppError(422, 'invalid_pdf', 'PDF page dimensions are invalid.') from None
        return {'status': 'unknown', 'signals': ['pdf_integrity_checked'], 'page_count': doc.page_count}


def region_from_rect(rect) -> PageRegion | None:
    try:
        return PageRegion(x0=rect[0], y0=rect[1], x1=rect[2], y1=rect[3])
    except (ValueError, TypeError):
        return None


def embedded_spans(page) -> list[PageSpan]:
    flags = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES
    blocks = page.get_text('dict', flags=flags)['blocks']
    spans = []
    for block in blocks:
        if block.get('type') != 0:
            continue
        for line in block.get('lines', []):
            text = ''.join(s.get('text', '') for s in line.get('spans', [])).strip()
            if text:
                spans.append(PageSpan(text=text, region=region_from_rect(line.get('bbox')),
                                      method='pdf_text'))
            if len(spans) >= 500:
                return spans
    return spans


def needs_ocr(page, spans: list[PageSpan]) -> bool:
    text = ' '.join(s.text for s in spans)
    useful = sum(c.isalnum() for c in text)
    if useful < 8 or '\ufffd' in text:
        return True
    if useful < 400:
        area = page.rect.width * page.rect.height
        # Large scanned regions can coexist with a small embedded page header.
        try:
            for image in page.get_image_info():
                rect = pymupdf.Rect(image['bbox']) & page.rect
                if not rect.is_empty and rect.get_area() / area >= 0.35:
                    return True
        except Exception:
            return True
    return False


def render_for_ocr(page, settings: Settings) -> tuple[bytes, tuple[int, int]]:
    rect = page.rect
    scale = min(settings.pdf_render_dpi / 72,
                math.sqrt(settings.pdf_max_render_pixels / (rect.width * rect.height)) * 0.99)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
    if pix.width * pix.height > settings.pdf_max_render_pixels:
        raise OCRUnavailable()
    image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    if float(image.std()) < 35:
        image = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(image)
    ok, encoded = cv2.imencode('.png', image)
    if not ok:
        raise OCRUnavailable()
    return encoded.tobytes(), (pix.width, pix.height)


def extract_pages(data: bytes, settings: Settings, ocr: OCR) -> list[PageResult]:
    started = time.monotonic()
    results = []
    remaining_chars = 200_000
    with open_pdf(data) as doc:
        if doc.page_count > settings.pdf_max_pages:
            raise AppError(422, 'page_limit', 'PDF exceeds the configured page limit.')
        for index in range(doc.page_count):
            if time.monotonic() - started >= settings.pdf_processing_seconds or remaining_chars <= 0:
                results.extend(PageResult(page_number=n+1, status='limited') for n in range(index, doc.page_count))
                break
            try:
                page = doc.load_page(index)
                spans = embedded_spans(page)
                status = 'embedded'
                truncated = len(spans) >= 500
                if needs_ocr(page, spans):
                    status = 'needs_ocr'
                    if settings.enable_local_ocr:
                        try:
                            image, dims = render_for_ocr(page, settings)
                            lines = ocr.extract(image, dims)
                            truncated = truncated or len(lines) >= 500
                            sx, sy = page.rect.width / dims[0], page.rect.height / dims[1]
                            seen = {' '.join(s.text.split()).casefold() for s in spans}
                            for line in lines:
                                normalized = ' '.join(line.text.split()).casefold()
                                if normalized in seen:
                                    continue
                                seen.add(normalized)
                                r = line.region
                                # Rotated pages use different coordinate systems for rendering and text.
                                region = (PageRegion(x0=r.x*sx, y0=r.y*sy, x1=(r.x+r.width)*sx,
                                    y1=(r.y+r.height)*sy) if r and page.rotation == 0 else None)
                                spans.append(PageSpan(text=line.text, region=region, method='pdf_ocr',
                                                      confidence=line.confidence))
                            status = 'ocr' if lines else 'ocr_unavailable'
                        except (OCRUnavailable, ValueError, RuntimeError, cv2.error):
                            status = 'ocr_unavailable'
                page_budget = min(16_000, remaining_chars)
                bounded = []
                for span in spans:
                    if len(span.text) > 2000:
                        truncated = True
                        span = span.model_copy(update={'text': span.text[:2000]})
                    if len(span.text) > page_budget:
                        status = 'limited'
                        break
                    bounded.append(span)
                    page_budget -= len(span.text)
                    remaining_chars -= len(span.text)
                if truncated or len(spans) >= 1000:
                    status = 'limited'
                results.append(PageResult(page_number=index+1, status=status, spans=bounded))
            except AppError:
                raise
            except Exception:
                raise AppError(422, 'invalid_pdf', 'PDF page extraction failed.') from None
    return results
