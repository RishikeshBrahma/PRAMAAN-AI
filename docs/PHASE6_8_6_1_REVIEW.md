# Phase 6.8.6.1 Speech Quality Analysis

## Historical results

The ten historical real-inference receipts were read from speech-results
without modification. Micro WER sums word errors and reference words.

| Group | Cases | Errors / words | Original WER |
|---|---:|---:|---:|
| All | 10 | 34/62 | 54.84% |
| English | 3 | 6/18 | 33.33% |
| Hindi | 2 | 7/15 | 46.67% |
| Odia | 2 | 11/12 | 91.67% |
| Hindi-English | 2 | 7/13 | 53.85% |
| Odia-English | 1 | 3/4 | 75.00% |
| Clean | 8 | 24/51 | 47.06% |
| Noise | 2 | 10/11 | 90.91% |

Conditions follow the preparation rule for cases 04 and 08. These small,
unmatched groups cannot establish a causal noise effect. Ambiguous cases 09
and 10 have null historical critical-number matches and request confirmation.
Historical positive matches on other cases are lexical checks, not proof of
correct meaning. No raw transcripts were retained in the receipts.

## Normalization

The original scorer already applies NFKC, case folding and punctuation
separation while retaining combining marks. Differences in digit scripts,
written numbers, decimal formatting and code-mixed spelling can inflate WER.
The offline analyzer adds limited explicit number equivalents and preserves
decimal points and Indic combining marks. It does not transliterate or
translate code-mixed words. Its number check rejects multiple numbers,
common negation and alternatives, and signed numeric expressions. It remains
a conservative heuristic and needs human review.

Normalized WER is unavailable for the historical receipts. The analyzer
reports null rather than estimating it. If independently retained, authorized
transcripts exist, supply a local JSON object mapping case IDs to transcripts
with --transcripts. Keep that file private. Output contains counts only.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase6861_analysis --receipts speech-results --output speech-results/analysis-new.json
```

The versioned analysis is evaluation/future_agi/results/phase6861-analysis-v1.json.
No additional inference or hosted calls were made. Four focused offline tests
passed with one dependency warning. Historical receipts and fixtures remain
unchanged. No paid services or migrations were used.
