# Phase 8 gap analysis

The existing session, observation history, intelligence snapshots, private evidence
and assignment checks supply authoritative dossier inputs. The Phase 7 graph
handles collection events and explicit escalation. The repository already has
append-only audit events and actor-scoped idempotency. Reuse these facilities.

The contract proposes report submission, retrieval, PDF and review routes, but
they have no implementation. There is no persisted report or review history,
expert queue, review mutation or rendering service. Add immutable dossier and
review rows, transactional session transitions and a source-scoped audit view.
Keep report snapshots in PostgreSQL and render exports from those snapshots.
No additional object store or graph checkpoint is needed.

The proposed state model uses existing session status plus submitted and reviewed
states. Rework returns the session to collection while preserving each submitted
revision. Explicit escalation remains available for unresolved or out-of-authority
work. Review outcomes describe human review only and carry no certification.
Only assigned experts may review, and workers cannot review their own work.

Use ReportLab with shaping support for PDF and standard-library escaping for
HTML. Rendering is isolated from submission so failures can be retried without
changing the authoritative snapshot. The existing Streamlit app remains an
HTTP-only client. The supplied synthetic task remains a test fixture.
