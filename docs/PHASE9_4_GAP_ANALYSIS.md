# Phase 9.4 capability mapping

The existing worker store, synthetic session storage, DTOs, component library and public demo provide the foundation. Management screens need role-aware routes and shared revisions of submitted dossiers. The public demo remains a separate store. All interactions in this phase are local previews.

| Action | Existing capability | Phase 9.4 treatment |
| --- | --- | --- |
| List templates and inspect fields, rules and actions | GET /templates | Supported API, synthetic read-only view |
| Create, list and assign work orders | Work order create/list/assign API | Supported API, local mock actions |
| Inspect session, progress, evidence and next action | Session and evidence read APIs | Supported API, shared worker mock state |
| View submitted dossier and export | Report read and export APIs | Supported API, local preview and synthetic HTML export |
| Review, request rework, escalate | Report review API | Supported API, local version-bound decisions |
| Search, filter and paginate | Client presentation of loaded records | Mock data only |
| Worker directory and order activity feed | No dedicated directory or activity feed | Missing capability; use labeled synthetic worker and recorded local changes |
| Edit template, checklist or validation rules | No write API | Read-only and deferred |
| Browse users or system-wide audit | No general directory or audit listing | Read-only synthetic profiles and dossier review history only |
| Inspect provider diagnostics | Authorized diagnostics API | Read-only synthetic status; no credentials or controls |
| Change billing, models or provider configuration | Outside scope | Intentionally deferred |

Frontend role checks demonstrate navigation behavior. Backend authorization remains authoritative when a live integration is introduced.
