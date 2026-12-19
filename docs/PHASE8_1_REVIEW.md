# Phase 8.1 — Report presentation and usability

## Scope and decisions

The original PDF rendered every field as a generic key/value table. The
presentation layer now reads the existing immutable report and produces an
executive summary, canonical findings, non-canonical and historical findings,
validation issues, rule results, review remarks and authority limitations.
Short evidence and observation references resolve to full identifiers in the
technical appendix. The dependency diagram follows recorded dependency edges.
The complete graph, planning trace and audit records remain in the appendix.

Submission status describes the immutable snapshot. The review outcome is
shown separately and references to superseded observations are labeled
historical. Audit references are explicitly labeled as captured at submission
time. The export does not query a new audit history. Formula descriptions use
the existing rule identifiers and recorded values. Configuration parameters
absent from the snapshot are not inferred.

HTML and PDF use the same presentation data. HTML escapes untrusted content and
the existing response security policy remains in place. PDF rendering uses the
existing local fonts and shaping support. Logical Unicode is embedded as PDF
ActualText for text extraction. Tables repeat headers and keep rows together
when possible. Oversized rows may split across pages.

No report schema, JSON contract, stored observations, database migration,
validation rule, provider or authorization behavior changed.

## Verification

The synthetic sample can be regenerated with

```powershell
.venv/Scripts/python.exe evaluation/dossier_demo.py
```

Presentation tests cover a completed dossier, historical reviewer references,
unresolved multimodal evidence, safe HTML, provenance and JSON preservation.
The sample was rendered to page images and visually inspected for layout,
pagination, headings, diagram labels, and Hindi and Odia shaping. PDF text
extraction was checked for the original Hindi and Odia review phrases.

The full regression command uses an isolated local PostgreSQL cluster.
Live AI, paid execution and hosted traces remain disabled.

The final run passed 161 backend tests with 5 skipped and one upstream
LangGraph deprecation warning. All 13 Streamlit tests passed. The isolated
PostgreSQL dossier restart and rework scenario passed. Skips cover opt-in
PostgreSQL scenarios, hosted storage and the optional Future AGI SDK.
The generated sample contains 9 pages, all visually inspected.

```powershell
.venv/Scripts/python.exe evaluation/multimodal_readiness.py --postgres-bin "C:/Program Files/PostgreSQL/17/bin" --dossiers --regression
test_ui/.venv/Scripts/python.exe -m unittest discover -s test_ui/tests -q
```

## Limitations

The diagram presents canonical dependency paths and rule links. Conflict and
supersession edges remain in the complete graph appendix. The available rule
snapshot does not include all configured bounds or tolerances. Font coverage
is limited to the bundled faces. The sample is synthetic and does not establish
field accuracy or professional certification.
