# Reusable component mapping

Names below are proposed React component names, derived from the visible
component library and screen patterns. Figma component IDs and variant
properties remain unverified. No code is generated in this handoff.

| Component | Visible variants or usage | Interaction |
| --- | --- | --- |
| AppShell | Desktop sidebar and top bar, mobile header, tablet navigation | Role-aware navigation, account and language |
| ActionButton | Primary, secondary, hover, disabled, working | Native button, visible focus, prevent duplicate submission |
| StatusBadge | Confirmed, attention, invalid, processing, unconfirmed, escalated | Text plus semantic color |
| FieldInput | Email, password, site, note, corrected value, remarks | Label, validation and error association |
| LanguageSelect | English, Hindi, Odia | Change UI locale and speech language preference |
| TaskCard | Assigned or submitted task | Open or resume the selected order |
| ProgressIndicator | Confirmed count and required count | Accessible progress with visible count |
| NextActionPanel | Next required observation, guidance | Use backend next action |
| CaptureActions | Push to talk, typed note, photo, document | Device permission and explicit upload |
| SourcePanel | Audio timestamp, document page, image region | Open authorized original evidence |
| ObservationPanel | Candidate, confirmed and conflicting values | Explicit confirm or correction |
| Notice | Information, warning, error, success | Textual status and recovery action |
| DataTable | Orders, review queue, evidence history | Search, filter, row actions |
| ReviewForm | Reviewed, rework requested, escalated | Source-linked remarks and revision checks |
| WorkspaceHeader | Breadcrumb, role, task or report identity | Navigation and account menu |

Use centralized tokens from [DESIGN_TOKENS.json](DESIGN_TOKENS.json).
The component library shows button states, status labels, inputs, language,
task and progress panels, evidence sources and navigation. Exact dimensions,
weights, shadows and focus offset are not recoverable from the composite.
The visual estimates in the token file are provisional. Hierarchy uses a
breadcrumb or context label, page heading, supporting text, then the main
content and primary action. Worker actions sit in a bottom action area.
Operations place navigation in the rail and use tables or paired source panels.
Panels have restrained borders and rounded corners. Status notices use tinted
backgrounds with explicit text labels.
Use exported source assets when supplied. The asset directory has no actual
visual assets yet. Request original logo/icon exports before final visual signoff.

## Phase 9.4 implementation

- `ManagementLayout` provides the responsive rail, navigation dialog, breadcrumbs and preview role selector.
- `PagedTable`, `SearchFilters`, `TaskStatus`, `TaskProgress` and `TaskIssues` support order and review views.
- `DossierDetail` and `ReviewForm` present version-bound evidence, source links, historical comparisons and decisions.
- `TemplateDetail`, `RolesView`, `ProvidersView` and `AuditView` provide read-only administrative views.
- `RoleSwitcher` changes the synthetic identity within the shared signed-in store. Public demo state remains separate.

## Phase 9.5 live integration

`LiveAuthProvider` owns the verified session and backend profile. `LiveRoutes` mounts the live workspaces without a preview role switcher. `LiveTask` and `LiveManagement` reuse the shared presentation components and query the authorized API. Live task and review state is refreshed from the server after mutations. Mock workspaces remain available only in mock mode.
