# Frontend Testing Checklist (design system v2)

**Scope:** `base.html`, `_macros.html`, the eight page templates, `static/style.css` and `static/fonts/`
**Result key:** **Pass**, **Fail**, or **Not Yet Testable** (depends on the Python backend, which does not exist yet)

## How the frontend was tested

The backend is not implemented, so the templates were rendered by a **separate preview harness**. This was a small Flask app outside the repository that registered the proposed paths and passed either no context (empty states) or clearly labelled sample data. The repository's Python files were not changed or used.

Tools: Chromium via Playwright (rendering, screenshots, native validation, keyboard, light and dark colour schemes); axe-core 4.x (WCAG 2.0/2.1/2.2 A and AA plus best-practice rules); html5lib (HTML parsing); and a WCAG relative-luminance script for contrast.

Automated checks do not replace screen reader testing, which has **not** been done (see section 6).

---

## 1. Layout consistency and navigation

| # | Check | Result | Evidence / notes |
|---|---|---|---|
| L1 | All eight pages extend `base.html` and use the same tokens and components | Pass | Screenshots `p01`–`p08` |
| L2 | Exactly one `<h1>` per page; headings in order | Pass | 160 renders; axe `heading-order` passes |
| L3 | Active navigation item marked with colour, weight, an indicator bar and `aria-current="page"` | Pass | Form test "aria-current=page" |
| L4 | Grouped sidebar navigation with a programmatic label for each group | Pass | `ul aria-labelledby` per group |
| L5 | Workflow stepper marks the current step with `aria-current="step"` on pages 2–6 | Pass | Screenshots `p02`–`p06` |
| L6 | Rendered HTML has no parse errors | Pass | html5lib: 0 errors over 17 renders |
| L7 | No duplicate `id` attributes | Pass | 0 over 160 renders |
| L8 | Self-hosted font loads from `static/fonts/` (no external request) | Pass | HTTP 200, 48 KB woff2 |
| L9 | Navigation reaches the real Flask endpoints | Not Yet Testable | Routes are proposed |

## 2. Responsiveness

Each page was checked at 1440, 1024, 768, 390 and 360 px, with sample data and with empty data, in both light and dark mode (160 renders).

| # | Check | Result | Evidence / notes |
|---|---|---|---|
| R1 | No horizontal page overflow at any tested width | Pass | `scrollWidth == clientWidth` on all 160 renders |
| R2 | ≥1200 px: 256 px grouped sidebar, top-bar search, four-column KPI grid | Pass | `p0x_*_desktop_1440_*` |
| R3 | 769–1199 px: 96 px icon rail with short labels, two-column KPIs, single-column side panels | Pass | `p0x_*_tablet_1024_sample` |
| R4 | ≤768 px: 4 × 2 navigation tiles show every destination and the active page; single-column forms | Pass | `p0x_*_mobile_390_sample` |
| R5 | Wide tables scroll inside labelled, focusable regions with edge shadows | Pass | axe `scrollable-region-focusable` passes |
| R6 | Targets at least 24 × 24 px (inputs 44 px, buttons 34–46 px, mobile nav tiles 56 px) | Pass | Automated target-size check |
| R7 | Focused fields are not hidden by the sticky top bar | Pass | `scroll-padding-top`; `v02` |

## 3. Forms and frontend (native) validation

| # | Test | Input | Expected | Result |
|---|---|---|---|---|
| F1 | Missing required fields | Submit empty request form | Submission blocked; 12 required fields invalid | Pass |
| F2 | Invalid email | `priya@` | `typeMismatch` | Pass |
| F3 | Parcel count 0 / −3 | | `rangeUnderflow` | Pass |
| F4 | Parcel count 1.5 | | `stepMismatch` | Pass |
| F5 | Parcel count 51 | | `rangeOverflow` | Pass |
| F6 | Postcode `31` | | `patternMismatch` | Pass |
| F7 | Phone `phone` | | `patternMismatch` | Pass |
| F8 | Pickup date before `today` | `2026-10-01` | `rangeUnderflow` | Pass |
| F9 | Weight 0 kg | | `rangeUnderflow` | Pass |
| F10 | Instructions length | | `maxlength=500` | Pass |
| F11 | Reset | Clear form | Values cleared; count back to 1, state back to VIC | Pass |
| F12 | Valid input | All required fields valid | Browser sends `POST /requests` with the documented field names | Pass |
| F13 | Error summary (simulated `errors`) | — | Gets focus on load; links to fields; `aria-invalid` and inline message on each field | Pass |
| F14 | Re-population after error | — | Previously entered values shown | Pass |
| F15 | Flash messages (simulated) | — | Success uses `role=status`; error uses `role=alert` | Pass |
| F16 | Quotation amount | `0`, `45.555` | `rangeUnderflow`, `stepMismatch` | Pass |
| F17 | Delivery completion | Confirmation not ticked | `valueMissing` | Pass |
| F18 | Staff email | `bad@` | `typeMismatch` | Pass |
| F19 | Staff edit mode | `editing_staff` supplied | Posts to `/staff/<id>`; ID read-only | Pass |
| F20 | Actions follow backend flags | Sample `can_*` flags | Only permitted actions render | Pass |
| F21 | Confirmation step for cancel | Closed disclosure | Confirming button hidden until the user opens it | Pass |
| F22 | Sortable headers | `sort={key: date, dir: desc}` | `aria-sort="descending"`; four sortable GET links that keep the filters | Pass |
| F23 | Period segmented control | Click "Week" | Native radio becomes checked | Pass |
| F24 | Allocation form with nothing waiting | No context | Form hidden; explanation shown | Pass |
| F25 | Theme switch: Dark | Click the moon | `data-theme="dark"`, dark colours, same page reloaded | Pass |
| F26 | Theme persists | Navigate to another page | Still dark; Dark option marked `aria-current` | Pass |
| F27 | Theme switch: Light / System | Click the sun, then the monitor with the OS emulated as dark | Light colours, then dark colours that follow the OS | Pass |
| F28 | Theme route safety | `next=https://evil.example` | Redirects to a local page only | Pass |
| F29 | Server-side validation and persistence | — | — | Not Yet Testable |

38 of 38 scripted checks pass (some rows above combine two checks).

### 3a. Preview server checks (`tools/preview_frontend.py`)

These items were raised in a review of the preview and then fixed. The preview server is a viewing tool, not the backend.

| # | Check | Result | Notes |
|---|---|---|---|
| P1 | Unknown URLs (`/nope`, `/requests/999`) return a styled 404 page instead of a bare 405 | Pass | `error.html`; Flask error handlers |
| P2 | `/favicon.ico` no longer errors; `static/favicon.svg` is linked from `base.html` | Pass | No failed requests or console errors on any page load |
| P3 | Each form returns to its own page (staff → `/staff`, quotes → `/quotes`, allocation → `/allocation`, delivery steps → `/fulfilment?delivery_id=…`, cancel → `/requests`) | Pass | 12 POST routes checked |
| P4 | Pickup window 09:00 → 08:00 rejected with a field error and the error summary | Pass | Shown by the preview's demonstration check. **The real check belongs in the backend** (integration guide §17) |
| P5 | An empty POST that skips browser validation gets HTTP 400 and the error summary, with no "passed validation" wording | Pass | Neutral wording: "the form was received, but nothing was saved" |
| P6 | Entered values are kept after submitting the New request form | Pass | The preview re-renders the form with the entered values |

## 4. Accessibility (practical WCAG 2.2 AA)

| # | Check | Result | Evidence / notes |
|---|---|---|---|
| A1 | axe-core audit: 8 pages × 2 data states, in system-light and system-dark at 1440 and 390 px, plus forced-dark on a light OS and forced-light on a dark OS; error page in light and dark | Pass | 0 violations over 98 audits |
| A2 | Skip link is the first Tab stop and moves to `<main>` | Pass | `v05` |
| A3 | Tab order follows the visual order through the grouped navigation | Pass | Form test |
| A4 | Visible focus (3 px outline or ring) in both themes | Pass | `v06` |
| A5 | Every control has a programmatic label (including the search boxes and segmented radios) | Pass | 0 unlabelled controls |
| A6 | Status shown in text as well as colour (badges, pipeline, timeline) | Pass | Code review and screenshots |
| A7 | Table headers use `scope`; sortable headers use `aria-sort` | Pass | Markup |
| A8 | Text contrast ≥ 4.5:1, **light** | Pass | Body 16.27:1; secondary 5.06:1 on page background; link and eyebrow 4.82:1; placeholder 4.76:1; badges 6.4–9.2:1 |
| A9 | Text contrast ≥ 4.5:1, **dark** | Pass | Body 14.68:1; secondary 8.21:1; link 8.33:1; placeholder 6.36:1; badges 8.5–10.5:1 |
| A10 | Respects reduced motion and forced colours | Pass (code review) | All animation and transitions removed under `prefers-reduced-motion`; not tested with an OS setting |
| A11 | Screen reader walkthrough (NVDA / VoiceOver) | Not Yet Testable | Not performed. Recommended before submission |

## 5. Backend-dependent scenarios (after integration)

All of these are **Not Yet Testable**:

| # | Scenario | Pages |
|---|---|---|
| B1 | Create a delivery request; it appears in the list as Submitted | 2, 3 |
| B2 | Search, filter by status chip, filter by date and sort the request list | 3 |
| B3 | Cancel through the confirmation step; the record is kept | 3 |
| B4 | Issue a quotation; record acceptance; the request moves to allocation | 4, 5 |
| B5 | Record a rejection through the confirmation step | 4 |
| B6 | Allocate available staff; ineligible staff are refused with an error | 5 |
| B7 | Confirm pickup; the timeline updates | 6 |
| B8 | Record payment; payment status updates | 6 |
| B9 | Complete a delivery with proof of delivery | 6 |
| B10 | Add and edit staff; record availability; the change appears in allocation | 7, 5 |
| B11 | Deactivation is blocked while a staff member has active deliveries; history is kept | 7 |
| B12 | Statistics for each period, overall and per staff, match the stored data | 8 |
| B13 | Dashboard KPIs and pipeline counts match the records | 1 |
| B14 | CSRF token present on every POST (if Flask-WTF is used) | all |

## 6. Known limitations

* Native date and time pickers follow the browser locale (the screenshots show `mm/dd/yyyy` because the test browser used a US locale).
* Features that need JavaScript are not included: loading state on submit, inline validation on blur, toast auto-dismiss.
* The `<details>` confirmation stops accidental single clicks but is not a modal; the backend must still re-check status.
* Request detail and edit pages are linked but outside the eight-page scope (integration guide, §13).
