"""Local synthetic PDF benchmark. No network or provider requests."""
import argparse
import statistics
import sys
import time
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.ai.documents.pdf import extract_pages
from app.ai.vision.ocr import TesseractOCR
from app.core.config import Settings


def fixture(count, kind):
    with pymupdf.open() as doc:
        for _ in range(count):
            page = doc.new_page(width=400, height=250)
            if kind in ('scanned', 'hybrid'):
                with pymupdf.open() as image_doc:
                    image_page = image_doc.new_page(width=400, height=250)
                    image_page.insert_text((30, 120), 'length: 13 m', fontsize=22)
                    image = image_page.get_pixmap().tobytes('png')
                page.insert_image(page.rect, stream=image)
                if kind == 'hybrid':
                    page.insert_text((20, 25), 'Synthetic header', fontsize=10)
            else:
                page.insert_text((30, 80), 'length: 13 m', fontsize=16)
        return doc.tobytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ocr', action='store_true', help='Enable installed local Tesseract')
    parser.add_argument('--tesseract', default='tesseract')
    parser.add_argument('--tessdata', default='')
    parser.add_argument('--runs', type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1 or (args.ocr and not args.tessdata):
        parser.error('Positive runs and a tessdata directory for OCR are required.')
    settings = Settings(_env_file=None, app_env='test', enable_local_ocr=args.ocr,
        tesseract_executable=args.tesseract, tesseract_data_dir=args.tessdata,
        tesseract_languages='eng', ai_mode='mock', enable_paid_llm=False, enable_future_agi=False)
    for kind in (('embedded', 'scanned', 'hybrid') if args.ocr else ('embedded',)):
        for count in (1, 5, 20):
            data = fixture(count, kind)
            elapsed = []
            statuses = []
            for _ in range(args.runs):
                start = time.perf_counter()
                pages = extract_pages(data, settings, TesseractOCR(settings))
                elapsed.append((time.perf_counter() - start) * 1000)
                statuses = sorted({p.status for p in pages})
            print(f'{kind} pages={count} bytes={len(data)} median_ms={statistics.median(elapsed):.1f}'
                  f' max_ms={max(elapsed):.1f} status={",".join(statuses)}')


if __name__ == '__main__':
    main()
