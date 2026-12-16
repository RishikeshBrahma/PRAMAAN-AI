# PRAMAAN AI — SRS v1.1

Backend-first revision: preserves v1.0 requirements below; the following amendments supersede inconsistent technology/interface choices.

## v1.1 amendments

- Temporary Streamlit HTTP test UI; React/TypeScript production client remains separate and is owned by frontend teammate.

- Groq, Gemini and OpenAI API provider adapters with capability-aware fallback; Sarvam remains primary STT/TTS. See LLM_FALLBACK.md.

- FastAPI versioned `/api/v1` contract is authoritative for implementation; see ../contracts/openapi.yaml.

- Supervisor creates and assigns work orders; worker selects assigned work and starts/resumes a session; expert reviews or requests rework. Enforce role and assignment access server-side.

- FR-17 (P0): fail over eligible LLM requests with bounded time/cost, schema validation, attempt audit and recoverable failure. FR-18 (P0): Streamlit test client consumes the same authenticated REST APIs as React. FR-19 (P0): assignment lifecycle and review permissions are enforced.

- AT-09: simulated Groq failure falls back to Gemini then OpenAI when eligible; all fail leaves evidence retained and no invented observation. AT-10: Streamlit can demonstrate assignment through review via HTTP; unauthorized access returns 403/404.

- The v1.0 proposed dates, targets and budget are planning assumptions; no provider availability or performance is guaranteed.

## Original SRS v1.0 content

PRAMAAN AI

### Software Requirements Specification

Active-perception-driven field task reality check copilot

EY Techathon 7.0  |  Challenge II: AI for every worker

Version 1.0  •  15 December 2026  •  Proposed MVP

### Executive summary

PRAMAAN AI is a voice-and-vision copilot that guides a frontline worker through one prescribed service task, captures source-linked evidence, detects missing or conflicting observations, applies deterministic validation rules, and prepares a review-ready task dossier. Its proposed differentiators are a Dynamic Evidence Graph and a Next Best Evidence Engine that select targeted clarification and evidence collection actions.

### Document status

This SRS translates the published EY PS2 into proposed product requirements. The organizer-specific task pack is not yet available in the supplied materials. The rooftop survey used for illustration is a simulation, not an official EY task. All numerical performance targets and technology choices are proposed, not achieved or mandated.

### Contents

1. Problem and proposed solution
2. Scope, actors and workflow
3. Functional requirements
4. Innovation and decision logic
5. Architecture, interfaces and data
6. Non-functional requirements
7. Verification and acceptance
8. Delivery, risks and references

### 1. Problem and proposed solution

### 1.1 Organizer problem statement

EY Challenge II requires a Field Task Reality Check copilot for one organizer-defined service task. Frontline workers handle speech, photographs, forms, job notes and incomplete evidence, potentially in noisy environments and Indian-language or code-mixed speech. The solution must guide the prescribed task, capture evidence, detect missing or conflicting observations, apply supplied validation rules and create a structured report for expert review. It must not make professional safety, medical, engineering, legal or financial decisions. [1, p. 1]

### 1.2 Problem impact and target users

Incomplete or unreadable evidence, incorrectly transcribed numbers and inconsistent observations can create review delays and repeat collection work. PRAMAAN AI targets workers collecting evidence and qualified reviewers evaluating task dossiers. The anticipated reduction in rework is a hypothesis to be tested, not an established market statistic.

### 1.3 Proposed solution

The copilot will accept spoken observations in Hindi, English and Odia (including code-mixed speech), photographs and task-pack documents. It will normalize extracted fields, preserve provenance, execute the supplied rules, and recommend the next permitted action. The worker receives concise voice prompts and can confirm or correct values. Unresolved items are explicitly recorded and sent to a reviewer.

### 1.4 Objectives

Improve task completeness and factual accuracy without inventing observations.

Resolve evidence gaps during the visit through adaptive collection.

Maintain an auditable relationship between every material fact and its source.

Handle speech uncertainty, poor images and conflicting evidence gracefully.

Keep professional judgments with qualified human reviewers.

### 2. Scope, actors and workflow

### 2.1 Scope and boundaries

| In scope (MVP) | Out of scope |

| --- | --- |

| One prescribed task, configurable checklist and rules | General-purpose field assistant or unrelated tasks |

| Voice, photographs, forms and PDFs; evidence validation | Autonomous safety or professional certification |

| Persistent task state, audit history and reviewer dossier | Training a foundation model; unauthorized scraped data |

| Offline capture and pending upload queue (P1) | Full offline multimodal inference (stretch) |

### 2.2 Actors

Worker: follows prompts, captures evidence and confirms observations. Reviewer: inspects evidence, requests corrections and handles professional decisions. Task administrator: configures approved checklist and validation rules; cannot introduce unapproved rules into the competition task.

### 2.3 Main workflow

1. Load approved task template and initialize session.

2. Prompt the worker for the next permitted checklist item.

3. Capture audio, photo or document; retain original evidence.

4. Extract and normalize observations; attach source references.

5. Validate mandatory fields, evidence quality and supplied rules.

6. Update the evidence graph; rank permissible clarification actions.

7. Repeat collection or mark unresolved items for escalation.

8. Generate a versioned dossier and submit for expert review.

### 2.4 Illustrative scenario (not organizer task)

A rooftop survey worker states a length of 20 m; a measurement image indicates 18 m. The system checks identity, units and measurement context before flagging a conflict. It requests permitted verification, retains both observations and invalidates dependent area calculations until resolved. If 18 m is confirmed with width 15 m, a supplied rectangular-area rule would produce 270 m². No structural feasibility conclusion is issued.

### 3. Functional requirements

Priority: P0 = required MVP; P1 = enhancement. Every requirement below is a proposed implementation of the challenge, unless identified as optional.

| ID / priority | System shall… |

| --- | --- |

| FR-01 / P0 | Load versioned organizer checklist, required fields, source types, ordering and validation rules. |

| FR-02 / P0 | Create, resume and persist task sessions, checklist state and outstanding questions. |

| FR-03 / P0 | Capture audio, transcribe declared languages and code-mixed speech, and return spoken and text prompts. |

| FR-04 / P0 | Request targeted confirmation for ambiguous or critical extracted values; preserve raw transcript. |

| FR-05 / P0 | Capture photographs; detect unreadable, blurred or missing evidence and request recapture. |

| FR-06 / P0 | Extract fields from documents and forms, using OCR when required, with page or region references. |

| FR-07 / P0 | Normalize units, asset identity, measurement type and time context; preserve raw values. |

| FR-08 / P0 | Link every material reported fact to original evidence or a traceable derivation. |

| FR-09 / P0 | Detect missing fields, invalid data and comparable contradictory observations without silently selecting a winner. |

| FR-10 / P0 | Execute supplied deterministic rules and calculations; record rule version, inputs and results. |

| FR-11 / P0 | Propagate corrected observations to affected calculations and rule results; retain old versions. |

| FR-12 / P0 | Rank permitted next actions by uncertainty, requirement importance, expected benefit and effort. |

| FR-13 / P0 | Display evidence quality, confirmation status and unresolved issues; avoid unsupported numerical confidence. |

| FR-14 / P0 | Generate structured JSON and PDF dossier with evidence references, exceptions and audit history. |

| FR-15 / P0 | Escalate out-of-authority requests and unresolved issues; never issue professional certification. |

| FR-16 / P1 | Provide live camera guidance and offline capture with retry and synchronization. |

### 4. Innovation and decision logic

### 4.1 Dynamic Evidence Graph (DEG)

The graph represents evidence, individual observation versions, canonical fields, rules and derived values as nodes. Typed links include supports, conflicts_with, supersedes, depends_on and validated_by. PostgreSQL stores durable records and NetworkX supports graph traversal and dependency analysis. Multiple conflicting observations remain distinct. A correction invalidates affected descendants and triggers deterministic recalculation; unresolved dependencies block final confirmed values.

### 4.2 Next Best Evidence Engine (NBEE)

For each unresolved issue, generate a finite set of actions from the approved task template: ask a question, recapture a photo, request a document, confirm a value or escalate. Filter actions by authority, prerequisites and required checklist ordering before ranking.

Proposed heuristic: Priority(a) = W(a) × U(a) × I(a) / (C(a) + ε). W is requirement importance, U is uncertainty, I is estimated information benefit, C is collection effort and ε is a positive constant. Inputs must be bounded and logged. Mandatory sequencing overrides scores. If no permitted action exists or retry limits are reached, escalate rather than loop indefinitely.

### 4.3 Semantic verification

Compare observations only when their asset, measurement type, time period and units are compatible. Normalize equivalent expressions such as 150 cm and 1.5 m. Where context is missing, ask for clarification. Do not treat a cumulative meter reading and monthly consumption as equivalent quantities.

### 4.4 Differentiation and research hypothesis

A fixed checklist collects information in predetermined order. PRAMAAN AI instead uses an auditable evidence dependency graph and adaptive action ranking to reduce unresolved errors and unnecessary collection steps. The proposed combination is a differentiation strategy, not a claim of worldwide novelty. Compare against fixed-checklist and prompt-only multimodal baselines.

### 5. Architecture, interfaces and data

### 5.1 Logical architecture

Mobile PWA → FastAPI → speech / vision / document adapters → structured extraction and normalization → evidence graph → deterministic validation → next-action planner → worker prompt or dossier → expert review. LangGraph coordinates state and permitted transitions; PostgreSQL persists session and audit records. The LLM proposes extracted observations and language responses, but cannot override validation or authority controls.

### 5.2 Proposed technology stack

| Component | Proposed technology |

| --- | --- |

| Worker and reviewer UI | React, TypeScript, Tailwind CSS; IndexedDB (P1) |

| Backend and orchestration | Python, FastAPI, Pydantic, LangGraph |

| Speech / multimodal extraction | Sarvam STT/TTS; Gemini Flash; provider adapters |

| Image and document processing | OpenCV, PaddleOCR, PyMuPDF, Pint |

| Evidence and persistence | NetworkX, PostgreSQL, Supabase Storage/Auth |

| Report and testing | ReportLab, Pytest, custom benchmark |

### 5.3 Interfaces

POST /tasks/sessions; GET /tasks/sessions/{id}; POST /sessions/{id}/evidence; POST /sessions/{id}/confirmations; GET /sessions/{id}/next-action; POST /sessions/{id}/reports; POST /reports/{id}/reviews. All session-scoped endpoints require authorization. Uploads use stable evidence identifiers and idempotency keys.

### 5.4 Data model

TaskTemplate: version, fields, rules, permitted actions. Session: template version, worker, state. Evidence: ID, modality, file reference, hash, timestamp, source locator. Observation: ID, field, raw and normalized values, source ID, context, confidence status, version. Edge: source, destination, relationship. ValidationResult: rule version, inputs, outcome. AuditEvent: actor, timestamp, action, prior/new references. Report: version, status, evidence references, unresolved issues.

### 6. Non-functional requirements

| ID | Requirement / proposed acceptance condition |

| --- | --- |

| NFR-01 | Reliability: no material report value without evidence or derivation; missing values remain explicit. |

| NFR-02 | Latency: target p95 ≤ 5 seconds for ordinary voice turns under declared test network; measure heavier uploads separately. |

| NFR-03 | Privacy: minimize personal data, obtain consent for recordings, restrict retention and disclose provider processing. |

| NFR-04 | Security: TLS, authenticated API access, role-based authorization, private evidence objects, scoped access URLs; no client-side API secrets. |

| NFR-05 | Integrity: preserve original evidence, version corrections and rules, log actions; hashes detect byte changes, not real-world truth. |

| NFR-06 | Usability: mobile-first, readable checklist, text alternative for voice, simple multilingual instructions. |

| NFR-07 | Recoverability: resume persisted sessions after refresh; failed uploads retry without duplicate records. P1 offline queue. |

| NFR-08 | Maintainability: modular provider adapters, typed schemas, configuration-driven rules and automated regression tests. |

| NFR-09 | Cost: record model usage and cost per completed task; proposed development budget ₹0–5,000, subject to actual provider charges. |

### 6.1 Safety and failure policy

The system must distinguish confirmed, unconfirmed, missing, conflicting, invalid and escalated fields. It shall not fabricate evidence, infer measurements from inadequate images, execute instructions embedded in untrusted documents, or make professional decisions. Provider failures return a recoverable status. Dossiers may be review-ready with explicitly unresolved items, but must not falsely label incomplete tasks as complete.

### 7. Verification and acceptance

### 7.1 Acceptance test matrix

| Test / traceability | Pass condition |

| --- | --- |

| AT-01 / FR-01–02 | Load prescribed checklist; resume session with same progress. |

| AT-02 / FR-03–04 | Code-mixed or noisy speech yields correct fields or targeted clarification. |

| AT-03 / FR-05–06 | Blurred photo is flagged; readable image and PDF retain source locator. |

| AT-04 / FR-07–09 | Equivalent units match; comparable conflicts flagged; missing evidence visible. |

| AT-05 / FR-10–11 | Supplied calculation correct; correction triggers dependent revalidation. |

| AT-06 / FR-12 | Planner chooses highest-ranked permitted action; cannot skip mandatory prerequisites. |

| AT-07 / FR-13–15 | Dossier links facts to evidence, includes unresolved items and escalates safety request. |

| AT-08 / FR-16 | If implemented, offline capture synchronizes without data loss or duplicates. |

### 7.2 Evaluation plan

FieldBench-India (proposed): 100 consented Hindi-English/Odia-English audio samples, 60 images, 20 documents and 30 task scenarios using authorized or disclosed synthetic material. Separate development and unseen test scenarios. Compare manual checklist, prompt-only multimodal LLM and full system on identical tasks. Report field accuracy, evidence attribution, contradiction precision/recall/F1, missing evidence recall, task completion, worker actions/time, p95 latency, cost per task and safe escalation rate.

Initial targets: ≥95% field accuracy, ≥95% contradiction recall, ≥98% attribution accuracy and 100% mandatory missing-evidence detection and boundary adherence on the defined test set. These are targets, not results; publish failures and sample sizes.

### 7.3 EY judging weights [1, p. 4]

Outcome quality 25%; Indian speech 20%; reliability and safe failure 15%; technical execution 15%; evidence and evaluation 10%; latency and cost 10%; Billion Voices reality test 5%. Demonstrate at least two stress conditions, including one speech-related condition [1, p. 2].

### 8. Delivery, risks and references

### 8.1 Milestones

| Window | Deliverable |

| --- | --- |

| 15 Dec 2026–17 Jan 2027 | Market research, proposal, wireframes, simulated evidence-engine proof of concept. Register by 15 Jan. |

| 26 Jan–1 Feb 2027 | If shortlisted: task pack alignment, schema, backend, persistence. |

| 2–8 Feb | Speech, image and document extraction; provenance. |

| 9–15 Feb | Evidence graph, rules, conflict handling and adaptive planner. |

| 16–22 Feb | Integrated worker and reviewer UI, report and stress tests. |

| 23–28 Feb | Benchmarking, security checks, deployment and submission. |

| 1–15 Mar | If finalist: demo rehearsal and finale presentation. |

### 8.2 Risks and mitigations

| Risk | Mitigation |

| --- | --- |

| Task pack differs from simulation | Keep schema and rules configurable; revalidate scope immediately. |

| Speech or OCR fails in field conditions | Benchmark providers; use targeted confirmation and recapture. |

| Incorrect confidence or planner ranking | Use measured quality signals, bounded heuristic and baseline evaluation. |

| API quota, latency or network failure | Track usage, retry safely, cache permitted results; optional offline capture. |

| Scope and schedule pressure | Prioritize P0; defer live camera and full offline inference. |

### 8.3 Source and open decisions

[1] EY Techathon 7.0, Problem Statement 2: Challenge II – AI for every worker, supplied four-page case study, pp. 1–4. Competition dates are from the participant-provided listing. Architecture, product name, test targets and budget are team proposals. Open decisions: official task, approved evidence and rules, provider selection after benchmarking, team size and deployment budget. Market research and novelty validation remain to be completed for Round 1.
