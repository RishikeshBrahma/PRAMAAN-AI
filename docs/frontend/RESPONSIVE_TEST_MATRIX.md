# Responsive production test matrix

The production Playwright configuration runs the built application on
localhost in Chromium, Firefox and WebKit. Each width exercises the landing,
sign-in, public demo, task list and details, guided task, checklist, conflict,
audio/image/document capture, confirmation, dossier, source, feedback,
supervisor orders and forms, expert dossiers and history, and administrator
views. Tests inspect page and workspace overflow, input font sizes and
interactive target dimensions. Navigation dialogs are opened and dismissed
with Escape below 1024 px. The suite also checks deferred loading, role denial,
localized input and recovery after a failed chunk load.

| CSS widths | Chromium | Firefox | WebKit |
| --- | --- | --- | --- |
| 320, 360, 375 | Pass | Pass | Pass |
| 390, 393, 412, 430 | Pass | Pass | Pass |
| 480, 640, 768 | Pass | Pass | Pass |
| 1024, 1280, 1440, 1920 | Pass | Pass | Pass |
| 640 × 360 and 1024 × 768 landscape | Pass | Pass | Pass |
| Enlarged root text and reduced motion | Pass | Pass | Pass |

The text enlargement check uses a 200% root font size. A separate
`node qa/zoom.mjs` test uses Chromium's native 200% site zoom and checks the
landing, login, demo, worker and three management workspaces. The
[zoom results](CHROMIUM_ZOOM_RESULTS.json) record the viewport change and
overflow checks. Firefox and WebKit native zoom remain unverified.
The localized input check uses synthetic Hindi and Odia text. Native screen readers,
physical touch, device safe areas and software keyboards still require device
testing. Automated target checks exclude hidden native
checkboxes, whose associated labels provide the larger interaction area.

Run from `frontend` with
`npx playwright test -c playwright.production.config.ts` after building.
Install the supported Playwright browsers locally if absent. Set
`CAPTURE_RESPONSIVE=1` to refresh the Chromium screenshots at 390 and 1440 px.
The saved images are synthetic local previews.
