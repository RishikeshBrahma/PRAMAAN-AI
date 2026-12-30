# PRAMAAN AI frontend

The default mock preview uses isolated browser fixtures. For a backend-connected synthetic walkthrough, follow the [Local workspace guide](../docs/LOCAL_WORKSPACE.md). It uses an in-memory API and mock adapters, not Supabase or live inference. Hosted mode remains an explicit separately configured path.

## Start locally

Install Node.js 22.12 or newer and npm. From the repository root run

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173) for the public landing page. Explore /demo without registration, or open /login for the existing sign-in preview. Use any valid synthetic email and a password of at least eight characters. Credentials are neither sent nor saved. Signed-in mock progress survives a reload in the same tab using session storage. Sign-out clears it. Use synthetic data only, since notes and filenames are stored locally. If storage is unavailable, progress remains in memory until reload.

The public demo uses separate in-memory state and predefined synthetic values and files. Reset demo restores its initial state without affecting signed-in mock work. Leaving or reloading the demo discards its progress.

Start with WO-1042 to resolve a synthetic width conflict, add a document, confirm the finding and submit a dossier. The Submitted tab includes WO-1044 with sample expert rework feedback. WO-1046 can be started from its task details. Expand Preview conditions on the task list to exercise loading, empty, denied, offline and stale-revision states.

In the browser-only mock preview, microphone and camera hardware, speech, extraction and upload are disconnected. The backend-connected local mode includes Phase 9.6 capture controls; see the local guide for synthetic-only instructions and limitations.

## Verify

```powershell
npm run typecheck
npm run lint
npm test
npm run build
npx playwright install chromium
npm run e2e
```

Playwright starts Vite locally. Worker screenshots are written to [the Phase 9.3 directory](../docs/frontend/phase9_3_screenshots/). Foundation test captures go to the local test-results directory. See the [Phase 9.3 review](../docs/PHASE9_3_REVIEW.md) for results and limitations.

## Structure

- `src/features/worker` contains typed synthetic fixtures, the offline adapter, shared workflow state and worker views.
- `src/features/tasks` contains the assignment list and existing fixture identities.
- `src/components`, `src/layouts` and `src/styles` provide shared controls, shells and design tokens.
- `src/api` contains generated OpenAPI types and the bounded client. Regenerate with `npm run generate` after an authorized contract change and review the diff.
- `src/config` and `src/auth` prepare public configuration and the optional Supabase client.
- `tests` contains browser scenarios. Unit tests sit beside their subjects.

The development-only showcase remains at [/showcase](http://127.0.0.1:5173/showcase). Supervisor and expert shell previews remain development-only.

## Configuration and security

No environment file is needed for the worker preview. The optional `.env.example` lists public frontend configuration. Vite exposes only explicitly allowed public names. Never place service-role keys, database credentials or AI keys in the frontend.

Authenticated requests never silently fall back to mock data. The local preview broker accepts synthetic role selection only in the loopback launcher. Production authorization, validation, evidence processing and recommendations remain server-owned. See [the design handoff](../docs/frontend/FIGMA_LINKS.md) and [screen mapping](../docs/frontend/SCREEN_API_MAPPING.md).
