# Frontend performance baseline

## Build comparison

The original Phase 9.4 frontend was built before changes and rebuilt from the
original Git revision in a temporary directory for lab comparison. All sizes
below are bytes. Gzip uses Node's default gzip settings, matching the local
preview's encoded JavaScript in the browser measurements.

| Measure | Phase 9.4 | Phase 9.4.1 | Change |
| --- | ---: | ---: | ---: |
| Initial JS, minified | 599,485 | 286,039 | −52.3% |
| Initial JS, gzip | 185,163 | 91,693 | −50.5% |
| All JS, minified | 599,485 | 609,148 | +1.6% |
| All JS, separately gzipped | 185,163 | 197,279 | +6.5% |
| CSS, minified | 34,026 | 35,318 | +3.8% |
| CSS, gzip | 7,423 | 7,690 | +3.6% |

The landing route requests one JavaScript chunk. Role modules, form validation,
mock state schemas, public demo, report previews and graph rendering load when
needed. The original single chunk exceeded Vite's 500 kB warning threshold.
The final build has no chunk-size warning and keeps the default threshold.
Route splitting adds some total compressed bytes and requests for navigation.
The initial JS is below the 200 kB gzip target.

## Final JavaScript chunks

Names identify the generated chunks. Hashes change on rebuild. Sizes are bytes.

| Chunk | Minified | Gzip |
| --- | ---: | ---: |
| index | 286,039 | 91,693 |
| schemas | 90,858 | 25,894 |
| feedback | 53,293 | 17,913 |
| Providers | 43,872 | 13,384 |
| SignIn | 42,214 | 15,376 |
| TaskList | 19,472 | 7,208 |
| WorkerJourney | 19,285 | 6,130 |
| Expert | 11,817 | 3,952 |
| RoleSwitcher | 8,369 | 3,120 |
| Supervisor | 6,841 | 2,261 |
| ManagementWorkspace | 6,763 | 2,042 |
| Administrator | 5,930 | 1,993 |
| WorkerComponents | 3,305 | 1,272 |
| ManagementComponents | 3,004 | 1,275 |
| WorkerReview | 2,288 | 1,132 |
| WorkspaceRoutes | 2,179 | 936 |
| PublicRoutes | 1,855 | 864 |
| Layouts | 1,375 | 558 |
| EvidenceGraph | 389 | 276 |

## Inspection

React, the router and landing icons remain in the entry. Zod and form helpers
load with sign-in or mock workspace state. Query and shared controls load with
workspace routes. The graph is a small text representation and is deferred until
opened. The public demo imports its task list with the public route to avoid a
second sequential import. Role access checks run before loading role modules.

The dependency tree shows a single deduplicated React and Zod version. The
Supabase client is not imported by the preview routes. Radix and React are
shared by interactive views. No large raster assets are bundled into the
frontend. Selected evidence previews use local object URLs, asynchronous image
decoding and URL revocation. Self-hosted font subsets are selected by the
browser. No background polling was added.

The mock store notifies its subscribers on changes and the shared provider can
rerender the current workspace. This remains a potential cost with large task
sets. Query caching uses the existing 30-second stale time.

## Lab procedure

From `frontend`, run `npm run build` and `node qa/performance.mjs`.
The script starts Vite preview on localhost and uses Chromium with a fresh
390 × 844 context for each of three runs per profile. The slow profile uses
150 ms latency, 200 Kibit/s download, 100 Kibit/s upload and 4× CPU slowdown.
External requests are blocked. The preview supplies compressed assets.
The baseline was rebuilt from the previous Git revision with the same script.

Raw runs are in [baseline](PERFORMANCE_LAB_BASELINE.json) and
[optimized](PERFORMANCE_LAB_OPTIMIZED.json). LCP and CLS come from browser
performance observers. Menu event durations are observed Event Timing samples
with a 16 ms threshold and are not field INP. Demo navigation measures the
click-to-heading DOM update. Network emulation and preview timings are lab
results, not physical-device or real-user measurements.

Three-run medians from the final build and the reconstructed baseline are below.
Times are milliseconds.

| Profile and measure | Baseline | Optimized |
| --- | ---: | ---: |
| Local load | 47 | 40 |
| Local LCP | 108 | 104 |
| Local CLS | 0.00003 | 0.00003 |
| Local menu event duration | 16 | 16 |
| Local demo click to heading | 22 | 53 |
| Slow mobile load | 8,065 | 4,393 |
| Slow mobile LCP | 8,332 | 4,660 |
| Slow mobile CLS | 0 | 0 |
| Slow mobile menu event duration | 40 | 40 |
| Slow mobile demo click to heading | 81 | 4,854 |

The slow profile improves cold LCP by approximately 44%. The first demo
navigation is slower because its workspace code now arrives on demand. On a
200 Kibit/s connection this measured about 4.9 seconds. Subsequent navigation
can reuse loaded modules. The local landing sample transferred 73,372 bytes of
fonts and 7,990 bytes of CSS in the optimized build. Slow-profile font transfers
had not completed at the sampling point.

## Phase 9.5 live integration

The synthetic live production build transferred 91,903 gzip bytes of initial JavaScript. Three local Chromium landing-page runs had median load 34.9 ms and LCP 88 ms. Under 4× CPU throttling and 150 ms latency / 200 Kbit/s download, median load was 4,393 ms and LCP 4,664 ms. These lab results exclude hosted API latency and physical-device measurements. See the [Phase 9.5 review](../PHASE9_5_REVIEW.md).
