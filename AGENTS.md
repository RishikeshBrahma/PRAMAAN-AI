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

For manual design handoff use the local exports, token transcription,
[component mapping](docs/frontend/COMPONENT_MAPPING.md) and
[screen implementation plan](docs/frontend/IMPLEMENTATION_PLAN.md).
Treat printed specifications as explicit targets and estimated geometry as
unverified. Keep composite screenshots out of application backgrounds. Use
original approved assets when available and record their provenance.
