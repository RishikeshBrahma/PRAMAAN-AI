from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np

from app.intelligence.schemas import Modality


@dataclass(frozen=True)
class Quality:
    status: Literal['acceptable', 'poor', 'unknown']
    signals: tuple[str, ...]
    sharpness: float | None = None
    brightness: float | None = None
    contrast: float | None = None


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Read supported image headers before allocating a decoded image."""
    if data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) >= 24 and data[12:16] == b'IHDR':
        return int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    if data.startswith(b'\xff\xd8'):
        offset = 2
        while offset + 4 <= len(data):
            if data[offset] != 0xff:
                return None
            while offset < len(data) and data[offset] == 0xff:
                offset += 1
            if offset >= len(data):
                return None
            marker = data[offset]
            offset += 1
            if marker in {0xd8, 0xd9, 0xda} or offset + 2 > len(data):
                return None
            length = int.from_bytes(data[offset:offset + 2], 'big')
            if length < 2 or offset + length > len(data):
                return None
            if marker in {0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf} and length >= 7:
                return int.from_bytes(data[offset + 5:offset + 7], 'big'), int.from_bytes(data[offset + 3:offset + 5], 'big')
            offset += length
    if len(data) >= 30 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        if data[12:16] == b'VP8X':
            return int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1
        if data[12:16] == b'VP8 ' and data[23:26] == b'\x9d\x01\x2a':
            return int.from_bytes(data[26:28], 'little') & 0x3fff, int.from_bytes(data[28:30], 'little') & 0x3fff
        if data[12:16] == b'VP8L' and data[20] == 0x2f:
            bits = int.from_bytes(data[21:25], 'little')
            return (bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1
    return None


def assess(data: bytes, modality: Modality, *, max_bytes: int, min_sharpness: float = 30.0) -> Quality:
    """Measure available signals only. The image threshold is a local heuristic."""
    if not data or len(data) > max_bytes:
        return Quality('poor', ('empty_or_oversized',))
    if modality == 'image':
        dimensions = image_dimensions(data)
        if not dimensions or min(dimensions) <= 0 or dimensions[0] * dimensions[1] > 16_000_000:
            return Quality('poor', ('image_dimensions_invalid_or_excessive',))
        try:
            image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None or image.size == 0:
                return Quality('poor', ('image_decode_failed',))
            sharpness = float(cv2.Laplacian(image, cv2.CV_64F).var())
            brightness, contrast = float(image.mean()), float(image.std())
            signals = ['image_sharpness_measured']
            if sharpness < min_sharpness:
                signals.append('image_blurred')
            if brightness < 35:
                signals.append('image_low_light')
            if contrast < 8:
                signals.append('image_low_contrast')
            return Quality('poor' if len(signals) > 1 else 'acceptable',
                           tuple(signals), sharpness, brightness, contrast)
        except cv2.error:
            return Quality('poor', ('image_decode_failed',))
    if modality == 'document':
        return Quality('unknown' if data.startswith(b'%PDF-') else 'poor', ('pdf_header_checked',))
    if modality == 'text':
        try:
            return Quality('acceptable' if data.decode('utf-8').strip() else 'poor', ('utf8_checked',))
        except UnicodeDecodeError:
            return Quality('poor', ('invalid_utf8',))
    return Quality('unknown', ('audio_quality_unmeasured',))
