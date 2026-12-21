# Mobile-first frontend policy

Start with the 320 px layout and progressively enhance it. Keep essential actions
and content available at every width. Use shared tokens, fluid widths, wrapping
and responsive grids. Collapse management navigation below 1024 px and retain a
keyboard-accessible dialog. Stack dense tables into labeled rows on small screens.

Use at least 44 × 44 CSS px for action targets and 16 px for form controls. Keep
focus visible, label controls and status in text, and allow long identifiers,
filenames and Hindi/Odia text to wrap. Respect reduced motion, safe-area insets
and scrolling in short viewports. Avoid global overflow hiding.

Keep role workspaces, public demo, dossier previews and graph views deferred
where useful. Check production output and cold navigation after changes. Keep
mock access controls distinct from server authorization. Verify changes with
the production Playwright matrix and existing interaction tests.

Browser emulation supplements device and assistive-technology testing. Record
unverified device behavior and design assumptions in the phase review.
