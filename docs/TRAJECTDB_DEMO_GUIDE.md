# TrajectDB failure investigation demo

The demo investigates one synthetic width extraction. It records the original
failure, retrieves its history with SQL, evaluates a mocked alternative and
checks the original evidence and review decision. The alternative still needs
human confirmation.

## Run on Windows

From the PRAMAAN repository root, configure the existing checkout once in
PowerShell. Adjust the checkout path if needed. The project Python environment
must contain the PRAMAAN backend dependencies and pytest.

```powershell
$trajectRoot = "C:\Users\rishi\Downloads\trajectdb"
$env:TRAJECTDB_LIB_PATH = "$trajectRoot\target\release\trajectdb.dll"
$env:PYTHONPATH = "backend;.;$trajectRoot\sdk\python"
$env:AI_MODE = "mock"
```

Run the entire demo with one command.

```powershell
.\.venv\Scripts\python.exe -m evaluation.trajectdb_poc.demo
```

The command prints the SQL-retrieved history and comparison, then writes
`evaluation/trajectdb_poc/demo_results.json`. Rerunning replaces this demo
report. Use `--output <path>` to choose another destination.

## What runs

| Operation | Implementation |
| --- | --- |
| Original extraction | Synthetic 28 m fixture with a pre-existing synthetic confirmation |
| Recording | Real embedded DLL, in-memory database, `open` and `ingest_span` |
| Investigation | Real `query` calls filter the failed extraction and retrieve the original trace |
| Alternative | Mocked 2.8 m candidate from the same source, kept unconfirmed |
| Validation | PRAMAAN deterministic evaluator and planner return unknown and request confirmation |
| Branch | Simulated separate trace with parent and branch-of references |
| Preservation | SQL compares original spans before and after; fixture observations and review are compared in memory |

The original range rule fails. The candidate's rule outcome is unknown because
it lacks confirmation. The candidate does not establish the true measurement.
Trace timestamps are synthetic and ordered for presentation. The report
contains generated identifiers, fixed labels and synthetic values. Raw
evidence and prompts are not recorded. The fixture contains source references
and observations, with no raw evidence file.

The embedded SDK has no native branch operation. Server-side copy-on-write
branching remains unverified. No server is contacted. No Rust rebuild, live
AI, hosted writes, production database changes or Future AGI integration changes
are required.

## 90-second presentation script

| Time | Action and narration |
| --- | --- |
| 0–15 s | Run the demo. “PRAMAAN captures a synthetic width of 28 meters. The range rule flags it as invalid for this fixture.” |
| 15–35 s | Point to the SQL history. “We retrieve the failed extraction and validation directly from the local TrajectDB database. The IDs link these steps to their source.” |
| 35–55 s | Point to the alternative. “We replay a mocked extraction of 2.8 meters using the same source. A separate trace keeps the experiment isolated.” |
| 55–75 s | Point to the validation and next action. “The alternative remains unconfirmed. The validator reports unknown and PRAMAAN requests human confirmation.” |
| 75–90 s | Point to the preservation checks and JSON. “The original spans, observation and review decision stayed unchanged. The sanitized report records the comparison. Native server branching remains unverified.” |

## Verification

```powershell
$env:PRAMAAN_TEST_TRAJECTDB_NATIVE = "1"
.\.venv\Scripts\python.exe -m pytest backend/tests/unit/test_trajectdb_demo.py backend/tests/unit/test_trajectdb_poc.py backend/tests/unit/test_intelligence.py -q -p evaluation.offline_guard
```

The local Windows run passed 19 tests with one LangChain deprecation warning.
The initial repeat test exposed a timestamp tie, which was fixed with
sequential synthetic timestamps. The final run passed with the DLL enabled.
Native tests are skipped without the explicit environment flag.
