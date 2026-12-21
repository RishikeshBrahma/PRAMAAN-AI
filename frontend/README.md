# PRAMAAN AI frontend

Phase 9.2 provides a local React foundation and two mock reference screens. No backend, Supabase or AI requests are made by the screens.

## Start locally

Install Node.js 22.12 or newer and npm. From the repository root run

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Use a synthetic email and any password with at least eight characters. The values stay in the form and are not sent or saved. Reloading resets the demo session. The local language selection is a preference only, and translations are pending.

The development-only [component showcase](http://127.0.0.1:5173/showcase) includes supervisor and expert shell previews. Production builds do not expose these routes. The mock sign-in is a demonstration and does not authenticate a real user.

## Verify

```powershell
npm run typecheck
npm run lint
npm test
npm run build
npx playwright install chromium
npm run e2e
```

Playwright starts Vite locally and writes screenshots to [the review directory](../docs/frontend/phase9_2_screenshots/). To regenerate contract types after an authorized contract change run `npm run generate` and review the diff. The generated file is checked in.

## Configuration

No environment file is required for the mock screens. The optional `.env.example` lists public frontend configuration. Vite exposes only the explicitly allowed names after validation. The Supabase key must be a publishable key or an anonymous JWT. Never put service-role keys, database credentials or AI keys in the frontend.

The typed client and Supabase client configuration are prepared for later integration. The application does not call them in this phase. Configure and authorize live authentication and API wiring in a later phase. The backend must remain authoritative for roles and permissions.

## Structure

- `src/app` contains providers and routing.
- `src/config` validates the public configuration at build and runtime.
- `src/api` contains generated OpenAPI types and the bounded JSON client.
- `src/auth` contains the optional Supabase client configuration.
- `src/components` contains typed, accessible primitives and display components.
- `src/layouts` contains worker, operations and authentication shells.
- `src/features` contains the mock screens, fixtures and development showcase.
- `src/styles` contains the design tokens and responsive styles.
- `tests` contains browser checks. Unit tests sit next to their subjects.

The local components follow the shadcn/ui composition approach using Radix primitives for dialogs, tabs and tooltips. Native inputs and selects handle basic form controls. No shadcn CLI or runtime theme service is required.

See [the design handoff](../docs/frontend/FIGMA_LINKS.md) and [Phase 9.2 review](../docs/PHASE9_2_REVIEW.md) for design assumptions and verification.
