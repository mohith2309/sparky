# Sparky 4.0 implementation contract

Status: in development, not a release announcement. This file records the user's current request and live implementation evidence. It does not use stored memories.

## Product scope

- One beginner-friendly project across Design, Wire, Code, Test and Learn, on the native PyQt6 desktop app and a real web workspace.
- Editable CAD sketches and constraints; parametric solid operations, transforms, measurement, history and mesh export. Native engineering exchange export where the actual CAD kernel is available.
- Circuit connectivity and deterministic educational simulation: Uno, breadboard, LED/resistor, buttons, potentiometer, buzzer, servo, DC motor/driver and distance sensor. Model limitations must be visible.
- Robot assembly, joints, actuator mappings, scenarios and repeatable tests. First integrated acceptance project: a servo barrier controlled through a wired potentiometer. Follow with an obstacle-avoiding rover.
- Code and the simulated electronics/robot must interact. Existing drawing, games, music, Python, Arduino and offline lessons remain functional.
- Courses with useful instructions, starter projects, checks, hints and retained progress.
- Local autosave, recovery, undo/redo, import/export and version history; optional cloud storage with account ownership, conflict detection and recoverable copies.
- Account dashboard, private projects, account/data export and deletion, bounded uploads and quotas.
- Light/dark themes, custom colors, persistent settings and accessible contrast.
- Razorpay donations/payments using server-created orders, verified signatures, verified provider status and idempotency. No secrets in frontend/source/logs. No charge or new billing service is authorized by implementation alone.
- Editable Figma design artifacts; browser and native runtime checks; final full Codex Security audit with findings remediated and verified.

## Release-channel rule (user correction: 4.0 and every future version)

One consolidated “What's new” page per version, with complete feature documentation. A release/version dropdown exposes alpha to approved users. Unreleased feature text, assets, bundles, API data and downloads must be protected by server-side authentication and per-version authorization. CSS hiding, client flags, obscure URLs and robots.txt are not access control. Keep new alpha code out of public repositories and public Firebase hosting until a deliberate release. A generic public alpha/sign-in entry can exist without disclosing its contents. Existing 3.0 remains unchanged until a verified release supersedes it.

Authorized testers can see/download what they are granted, so the product cannot promise to prevent a tester copying material. Access revocation must block subsequent protected requests.

## Implementation ownership

| Area | Location | Owner |
| --- | --- | --- |
| Native maker/project schema | `sparky/sparky/maker`, native launcher | native_maker |
| Cloud/auth/billing/access backend | `mohith-sites/sparky-cloud` | cloud_backend |
| Web studio and release/docs UI | `mohith-sites/sparky-alpha` (outside public hosting root) | root |
| Figma design | `docs/4.0/FIGMA-DESIGN.md` and private Figma file | figma_design |
| Integration, release verification, security scan | cross-repository | root |

## Shared project format

`format: sparky-maker`, `schemaVersion: 1`, stable UUID IDs, millimetres for geometry, revision and ISO timestamps; sketches, solids, circuit components/wires, robot joints/scenarios/tests, Sparky code, course progress, appearance and extension data. Generated mesh caches are not the editable source. The native schema will be the canonical validation contract; both clients must round-trip the same fixture without data loss.

## Release gates

1. Native and web create/edit/save/reload/export the same real project; invalid/unbounded inputs fail safely.
2. Complete the servo barrier end to end: CAD arm, servo joint, valid wiring, code-controlled movement, repeatable angle/broken-wire tests, course check and cloud conflict recovery.
3. Accounts, ownership, token expiry/revocation, private alpha routing and traversal attempts verified against the real service boundary. Anonymous/non-approved users cannot fetch private bundles, source maps, docs, metadata or downloads.
4. Payment replay, wrong amount/currency/order, forged signature, duplicated webhook, failures and timeouts verified. No paid entitlement follows an unverified browser success callback.
5. Restore backups, test concurrent updates, rate/size limits, paginated listing, meaningful offline/loading/empty/error states and keyboard/mobile layouts.
6. Preserve and run relevant 3.0 regressions; show separate evidence for platforms/hardware not actually tested.
7. Complete Codex Security's canonical scan workflow and fix validated findings; recheck changed security paths. Do not describe any scan as exhaustive proof of zero bugs.
8. Deployment and real authorized smoke tests only after implementation gates. Public release claims match verified capabilities.

## Reference-image quality checklist

Images 1–5 ask for page titles/descriptions/canonicals, favicon/share cards, sitemap/robots, links/alt text/headings/breadcrumbs/404, no placeholders/default branding/console errors/public source maps, small bundles; secret scans, secure authentication, password rules, access checks, rate limiting, dependency review, input validation/XSS defenses, bounded CORS/security headers; quotas, payment idempotency, timeouts/retries, query indexes/pagination, file limits, operational logs, uptime visibility and backup/restore. Apply structured data only where accurate; do not invent a business address or acquire a domain.

Images 6–10 were inspected by the design worker: MFA/OTP, server-side administrative authorization, no session tokens in localStorage, uploaded-file type/size validation and non-executable storage, payment webhook signature verification.

## Additional user steering

- The current tour is buggy and the user feels lost: redesign navigation, provide a clear starting path, preserve user work during tours, prevent trapped/hidden callouts, allow stopping/replaying, and give Spark an understandable place in the interface.
- Include animation and modeling tools for engineering, software-building and DIY workflows. Begin with real mechanism keyframes and expandable guided tools; do not equate a limited preview with every engineering discipline.
- User permits optional donations or no payments and does not require subscriptions. Implementation choice: free core and free bounded cloud, optional donations, no subscription plans.
- User permits existing agents, but asks to preserve usage: reuse current CAD/circuit worker and bounded checks instead of duplicate parallel implementations.

## Evidence

Current verification checkpoints (2026-11-01; detailed commands in PROGRESS.md):

| Area | Observed evidence | Remaining boundary |
| --- | --- | --- |
| Web maker/account/theme/cloud | 28 unit tests, Vite build and complete Chromium walkthrough pass; actual WebGL, rover, course, theme, cloud conflict, MFA, deletion and stale-account dialogs exercised | Live production service and real payment provider unverified |
| Native cloud/account | 8 transport/Qt tests pass against disposable real HTTP backend | Production Firebase and platform-specific packaging unverified |
| Native maker | 79 checks exercised; 78 passed in initial suite and the cache-blocked rover Arduino compiler check passed separately | No physical hardware or Windows/Linux evidence |
| Existing features | 66 language, 33 v2, 54 v3, 35 Python translation, 40 Arduino and 4 tour checks pass | Broader existing IDE/release regressions still need final reconciliation |
| Security | Backend canonical scan completed; both findings patched and 31 tests pass. Web canonical static scan completed with no reportable findings. Native audit completed by hand by Claude, not the Codex tool: 4 findings (1 high, 1 medium, 2 low) fixed locally, with 33 regression checks (NATIVE-SECURITY-AUDIT.md) | Native fixes not yet shipped to released 3.0 builds; no canonical Codex native artifact; production operational validation remains |

These checkpoints do not establish release readiness. The complete objective, private deployment, design parity, broader engineering workflows and remaining release gates stay open.
