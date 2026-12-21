# Responsive specifications

## Explicit targets

The Foundations export prints these targets. They are manually transcribed,
with no Figma variable IDs or Auto Layout inspector data available.

| View | Target |
| --- | --- |
| Mobile | 390 × 844, 16 px margins, 4 columns, 12 px gutters |
| Width studies | 360 and 430 px guided task |
| Tablet | 768 px, collapsible navigation, 16–24 px content padding |
| Desktop | 1440 × 960, 232 px navigation, 12 columns, 24 px gutters |

Spacing scale is 4, 8, 12, 16, 24 and 32 px. Radii are 8 and 10 px.
Targets are at least 44 px. Focus uses a 2 px blue outline with offset.
Status uses text and color. WCAG 2.2 AA is a target requiring verification.

## Layout behavior

Worker screens stack content and actions vertically. Keep the action area
reachable with scrolling, safe insets and the software keyboard. Desktop
operations use a left navigation rail, top bar and content area. The tablet
review study stacks source and observation panels and shows a navigation menu.
The exact breakpoint ranges, rail collapse behavior, component padding and
line heights are not specified in the exports. Confirm them during visual QA.

Verify 200% text resizing, keyboard focus and order, screen reader labels,
contrast, Hindi and Odia shaping, long translated labels and narrow tables.
The accessibility study is illustrative and does not establish conformance.

## Phase 9.4.1 verification targets

Check 320, 360, 375, 390, 393, 412, 430, 480, 640, 768, 1024,
1280, 1440 and 1920 CSS px. Use 640 × 360 and 1024 × 768 landscape
studies as well. Management navigation collapses below 1024 px; worker actions
stack below 768 px. Let content scroll in short viewports. The page viewport
supports safe-area insets, including the bottom action bar.

Form controls use at least 16 px text. Action targets should be at least
44 × 44 CSS px. Keep long text and filenames readable and maintain visible focus.
See the [test matrix](RESPONSIVE_TEST_MATRIX.md) for measured coverage and
limitations.

## Missing studies

The supplied exports show mobile worker screens and desktop operations screens,
plus a tablet review example. Full desktop worker layouts, mobile supervisor
layouts, intermediate widths and long translated content are not specified.
The component sheet shows button hover, disabled and working examples. Full
keyboard focus, validation, menu open, modal focus and touch behavior require
interaction specifications or implementation testing. Preserve the visible
layout while resolving these gaps with the design owner.

## Phase 9.3 worker implementation

Worker content scrolls between the header and action area. Mobile actions stack and use safe-area padding. Wider screens retain a centered reading column pending a dedicated desktop worker design. Browser checks cover 360, 390, 430, 768 and 1440 px, including enlarged text and a Hindi/Odia note. Device and assistive-technology verification remains open.
