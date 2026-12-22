# PRAMAAN AI repository instructions

Follow the engineering instructions in
[PRAMAAN_Codex_Implementation_Pack/AGENTS.md](PRAMAAN_Codex_Implementation_Pack/AGENTS.md)
throughout this repository. The production frontend handoff rules there apply
to the root frontend directory as well. Consult
[the Figma handoff](docs/frontend/FIGMA_LINKS.md) before frontend work.

Figma is the visual source of truth and FastAPI/OpenAPI is the functional
source of truth. Use React and TypeScript for future production frontend work,
with mobile-first layouts, reusable components and centralized tokens. Compare
screens against approved Figma references. Preserve accessible interactions and
loading, empty, error, disabled and focus states. Use API data and keep business
logic in the backend. Avoid arbitrary redesigns, unnecessary gradients,
decorative cards and animations. Do not invent missing design specifications.

Follow the [mobile-first policy](docs/frontend/MOBILE_FIRST_POLICY.md). Verify
fluid layouts from 320 px upward, preserve keyboard and touch access, and test
production bundle loading before adding eager imports. Record measured
performance and browser limitations in the phase review.

For manual design handoff use the local exports, token transcription,
[component mapping](docs/frontend/COMPONENT_MAPPING.md) and
[screen implementation plan](docs/frontend/IMPLEMENTATION_PLAN.md).
Treat printed specifications as explicit targets and estimated geometry as
unverified. Keep composite screenshots out of application backgrounds. Use
original approved assets when available and record their provenance.

## Privacy and data minimization

Use the registered task data policy before collecting or processing evidence.
Bind evidence to the smallest relevant field set and preserve source references,
immutable revisions and authorized access. Keep personal information out of
logs and traces. Require explicit consent and policy-approved provider scopes
for external processing. Offer manual entry when processing is prohibited.
Treat redaction as incomplete and refer ambiguous cases for human review.
Do not delete evidence or change retention without authorized review. Use
synthetic fixtures and never enable live AI or hosted telemetry in tests.

## Live frontend integration

Use verified Supabase sessions and FastAPI profiles for authenticated
navigation. Keep mock role switching within explicit synthetic previews.
Never substitute mock data for failed authenticated requests. Clear
user-scoped caches on sign-out and account changes. Expose only allowlisted
public frontend configuration. Verify project identity and free allowance
before hosted checks, and keep private evidence behind authorized API routes.
Follow the Phase 9.5 checkpoint order and record unverified checks explicitly.
