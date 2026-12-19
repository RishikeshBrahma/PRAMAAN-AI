# AI workflow

The backend uses one bounded LangGraph graph per explicit event. Existing services own
modality processing and provider routing. The deterministic intelligence engine owns
normalization, provenance, validation, conflicts, confidence and next actions. A result
can guide a human review and cannot make a professional or safety decision.

## Event lifecycle

```mermaid
flowchart TD
    A[Authenticated API event] --> B[Authorize and check idempotency]
    B --> C[Load current PostgreSQL session]
    C --> D{Event kind}
    D --> E[Speech service]
    D --> F[Image service]
    D --> G[Document service]
    D --> H[Typed extraction or record]
    D --> I[Human confirmation, escalation or interruption]
    D --> J[Resume read]
    E --> K[Refresh authoritative session]
    F --> K
    G --> K
    H --> K
    I --> K
    J --> K
    K --> L{Deterministic outcome}
    L --> M[Evidence, recapture or confirmation]
    L --> N[Conflict or candidates]
    L --> O[Escalated or ready for review]
    L --> P[Interrupted]
    M --> Q[Return and await next event]
    N --> Q
    O --> Q
    P --> Q
```

Use `POST /api/v1/sessions/{session_id}/workflow` with a bearer token and
`Idempotency-Key`. The body is a discriminated union with `kind` set to
`resume`, `transcribe`, `speech`, `text`, `image`, `document`, `record`,
`confirm`, `escalate` or `interrupt`. See the
[OpenAPI contract](../contracts/openapi.yaml) for fields. Upload evidence through the
existing routes first. Extraction returns reviewable candidates. Recording and
confirmation remain separate explicit actions. Image and document analysis can
record unconfirmed candidates when requested. Only the assigned worker can mutate
the session. Authorized reviewers and supervisors can inspect it.

The response contains the current session, an outcome, an optional service result
and an optional interruption code. Inspect the session's next action and issues for
the specific evidence request. A provider failure returns `interrupted` with
`provider_unavailable`. Retry with a new key after reviewing the situation. Reusing
the original key replays its recorded result. An explicit interruption ends that
event and preserves existing state. It does not lock the session against later events
or cancel an already running request.

## Persistence and limits

PostgreSQL remains authoritative. Each event reloads the session and writes through
the existing services, which retain immutable observations, revisions, idempotency
records and audit events. Resume reads current state after a restart. There is no
LangGraph checkpointer or second evidence store. The graph has no autonomous loop
and uses a recursion limit and a cooperative 75-second deadline. Existing service
timeouts still apply. Synchronous database and native processing cannot be forcibly
cancelled by this deadline. A mutation that finishes after the deadline retains its
result for safe replay.

Provider selection and billing policy remain with the existing router. The workflow
disables LangSmith tracing for its invocation and uses the existing optional
metadata-only observability interface. Hosted tracing and live AI remain disabled in
the verified configuration. Input evidence is data and cannot supply workflow rules.
Phase 8 adds explicit dossier submission and formal expert review through
dedicated authorized endpoints. Submission and review use the shared workflow
transition rules. A rework request preserves the submitted dossier and returns
the session to collection. The next submission creates a new dossier revision.
Review outcomes record human action and never certify a task.

See the [gap analysis](../../docs/PHASE7_GAP_ANALYSIS.md) and
[Phase 7 review](../../docs/PHASE7_REVIEW.md) for measurements and limitations.
