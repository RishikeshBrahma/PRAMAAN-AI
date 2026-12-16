# Database design
PostgreSQL source of truth; UUID PKs, UTC timestamptz, foreign keys, migrations and explicit constraints. JSONB only for variable task schemas, structured values and metadata. Auth identity maps to profile; role assigned server-side. All session objects are scoped by work order and actor authorization.
| Table | Key fields / constraints |
|---|---|
| profiles | id (auth user UUID), role enum, display_name, language |
| task_templates | id, version, approved flag, schema_json, rules_json, actions_json, unique(id,version) or separate immutable version ID |
| work_orders | id, template_version_id FK, created_by, site, due_at, priority, status, revision |
| task_assignments | id, order_id, worker_id, assigned_by, active; at most one active assignment per order for MVP |
| task_sessions | id, order_id unique, worker_id, current_step, status, revision |
| evidence | id, session_id, modality, private object_key, sha256, mime, captured_at, processing_status, idempotency_key unique per session |
| observations | id, session_id, field_key, raw_value, normalized_value, unit, context_json, status, revision, supersedes_id, unique(session_id,field_key,revision) |
| observation_sources | observation_id, evidence_id, locator_json (page/bbox/audio time), composite key |
| graph_nodes | id, session_id, node_type, typed reference to observation/evidence/rule/derived field; validate session scope |
| evidence_edges | id, session_id, source_node_id, target_node_id, relation, unique edge; dependency subgraph acyclic |
| validation_results | id, session_id, snapshot_revision, rule_id/version, outcome, input_refs, details |
| conflicts | id, session_id, field_key, observation_refs, status, resolution_ref |
| action_queue | id, session_id, snapshot_revision, action_type, reason, score, status, attempts |
| reports | id, session_id, version, snapshot_revision, status, JSON snapshot, private PDF key |
| expert_reviews | id, report_id, reviewer_id, outcome, remarks, created_at |
| audit_events | id, session_id or order_id, actor_id, action, references, created_at; append-only |
| provider_attempts | id, request_id, session_id, provider, model, latency_ms, token usage, outcome, sanitized error, estimated cost |

Indexes: assignments(worker_id,active), sessions(order_id), evidence(session_id), observations(session_id,field_key), validation_results(session_id,snapshot_revision), audit_events(session_id,created_at). Use DB constraints plus service validation. No public evidence bucket. Signed URLs scoped to authorized users. Supabase RLS when direct client access is enabled; backend privileged credentials require explicit service authorization. Do not log JWTs or raw personal evidence. Define retention/deletion policy before real data. Store original evidence and revisions; hashes demonstrate byte integrity, not truth. LangGraph checkpoints are execution state; reconstruct canonical facts from DB; never allow two competing sources of truth.
```mermaid
erDiagram
 PROFILE ||--o{ TASK_ASSIGNMENT : receives
 TASK_TEMPLATE ||--o{ WORK_ORDER : defines
 WORK_ORDER ||--o{ TASK_ASSIGNMENT : has
 WORK_ORDER ||--o| TASK_SESSION : starts
 TASK_SESSION ||--o{ EVIDENCE : collects
 TASK_SESSION ||--o{ OBSERVATION : records
 OBSERVATION ||--o{ OBSERVATION_SOURCE : cites
 EVIDENCE ||--o{ OBSERVATION_SOURCE : supports
 TASK_SESSION ||--o{ VALIDATION_RESULT : checks
 TASK_SESSION ||--o{ REPORT : generates
 REPORT ||--o{ EXPERT_REVIEW : receives
 TASK_SESSION ||--o{ AUDIT_EVENT : logs
```
