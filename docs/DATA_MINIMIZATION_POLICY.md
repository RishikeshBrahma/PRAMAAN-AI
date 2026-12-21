# Task data minimization

## Scope and inventory

The registered policies cover the synthetic workflow fixture and rectangle fixture, version 1. They are examples and do not establish EY task requirements. Unregistered or changed templates fail closed for collection until a reviewed policy is added. The official task pack, permitted data categories and retention periods remain unconfirmed.

| Data | Purpose | Collection boundary |
| --- | --- | --- |
| Assignment and profile IDs | Authenticate and authorize task access | Existing role and assignment controls |
| Task field values and measurement context | Normalize, validate and link findings | Registered fields and source references only |
| Typed notes, audio, images and PDFs | Preserve evidence for the selected fields and authorized review | Policy-permitted modalities; avoid bystanders, contact details and identifiers |
| OCR text and transcripts | Locate source-supported candidates | Redact recognized identifiers in returned OCR text; reject sensitive transcripts and values |
| Revisions, graph, dossier and audit references | Explain changes and support review | Immutable history and existing access controls |
| Provider and workflow metrics | Diagnose processing | Allowlisted metadata only; no evidence or prompts |

## Enforcement and flow

The server resolves the policy from the assigned session and validates fields, purpose and modality before storage. Send `field_keys` on text and multipart evidence requests to bind evidence to selected fields. A completed field requires `purpose=human_correction` and prior observations. Legacy requests may omit selection only when the policy has exactly one possible field and it is eligible for collection. Ambiguous requests receive 422 and completed fields require an explicit correction. Conditional fields require their prerequisite in the canonical snapshot. Source binding is checked again during extraction and observation recording.

New evidence records carry the policy version and purpose. External processing requires a matching current policy and permitted fields and modality. Historical evidence remains available through authorized reads. Sources without a current binding require manual review and cannot be sent externally.

The planner selects only actions associated with current issues and avoids collection for completed fields. Exact duplicate submissions retain an alias for compatibility and reuse the private object; processing and recording must use the original reference. Different content may still be submitted to resolve conflicts. There is no semantic duplicate detector.

Text extraction sends bounded, explicitly labelled length and width measurements for selected fields. Unlabelled text and unsupported field formats require manual entry. The deterministic pattern filter detects some email, Indian phone, Aadhaar-like and PAN-like strings, including decimal digits in Devanagari and Odia. It rejects matching typed input and values, and redacts matching text in OCR views and external text fragments. It cannot reliably detect names, addresses, other identifiers, all scripts or sensitive content in pixels and audio. Ambiguous cases require source review and recapture.

External processing requires the existing explicit consent and routing controls. The task policy intersects provider and capability scopes with approved model scopes where applicable. Fallback cannot expand that set. Billing and live-mode gates remain in force. Speech synthesis accepts short task prompts. Cloud speech may receive the original audio and cloud vision receives decoded pixels. External image copies are re-encoded without metadata. Private original bytes remain intact for integrity and authorized review, including any embedded metadata. Capture only necessary content. Use manual entry when external processing is prohibited or consent is withheld.

Human confirmation remains necessary for observations. Refuse unsupported fields, modalities, ungrounded extraction, prohibited processing and mismatched sources. Escalate unresolved or out-of-authority issues to qualified review. No automated professional decision is made.
