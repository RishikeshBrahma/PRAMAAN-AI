# Phase 9.2 — React frontend foundation

## Scope

The frontend now has a Vite and strict TypeScript application, centralized design tokens, reusable controls, responsive shells, a development showcase and mock sign-in and assigned-task screens. The API types are generated from the checked-in OpenAPI contract. No backend functionality, database schema or credentials were changed.

## Design decisions

The local Foundations export supplies the 16 semantic colors, typography sizes, spacing scale, radii and layout study targets. These values are transcribed in [DESIGN_TOKENS.json](frontend/DESIGN_TOKENS.json). Inter and the Noto Sans Devanagari and Oriya fallbacks are bundled locally.

Panel padding, border width, line heights, font weights and breakpoint ranges are implementation estimates. The 1024 px navigation breakpoint and 640 px worker content width are provisional. Worker desktop and operations mobile studies were not supplied. The original logo was unavailable, so a text wordmark with a Lucide check-square is used. The sign-in preview includes an explicit local-only notice. Full screenshots are never used as application assets.

The shared components use Radix primitives for dialogs, tabs and tooltips and native controls for inputs and selects. Supervisor and expert shells are available in the development showcase. Their business screens remain unimplemented.

## Integration boundaries

The generated contract types and typed JSON client are ready for later authorized integration. Public configuration is validated before bundling and only allowlisted values are exposed. The optional Supabase client is configured separately. The mock screens do not contact Supabase, FastAPI or AI providers. The demo session is in memory and the language preference is stored locally. Language selection does not yet translate the interface.

The client supports cancellation, a timeout, path parameter encoding, idempotency headers and sanitized errors. Multipart upload and live authentication wiring remain future work. The checked-in API contract has provisional nested schemas and the handoff identifies missing directory and submission lookup capabilities.

## Dependencies

The [manifest](../frontend/package.json) lists direct dependencies and [the lockfile](../frontend/package-lock.json) pins the complete resolved tree.

Runtime dependencies

- `@fontsource/inter` ^5.3.2
- `@fontsource/noto-sans-devanagari` ^5.3.2
- `@fontsource/noto-sans-oriya` ^5.3.1
- `@hookform/resolvers` ^5.9.2
- `@supabase/supabase-js` ^2.120.1
- `@tanstack/react-query` ^5.108.9
- `lucide-react` ^1.94.0
- `radix-ui` ^1.9.1
- `react` ^19.3.1
- `react-dom` ^19.3.1
- `react-hook-form` ^7.94.0
- `react-router-dom` ^7.18.8
- `zod` ^4.6.7

Development dependencies

- `@eslint/js` ^10.0.1
- `@playwright/test` ^1.66.1
- `@tailwindcss/vite` ^4.3.5
- `@testing-library/jest-dom` ^6.9.1
- `@testing-library/react` ^16.3.3
- `@testing-library/user-event` ^14.6.15
- `@types/node` ^24.19.5
- `@types/react` ^19.3.4
- `@types/react-dom` ^19.3.0
- `@vitejs/plugin-react` ^5.2.0
- `eslint` ^10.17.0
- `eslint-plugin-react-hooks` ^7.1.1
- `eslint-plugin-react-refresh` ^0.4.26
- `globals` ^17.15.0
- `jsdom` ^26.1.0
- `openapi-typescript` ^7.13.0
- `prettier` ^3.10.3
- `tailwindcss` ^4.3.5
- `typescript` ^5.9.3
- `typescript-eslint` ^8.76.0
- `vite` ^7.3.8
- `vitest` ^4.1.12

## Verification

The final local verification produced the following results.

| Check | Result |
| --- | --- |
| `npm ci` | Passed, with zero reported vulnerabilities |
| TypeScript and ESLint | Passed |
| Vitest | 12 passed |
| Vite production build | Passed |
| Playwright Chromium | 7 passed |
| OpenAPI type regeneration | Reproduced the checked-in file |
| Backend Pytest | 153 passed, 13 skipped |
| Streamlit unit tests | 13 passed |

Playwright checked the five requested widths for horizontal overflow, sign-in,
task filtering, keyboard focus, dialogs and navigation. A separate 200% root
text-size check covered the sign-in screen at 360 px. The screenshots were
reviewed against the local composite references. This was a visual review,
without a pixel-level comparison or a full accessibility audit.

Backend tests used mock authentication, memory persistence and disabled live
providers. PostgreSQL, hosted storage, local OCR and optional tracing checks
were skipped. The run reported one upstream LangChain deprecation warning.
The production build reported two upstream Zod annotation warnings and
completed successfully. Streamlit emitted its usual test-context warnings.

## Remaining risks

- Obtain original logo assets and Figma inspector properties for final visual signoff.
- Confirm desktop worker and mobile operations layouts with the design owner.
- Complete live authentication, role-aware navigation and real API integration in a separately authorized phase.
- Verify translated content, screen readers, 200% text resizing and device capture on real devices before accessibility signoff.
- Confirm backend gaps listed in [the screen mapping](frontend/SCREEN_API_MAPPING.md).

## Screenshots

[Browser captures](frontend/phase9_2_screenshots/) cover sign-in and tasks at 360, 390, 768, 1024 and 1440 px. These are local mock screens using synthetic data.
