# Phase 9.4.1 review

## Scope

Hardened the mock React frontend for narrow screens and reduced initial
JavaScript. Backend code, database schemas, API contracts and safety defaults
remain unchanged. No live services were enabled.

## Changes

- Deferred sign-in, public demo, workspace routes and each management role.
  Role checks precede role module loading. Dossier and graph views load on demand.
- Kept the public demo isolated from the signed-in mock store. The demo task list
  loads alongside its route to avoid a second sequential import.
- Added accessible loading and failed-view recovery states. Reloading after a
  failed view can discard unsaved preview changes.
- Improved wrapping, form font sizing, action targets, safe-area padding and
  short-viewport scrolling. Added viewport-fit support and larger breadcrumb targets.
- Kept local image previews asynchronous and released object URLs as before.

## Verification

TypeScript, ESLint, production build and all 28 Vitest tests passed. The
existing 38 Chromium interaction tests passed. Production Playwright coverage
and responsive results are recorded in the
[matrix](frontend/RESPONSIVE_TEST_MATRIX.md). Representative 390 and 1440 px
screenshots are in [the screenshot folder](frontend/phase9_4_1_screenshots/).

The full production run passed 54 checks across Chromium, Firefox and WebKit.
After the unknown-route correction, 21 targeted production checks passed on the
final build, including the 390 and 1440 px layouts.

The entry JavaScript decreased from 185,163 to 91,693 gzip bytes, a 50.5%
reduction. The complete set of separately compressed chunks increased to
197,279 bytes. See the [build comparison and lab method](frontend/PERFORMANCE_BASELINE.md)
for chunk sizes, tradeoffs and raw measurements.

In the throttled lab, median landing LCP improved from 8,332 ms to 4,660 ms.
The first demo navigation increased from 81 ms to 4,854 ms while its deferred
code loaded. The full breakdown includes local measurements and limitations.

## Limitations

Chromium native 200% site zoom passed on the main workspaces. Firefox and
WebKit native zoom remain unverified. Browser emulation covers layout and
interactions on this host. Physical smartphones, screen readers, software
keyboards and native safe areas still need device testing. Automated dimension checks cannot
establish complete accessibility conformance or detect every visual overlap.
The mock role guards are presentation controls and do not provide backend
authorization. Mock state remains local to the browser.
