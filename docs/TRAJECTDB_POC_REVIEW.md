# Phase 6.9 — Local TrajectDB experimental replay

## Verified outcome

The Windows embedded DLL (version 1.12.1) ingested 30 synthetic spans.
SQL retrieved 16 failed extraction, validation and planning steps in
0.7384 ms in the recorded run. All stored step metadata was checked, and
the original spans were compared before and after inserting alternative
spans. The five scenario results and SQL rows are in
`evaluation/trajectdb_poc/phase6_9-verified.json`.

## SDK and branching

The local checkout's `sdk/python/trajectdb.py` exposes embedded
`open`, `ingest_spans` and `query`. The C interface in
`include/trajectdb.h` has no branch operation. The SDK's
`TrajectClient.create_branch` and `diff_branches` call server endpoints
`/api/v1/branches` and `/api/v1/branches/diff`. The test exercises those
SDK methods with a captured transport. No server was contacted, so native
copy-on-write branching and server-side isolation remain unverified.

The embedded experiment simulates branches using separate trace IDs,
parent span references and branch-of attributes. Original spans are ingested
first and queried again after the alternative spans are inserted. This
verifies the logical isolation used here. The SQLite reference recorder is
also available without the native SDK.

## Scenarios

| Scenario | Alternative decision |
| --- | --- |
| Conflicting measurements | Retain the conflict and request confirmation |
| Incorrect extracted number | Compare 28 m with a mocked 2.8 m candidate from the same source and request confirmation |
| Missing evidence | Request evidence |
| Unreadable evidence | Request a clear image |
| Incorrect next action | Replace the simulated submit action with an evidence request |

PRAMAAN normalization, deterministic evaluation and planning assess the
fixtures. The incorrect-number fixture includes a pre-existing synthetic
confirmation. Its observation and decision are preserved, and the alternative
remains unconfirmed. Conflicting observations are never approved. The mocked
candidate provides no proof of the actual measurement.

## Privacy and scope

Only generated identifiers, fixed tool and outcome labels, and latency enter
the recorder. Mocked extraction and planning steps have zero recorded duration
because they are not timed independently. The JSON evaluation includes
synthetic comparison values and review decisions. No raw evidence or prompts
are stored in spans. The database is in memory. No production records,
migrations, Future AGI configuration, hosted services or live models are used.

## Windows execution

Run from the PRAMAAN root in PowerShell. Adjust the checkout path as needed.
Use a Python environment with PRAMAAN backend dependencies and pytest.
The verified run used the project virtual environment and SDK source from
the existing TrajectDB checkout. No Rust rebuild is needed.

```powershell
$trajectRoot = "C:\Users\rishi\Downloads\trajectdb"
$env:TRAJECTDB_LIB_PATH = "$trajectRoot\target\release\trajectdb.dll"
$env:PYTHONPATH = "backend;.;$trajectRoot\sdk\python"
$env:AI_MODE = "mock"
$env:PRAMAAN_TEST_TRAJECTDB_NATIVE = "1"
.\.venv\Scripts\python.exe -m evaluation.trajectdb_poc.replay --embedded-probe --output evaluation/trajectdb_poc/native-run-new.json
.\.venv\Scripts\python.exe -m evaluation.trajectdb_poc.replay --output evaluation/trajectdb_poc/reference-run-new.json
.\.venv\Scripts\python.exe -m pytest backend/tests/unit/test_trajectdb_poc.py backend/tests/unit/test_intelligence.py -q -p evaluation.offline_guard
```

Output paths must be new. To use the TrajectDB virtual environment, substitute
`$trajectRoot\.venv-trajectdb\Scripts\python.exe` after ensuring the
PRAMAAN dependencies and pytest are installed there. The native tests are
skipped unless explicitly enabled.

## Test results

The local DLL run passed ingestion, SQL filtering, stored metadata comparison
and original-span preservation. The test command above passed 17 tests with
one LangChain deprecation warning. Coverage includes sanitized recording,
logical branch lineage, immutable observation and review fixtures, planner
decisions, and the SDK branch request contract with simulated transport.
Native server branching remains unverified.

The earlier draft receipts are retained for reference. The verified receipt
linked above reflects the current implementation.
