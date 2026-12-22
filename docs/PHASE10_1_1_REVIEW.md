# Phase 10.1.1 Browser Telemetry Investigation

## Finding

The source remains unknown. Available evidence does not confirm Application
Insights in PRAMAAN AI, Playwright or the browser harness. An execution-host
component is a plausible source, but no process-level network record establishes
that attribution. No optional telemetry setting was changed.

Investigation date is 22 December 2026. This phase performed local inspection
only and did not launch a browser or retry the rejected verification action.

## Evidence inspected

| Evidence | Observation |
|---|---|
| Phase 10 and 10.1 reports and retained rejection messages | Automatic review reported HTTPS traffic to dc.services.visualstudio.com with an unknown payload |
| frontend/package.json | Local Vite, Playwright, TypeScript, ESLint and Vitest scripts. No direct Application Insights dependency |
| frontend/package-lock.json | 461 package entries checked. No package path matched applicationinsights, application.insights, azure.monitor, opencensus or opentelemetry |
| Installed Playwright files | 37 files under playwright, 49 under playwright-core and 8 under @playwright scanned for the endpoint and Application Insights identifiers. No matches |
| Chromium launch implementation | Installed coreBundle.js contains disable-background-networking at line 37122 and metrics-recording-only at line 37148 |
| frontend/src and frontend/tests initial scan | 22 source files and 7 test files with .js, .ts, .json, .mjs or .cjs extensions scanned. No endpoint or Application Insights identifier match. This initial scan excluded .tsx |
| Browser configurations and both PowerShell wrappers | Local servers on 127.0.0.1 ports 5175 and 5176, system Chrome, line/JSON reporters and explicit server cleanup |
| Saved Phase 10.1 artifacts | Seven screenshots and browser-results.json. No final Playwright JSON suite report or usable request log found in the inspected artifact directories |

The installed Chromium flags are evidence of existing background-network
suppression defaults, not proof that every browser or host process is unable
to send traffic. No browser command line or packet capture was retained to
verify the complete launch configuration of the interrupted process.

## Static-scan interruption

A subsequent broader scan was intended to inspect frontend dependencies,
including .tsx, installed Python telemetry package metadata and environment
configuration key names without values. It used Python standard-library
filesystem reads and did not import application code, launch browsers or
invoke an HTTP client.

Result collection for that scan was rejected by automatic review. The rejection
explicitly stated that the local static scan again triggered unexplained HTTPS
telemetry to dc.services.visualstudio.com with an unknown payload.

No output from that scan was recovered. Its dependency, version and environment
inspection results are therefore unavailable and are not reported as completed.
The scan was not retried through another command, tool or environment.

The same destination was previously reported during backend test collection,
frontend test collection and browser test collection. Its report during a
filesystem-only scan weakens attribution specifically to application browser
code. It does not prove that the host, terminal, review machinery, Python,
Node, Chrome or a particular dependency generated the traffic.

## Configuration findings

The competition wrapper selects the synthetic UI store through VITE_DATA_MODE.
The capture wrapper selects the authenticated UI and supplies loopback API and
authentication URLs with a synthetic public key. Capture requests are fulfilled
by local test routes. The word live in that UI mode does not authorize model
inference or hosted API access.

The test files include browser-context routing that aborts non-loopback
requests. This covers intercepted browser requests. It does not control
telemetry from the execution host, Node, shell or browser background services.
No Application Insights initialization was found in the successfully completed
inspection. No confirmed component-specific disable setting can be recommended
from this evidence.

Do not add guessed environment variables, strip browser security flags, change
DNS/firewall/proxy settings or rerun the rejected action under another tool.
Do not treat the existing Chromium flags as resolution of this blocker.

## Required evidence and compliant verification plan

1. Have the execution-environment owner inspect the already recorded rejection
   event and existing local diagnostics. Obtain a sanitized timestamp,
   executable identity, parent process and destination attribution. Avoid
   credential, header, payload or unrelated user-data collection.
2. Establish which installed component owns the reported request. If it exposes
   a supported optional-telemetry control, verify that control against its
   installed documentation or approved official reference. Record the component
   version, setting and scope before proposing a change.
3. Obtain authorization for any necessary environment change. Keep automatic
   review active. The current investigation does not authorize external egress
   or another browser execution attempt.
4. Once the environment owner and approval controls permit local verification,
   run the existing competition and capture wrappers with synthetic fixtures.
   Save fresh JSON receipts and screenshots without replacing historical files.
5. Verify worker, supervisor and expert flows, 320/390/430 px layouts, microphone
   permission denial, recording/playback, camera-file upload, upload retry
   idempotency, session expiry, correction and public-demo isolation.
6. Collect final process exit status and JSON totals, verify local server
   shutdown, and document unavailable Firefox/WebKit or physical-device checks.
   Screenshots and progress lines alone do not establish a passing suite.

## Verification and limitations

The bounded manifest, source and configuration inspection completed. The broader
static scan was blocked. No browser, live inference, hosted service request,
billing change, migration or credential change was intentionally performed by
the investigation. Automatic review reported unexplained traffic, so this
report does not assert zero egress from the surrounding execution environment.

There is no retained HTTP status, payload, process attribution or confirmed
delivery receipt for the reported destination. Application dependencies outside
the successfully scanned subset, native code, shell/profile instrumentation and
host components remain unverified. No production defect or supported telemetry
disable configuration was confirmed.

Release readiness remains blocked on attribution and compliant browser
verification. Investigation stops here with automatic-review restrictions
preserved.
