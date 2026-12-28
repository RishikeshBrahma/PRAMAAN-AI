# Track 4 failure diagnosis

The inspected checkout was on main, with no local feature branch. The existing
TrajectDB POC and tests were untracked and have been preserved. Searches of this
repository and the local TrajectDB checkout found no organizer practice runs,
answer key or Track 4 scoring instructions. Upstream benchmark runs and SDK tests
are not treated as organizer evaluation data.

## Reproduce from the repository root

The JSON diagnosis command uses Python 3.11 standard library only.

```powershell
python -m evaluation.trajectdb_poc.diagnose --export evaluation/trajectdb_poc/track4-synthetic.json --labels evaluation/trajectdb_poc/track4-synthetic-labels.json --compare synthetic-good synthetic-bad --synthetic --output track4-report.json
```

Choose a new output path each run. The supplied two-run, four-step example is
synthetic. Its labels demonstrate the scoring pipeline and do not measure
organizer-data performance. The recorded result has TP 2, FP 0, missed 0,
precision 1 and recall 1 on four labeled steps. Negative tests also verify a
false positive and a missed failure. No replay or model call is performed.

## Use actual TrajectDB runs

Export the following query from the existing TrajectDB SDK and pass its rows
array, or an object containing rows, to --export.

```sql
SELECT trace_id, span_id, parent_span_id, tool_name, name, start_ns, attributes
FROM spans ORDER BY start_ns
```

Alternatively use --database with a quiescent local embedded database file.
Configure PYTHONPATH to include the existing TrajectDB sdk/python directory and
TRAJECTDB_LIB_PATH to its built native library. The tool queries a temporary
copy so opening the SDK cannot modify the original. Do not use this option for
an actively written database or a database requiring external sidecars. Export
a consistent snapshot through the SDK in those cases. No SDK or DLL is bundled
in this repository. Native server branching is outside this tool.

Each row requires string trace_id/span_id, an optional parent_span_id, integer
start_ns and an attributes object. Adapt organizer exports explicitly if their
schema differs. Labels are a separate JSON array of trace_id, span_id and boolean
failed. Unknown or duplicate label references are rejected. Missing labels are
excluded, counted as unlabeled and never assumed successful. Undefined precision
or recall is null. Findings never consult the labels.

--compare accepts any two existing run identifiers chosen by the caller. The
first is the reference good run and the second the suspected bad run. No run ID
or answer is embedded in the detector. Alignment uses tool sequence and timestamp
order, identifies inserted/deleted steps and changed outcomes, and reports the
first divergence. Repeated tools, parallel execution and missing timestamps can
make this alignment ambiguous.

## Evidence and limits

Failure candidates come from explicit outcome/status values or the existing
POC's terminal name suffix. A failed ancestor is reported with its span reference
and signals as a causal hypothesis. No ancestor means no preceding cause is
claimed. Successful-looking but semantically wrong results can be missed.
Business validation failures may be correct safety behavior rather than tool
defects. Practice labels must define which interpretation they score.

Reports include selected execution metadata and identifiers, not full payloads.
Treat exports and reports as potentially private. Review them before publishing.
The input SHA-256 is checked before and after processing, output creation refuses
overwrite, and original trajectories are never edited. Existing POC alternative
replays remain explicitly simulated; this tool executes no replay.

## Verification

Four new tests plus existing replay/demo tests passed with the local native DLL
enabled, 14 passed and one existing LangGraph deprecation warning. This verifies
native ingestion/query, diagnosis, ancestor evidence, comparison, cycles,
duplicate rejection, partial-label denominators, false positives and missed
failures. Organizer accuracy remains unmeasured.

```powershell
$env:PYTHONPATH="backend;.;<trajectdb-checkout>/sdk/python"
$env:TRAJECTDB_LIB_PATH="<trajectdb-checkout>/target/release/trajectdb.dll"
$env:PRAMAAN_TEST_TRAJECTDB_NATIVE="1"
python -m pytest backend/tests/unit/test_track4_diagnosis.py backend/tests/unit/test_trajectdb_poc.py backend/tests/unit/test_trajectdb_demo.py -q -p evaluation.offline_guard
```

Without native opt-in the native test skips. The existing POC regression tests
also require the PRAMAAN backend dependencies. No hosted writes, migrations,
deployment or inference were performed. Repository publication was not attempted.
