# Phase 9.4 review

## Delivered

Added local supervisor, expert and administrator workspaces to the existing React application. Sign in at `/login` and select a preview role. The role selector changes the local identity while preserving the signed-in workspace in the current tab. The public demo remains isolated.

- Supervisors can inspect derived overview metrics, search and filter orders, create an order, assign a synthetic worker and independent expert, inspect progress and blockers, and open submitted versions.
- Experts can inspect their queue, dossier versions, linked sources, canonical and historical observations, evidence relationships and available deterministic results. They can record remarks, request targeted rework, escalate or complete review. Decisions reference the submitted version and session revision. A resubmission creates a new snapshot requiring a fresh review.
- Administrators can inspect read-only synthetic templates, checklist fields, required evidence, rules, profile roles, provider policy and local review records. No credentials or configuration controls are exposed.
- Shared navigation, responsive tables, pagination, status labels, loading, empty, error and permission states use the existing component and token system.

See the [capability analysis](PHASE9_4_GAP_ANALYSIS.md) and [screenshots](frontend/phase9_4_screenshots/). The screenshot set includes desktop management screens and mobile overview, dossier and rework views.

## Verification

- TypeScript typecheck and ESLint passed.
- Vitest passed 28 tests across 8 files, including escalation and preservation of legacy review history.
- Production build passed. Vite reported a bundle-size warning and removed two dependency annotations.
- Playwright passed 38 tests with two workers, including the landing and worker regressions, assignment, cross-role rework and resubmission, revision history, direct-route denial, public isolation and layouts at 360, 390, 430, 768, 1024 and 1440 px.
- Browser screenshots were captured locally. Desktop order detail and mobile dossier were visually inspected against the available handoff patterns.

## Design and accessibility

The layout follows the navy rail, teal actions, restrained borders and existing typography in the manual handoff. Management tables stack on small screens and evidence panels stack below desktop widths. The preview role switch and synthetic status messaging are development controls without corresponding production design screens. Keyboard-operable native controls and dialog focus handling are included. Automated viewport checks cover overflow. Screen-reader, device and formal contrast audits remain open.

## Boundaries and next integration

All data and decisions remain local simulations. Session storage is tab-scoped and cleared on sign-out. The role selector and route guards demonstrate navigation only and provide no security boundary. The backend must enforce authentication, ownership, independent reviewer assignment, idempotency and revision checks.

The API has no worker or expert directory, template editing, general user administration or system-wide audit listing. The local audit view shows review records only. Live provider diagnostics, source retrieval, report HTML/PDF export and server-generated calculations require authorized backend integration. Synthetic HTML export is available locally, and PDF export is disabled. The supplied fixtures do not contain deterministic calculation results or full graph snapshots. The viewer supports those records when supplied.

Phase 9.5 should resolve live identity and API integration, authorized directory sourcing, source access, server-side version recovery and accessibility review. Backend code, database schemas, dependencies and safety defaults were unchanged. No live services were called.
