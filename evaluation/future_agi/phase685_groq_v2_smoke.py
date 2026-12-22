"""Separately authorized Groq compatibility smoke. No automatic retries."""
import argparse
import asyncio
import json
import logging
from pathlib import Path

from app.core.config import get_settings
from .phase685_alternative_smoke import execute, prepare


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
    marker = Path(__file__).resolve().parents[2] / "tmp" / "phase685-groq-v2-smoke.json"
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        with marker.open("x", encoding="utf8") as stream:
            json.dump({"status": "attempt_started"}, stream)
    except FileExistsError:
        parser.error("Attempt marker exists; review provider usage")
    result = asyncio.run(execute(settings, "groq"))
    marker.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
