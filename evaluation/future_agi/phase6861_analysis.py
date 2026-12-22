"""Offline speech receipt analysis. Never invokes providers."""
import argparse
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from .phase686_speech import speech_cases

# Explicit, limited equivalents. No transliteration or fuzzy numeric matching.
PHRASES = {
    "twelve": "12", "बारह": "12", "ବାର": "12",
    "one point five": "1.5", "एक दशमलव पाँच": "1.5", "ଏକ ଦଶମିକ ପାଞ୍ଚ": "1.5",
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)
    # Keep decimal points inside numbers and combining marks inside words.
    text = re.sub(r"(?<=\d)\.(?=\d)", "DECIMALPOINT", text)
    text = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    tokens = text.casefold().replace("decimalpoint", ".").split()
    out = []
    phrases = sorted(((p.split(), n) for p, n in PHRASES.items()), key=lambda x: -len(x[0]))
    i = 0
    while i < len(tokens):
        for parts, number in phrases:
            if tokens[i:i + len(parts)] == parts:
                out.append(number)
                i += len(parts)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def critical_match(text, expected):
    if expected is None:
        return None
    if re.search(r"[-−+]\s*\d", unicodedata.normalize("NFKC", text)):
        return False
    tokens = normalize(text)
    if set(tokens) & {"not", "no", "or", "maybe", "hundred", "thousand", "नहीं", "या", "଼", "କିମ୍ବା"}:
        return False
    numbers = [t for t in tokens if re.fullmatch(r"\d+(?:\.\d+)?", t)]
    # Conflicting numbers or repeated alternatives require confirmation.
    return len(numbers) == 1 and float(numbers[0]) == float(expected)


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1]+1, row[j]+1, row[j-1]+(x != y)))
        row = nxt
    return row[-1]


def analyze(receipts, transcripts=None):
    cases = speech_cases()
    rows = []
    groups = defaultdict(list)
    for case in cases:
        path = receipts / (case.case_id + ".result.json")
        r = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        if r and (r.get("case_id") != case.case_id or r.get("execution_mode") != "real_inference"):
            raise ValueError("Receipt identity or execution mode mismatch")
        m = r.get("metrics") or {}
        row = dict(case_id=case.case_id, language=case.input["language"],
                   status=r.get("status", "missing"), condition="noise" if case.case_id.endswith(("04", "08")) else "clean",
                   original_errors=m.get("word_errors"), original_words=m.get("reference_words"),
                   normalized_errors=None, normalized_words=None, critical_match=None)
        if transcripts is not None and case.case_id in transcripts:
            ref = normalize(case.input["synthetic_speech_script"])
            actual = normalize(transcripts[case.case_id])
            row.update(normalized_errors=distance(ref, actual), normalized_words=len(ref),
                       critical_match=critical_match(transcripts[case.case_id], case.expected_output["value"]))
        rows.append(row)
        groups[row["language"]].append(row)

    def aggregate(items):
        result = {}
        for label in ("original", "normalized"):
            valid = [r for r in items if r[label+"_errors"] is not None and r[label+"_words"]]
            errors = sum(r[label+"_errors"] for r in valid)
            words = sum(r[label+"_words"] for r in valid)
            result[label] = dict(cases=len(valid), errors=errors, reference_words=words,
                                 wer=errors / words if words else None)
        return result
    return dict(mode="offline", aggregate=aggregate(rows),
                per_language={k: aggregate(v) for k, v in groups.items()},
                per_condition={k: aggregate([r for r in rows if r["condition"] == k])
                               for k in ("clean", "noise")}, cases=rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--receipts", type=Path, required=True)
    p.add_argument("--transcripts", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    transcripts = json.loads(args.transcripts.read_text(encoding="utf-8-sig")) if args.transcripts else None
    result = analyze(args.receipts, transcripts)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result["aggregate"], indent=2))


if __name__ == "__main__":
    main()
