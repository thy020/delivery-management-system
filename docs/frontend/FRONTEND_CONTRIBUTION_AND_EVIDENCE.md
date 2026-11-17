# Frontend Contribution Summary and Evidence Plan

> Check this summary before you submit it. Change any wording that does not match how you did the work, and add your unit's required declaration about generative-AI use (see the last section).

## 1. Individual frontend contribution (factual)

**Role:** sole frontend developer for all eight pages. The Python backend is to be built by teammates.

### Files delivered

| File | Status | What it contains |
|---|---|---|
| `templates/base.html` | Rewritten | HTML5 layout (`lang="en-AU"`), skip link, grouped sidebar navigation (full sidebar, icon rail or tile grid by screen size), top bar with breadcrumb, search box, "New request" button and user chip, sample-data notice, flash region, footer |
| `templates/_macros.html` | **New** | Shared macros: icon set, status badge, AUD formatter, KPI tile, initials avatar, route, workflow stepper, confirmation step, sortable header, empty state, form fields with label/help/error wiring, focusable error summary, CSRF field, Australian state list |
| `templates/home.html` | Rewritten | Dashboard: 4 KPI tiles, six-stage delivery pipeline, recent requests table, "Needs attention", "On the road" and "Recently delivered" panels, shortcuts |
| `templates/request_form.html` | Rewritten | New delivery request: four numbered section cards, native validation, error summary, sticky section index and "What happens next" panel |
| `templates/requests.html` | Rewritten | Request management: 4 KPIs, status chips, GET filter toolbar, sortable table (`aria-sort`), actions controlled by backend flags with a confirmation step for cancel, pagination, empty states |
| `templates/quote.html` | Rewritten | Quotations: 4 KPIs, requests awaiting a quotation, selected request details, quotation form, issued quotes with accept/reject |
| `templates/allocation.html` | Rewritten | Staff allocation: 3 KPIs, accepted requests, staff availability, allocation form, allocation records |
| `templates/fulfilment.html` | Rewritten | Fulfilment: 4 KPIs, assigned deliveries, delivery details, pickup, payment and completion forms, progress timeline |
| `templates/staff.html` | Rewritten | Staff management: 4 KPIs, searchable directory, add/edit form, availability form, deactivation control |
| `templates/statistics.html` | Rewritten | Statistics: period, date and staff selector; 4 KPIs; status breakdown using native `<progress>`; per-staff performance table |
| `static/style.css` | Rewritten | Design system v2: tokens for light and dark themes, components and responsive rules (about 1,500 lines, 18 commented sections) |
| `static/fonts/` | **New** | Self-hosted Inter variable font (latin subset, 48 KB) and its SIL Open Font Licence |
| `templates/error.html` | **New** | Styled 404 / 500 page using the shared layout |
| `static/favicon.svg` | **New** | Application icon |
| `tools/preview_frontend.py` | **New** (optional) | Preview-only Flask server for viewing the templates before the backend exists, including the `/theme` route and error pages |
| `docs/frontend/*.md` | **New** | Integration guide, design system, testing checklist, this summary |
| `docs/frontend/screenshots/` | **New** | 49 frontend-only screenshots (light, dark, desktop, tablet, mobile, validation, keyboard, error page) |

No Python, JSON data, enum, route, coordinator or repository file was changed.

### Design decisions

* **Design system v2 (see `DESIGN_SYSTEM.md`):** a Minimalism / Swiss style for a data-dense dashboard, chosen using ui-ux-pro-max design-system guidance; the brief's palette as tokens; self-hosted Inter; a dark theme with a Light / System / Dark switch in the top bar (a cookie and server route, no JavaScript). The secondary text colour was darkened from `#64748B` to `#5B6B82` to reach 4.5:1 contrast on the page background.
* **Layout:** CSS Grid for page structure and Flexbox for components. Breakpoints at 1199 px (icon rail), 768 px (4 × 2 navigation tiles, stacked layout) and 420 px (compact KPI tiles).
* **Usability without JavaScript:** a confirmation step for cancel, reject and deactivate using `<details>`; an error summary that takes focus with `autofocus`; sortable headers as GET links; segmented controls built from native radios; a workflow stepper on the process pages.
* **No JavaScript or frameworks:** every interaction uses links, GET filter forms or POST forms. Selecting a request or delivery uses a query string (`?request_id=`, `?delivery_id=`).
* **Business logic stays in the backend:** buttons appear only when the backend sets `can_*` flags. Totals, rates and statuses are displayed as supplied and never calculated in templates.
* **Safe with no data:** every page renders without context, showing empty states and "—" values. Sample records appear only when `sample_data=True` and are labelled as sample data.
* **Shared macros:** form fields, badges, KPI cards and empty states are defined once in `_macros.html`. This keeps labels, error messages and ARIA attributes consistent across the forms.
* **British English, AUD (`A$`) and Australian address fields** (suburb, state, 4-digit postcode).

### Validation and testing performed

These results come from the test runs recorded in `FRONTEND_TESTING_CHECKLIST.md`:

* 160 renders (8 pages × 5 widths × 2 data states × light and dark): no horizontal overflow, no duplicate IDs, one `<h1>` per page, every control labelled
* 38 scripted form, keyboard, interaction and theme-switch checks: all passed
* 11 preview-server checks (404 page, favicon, form redirects, pickup window, neutral messages): all passed
* axe-core audit of 98 renders (system light/dark, forced themes, error page): 0 violations
* html5lib parse of 17 renders: 0 errors
* Contrast ratios calculated for the main text and badge colour pairs in both themes

Defects found and fixed during testing:

1. Visually hidden table text widened the page on mobile.
2. Table regions duplicated landmark names.
3. The sticky header covered the focused field.
4. Date inputs were cramped in a side panel.
5. The staff search toolbar stacked on desktop.
6. The payment status badge was duplicated.
7. (v2) The dashboard's recent-requests table was too wide for its column, so the action column was replaced by linked request IDs.
8. (v2) Action buttons wrapped vertically in narrow action cells.
9. (v2) The mobile top bar wrapped onto three rows on long breadcrumbs, so the breadcrumb is hidden on phones, where the active navigation tile already shows the location.
10. (v2) Review of the preview server: unknown URLs returned 405, there was no favicon, every form redirected to the previous page, the pickup time window was not checked, and the message wording was misleading. All fixed (see checklist §3a).

**Not performed:** screen reader testing, cross-browser testing beyond Chromium, and any backend integration test.

## 2. Authoritative coding guidance followed

* WHATWG, *HTML Living Standard*: semantic elements, forms and constraint validation (`required`, `pattern`, `min`/`max`/`step`)
* W3C, *Web Content Accessibility Guidelines (WCAG) 2.2*: contrast (1.4.3), labels (3.3.2), error identification (3.3.1), focus visible (2.4.7), target size (2.5.8), bypass blocks (2.4.1)
* W3C WAI, *ARIA Authoring Practices* and the "No ARIA is better than bad ARIA" principle: native elements first; ARIA only for `aria-current`, `aria-invalid`, `aria-describedby` and labelled scroll regions
* MDN Web Docs: CSS Grid, Flexbox, custom properties, `:user-invalid`, `<progress>`
* Google HTML/CSS Style Guide: indentation, lowercase markup, meaningful class names
* Pallets, *Jinja2 Template Designer Documentation* and *Flask documentation*: template inheritance, macros, `url_for`, message flashing

## 3. Screenshot and evidence plan

Screenshots are in `docs/frontend/screenshots/`. **All current images are frontend-only evidence** produced with the preview harness. Images with sample data show the "Sample data" notice.

| Evidence required by A3 | Frontend-only (available now) | Backend-dependent (capture after integration) |
|---|---|---|
| Home screen | `p01_home_*` (desktop, tablet, mobile, empty state) | Dashboard with real KPIs |
| Each of the eight pages | `p01`–`p08`, five views each (desktop, empty, tablet, mobile, dark) | Same pages with persisted data |
| Initial input state | `p02_request_form_desktop_1440_empty_state.png` | — |
| Invalid input | `v01_…empty_submit…`, `v02_…invalid_values` | Server-side rejection, e.g. postcode outside Greater Melbourne |
| Error / feedback display | `v03_…error_summary_focused_and_flash` (simulated) | Real error returned by a coordinator |
| Valid input → processing → output | Valid native submission confirmed by test F12 | Request created → appears in list with status Submitted |
| Changes / editing | `v04_staff_edit_mode_sample.png` | Staff details saved; availability recorded |
| Deletion / cancellation (where permitted) | `v07_cancel_confirmation_step.png`; deactivate in `p07` | Request cancelled (record kept); deactivation refused while active |
| Completed scenario | Fulfilment timeline in `p06` (sample) | Full lifecycle: request → quote → accept → allocate → pickup → payment → delivered → statistics |
| Accessibility | `v05` skip link, `v06` focus ring | — |

**After the backend is ready:** run scenarios B1–B14 in the checklist, take a screenshot of each step at 1440 px (and 390 px for at least one scenario), and name the files `b01_…`, `b02_…` so they are kept separate from the frontend-only images.

## 4. Declaration (to complete)

* Generative-AI assistance: *[State whether and how AI tools were used, following the SWE30003 / Swinburne policy for this assessment.]*
* Hours spent: *[Enter your own recorded hours. Not estimated here.]*
