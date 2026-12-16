# LangChain + LangGraph workflow
LangChain supplies structured extraction and prompt templates; LangGraph runs controlled state transitions. Neither decides professional safety or bypasses rules. Use one graph, bounded turns, persisted checkpoint keyed by session ID. Store IDs/revision rather than raw audio/PDF in checkpoints.
```mermaid
flowchart TD
 START --> Load[Load session / authorize / pin template]
 Load --> Route[Route modality]
 Route --> Extract[Local processing + provider router]
 Extract --> Normalize[Validate schema / normalize / attach sources]
 Normalize --> Persist[Persist candidate revisions atomically]
 Persist --> Validate[Graph invalidation + rules + conflicts]
 Validate --> Plan{Permitted next action}
 Plan -->|Need evidence| Prompt[Generate grounded prompt / TTS]
 Prompt --> Pause[Persist and await worker input]
 Pause --> Load
 Plan -->|Complete or escalate| Ready[Mark readiness; wait for submit]
 Ready --> Report[Explicit submit: JSON/PDF snapshot]
 Report --> Review[Human review / rework]
```
State fields: session_id, actor_id, template_version, snapshot_revision, input_event_id, modality, evidence_ids, candidate_refs, conflict_ids, missing_fields, validation_refs, next_action, status, retry_count, requires_expert_review, error_code. Persist per event; resume from DB, handle duplicate event IDs. For provider failure stop at recoverable state, not a tight graph loop. For unsupported professional request return escalation without invoking unrestricted tools. User confirmation produces an immutable revision, never edits original evidence. On review rework reopen collection with new snapshot. No arbitrary tools, web search or shell execution in task workflow. Instructions within evidence are data, not prompts. Prompt generation receives only validated action and evidence summary; deterministic fallback template if LLM unavailable. Use text fallback for TTS failure. Unit tests run graph with mock services and checkpoint restart; integration tests verify DB state and audit consistency.
