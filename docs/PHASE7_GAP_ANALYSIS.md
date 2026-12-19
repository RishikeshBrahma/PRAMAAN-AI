# Phase 7 gap analysis

## Existing coverage

TaskService and the repositories already enforce assignment access, idempotency, audit and durable session state. IntelligenceService records immutable observations and recomputes normalization, conflicts, rules, confidence, graph and next actions. Speech, image and document services already own extraction and the provider router owns fallback, budgets and health. The Phase 6.6 scenario verified these independently across process restart.

## Gap and scope

There is no single workflow entry point coordinating these services and returning a consistent outcome. Human escalation also lacks an explicit worker request. Add a bounded LangGraph per-event workflow and an additive API route, with the console as an HTTP client. Reuse existing service authorization and writes. Human actions remain explicit.

PostgreSQL session revisions, immutable observations, idempotency records and audit events provide recovery. A LangGraph checkpoint would duplicate that state and introduce a second transaction boundary. No checkpointer, agent, new database or background loop is planned. Each invocation reloads current state and processes at most one requested event.

The earlier workflow document proposed report generation and formal review. Those remain outside Phase 7. No LLM determines authority or validation rules.
