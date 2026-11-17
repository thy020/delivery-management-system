# Frontend-to-Backend Integration Guide

**Project:** Your Order We Deliver – Delivery Management System (SWE30003)
**Scope:** `templates/base.html`, `templates/_macros.html`, the eight page templates, `static/style.css` and `static/fonts/` (design system v2)
**Status:** Customer creation/search, request intake/details/edit/cancel, quotation issue/revision and decisions, Delivery details and a read-only allocation handover are implemented in `app.py`. Login, role-based landing/navigation, ownership/assignment checks, assigned-delivery listing and owner reporting are also implemented. Remaining mutation contracts below are **PROPOSED**. See `README.md` for account setup and current access rules.

**Assignment 2 handover:** accepting the current open quotation creates an unallocated Delivery. Allocation subsequently assigns staff to that existing Delivery.

---

## 1. Principles

1. **Templates only present data.** Python owns business rules, state transitions, calculations, persistence and server-side validation. No template edits JSON storage or calculates anything.
2. **Every template renders without context.** With no variables passed, each page shows empty states and dashes (—) instead of failing. Backend work can therefore proceed one page at a time.
3. **Permission flags come from Python.** Action buttons (edit, cancel, quote, accept/reject, allocate, deactivate, pickup, payment, complete) appear only when the backend sets the matching `can_*` flag. The template never works out whether an action is allowed.
4. **Post/Redirect/Get.** Each POST handler should validate, call the relevant coordinator, `flash()` a message and then `redirect()` to the GET page. When validation fails, re-render the same template with `form` (submitted values) and `errors` (messages) and return HTTP 400.
5. **Native HTML validation only helps the user.** Python must repeat every check.

## 2. Assumptions and open questions

The original frontend was designed against placeholders before the Assignment 1/2
documents were available. The following table records those original assumptions;
the implementation update above and the current domain enums take precedence.
Outstanding fulfilment, workforce and reporting contracts still need team agreement.

| # | Assumption | Where it is used | Confirm against |
|---|---|---|---|
| A1 | Request statuses: `submitted`, `quoted`, `accepted`, `rejected`, `allocated`, `picked_up`, `in_transit`, `delivered`, `cancelled` | Requests filter defaults, badges | `enums/delivery_request_status.py` |
| A2 | Quote statuses: `pending`, `accepted`, `rejected` | Quotations page | Quote class in A2 |
| A3 | Delivery statuses: `awaiting_pickup`, `picked_up`, `in_transit`, `delivered` | Fulfilment KPIs, badges | `enums/delivery_status.py` |
| A4 | Payment statuses: `pending`, `received` | Fulfilment | `enums/payment_status.py` |
| A5 | Payment methods: `cash`, `card` (EFTPOS). There is no online payment and card numbers are never entered | Fulfilment payment form | A1 payment requirements |
| A6 | Optional parcel weight and pickup time window (`time_window.py` exists) | Request form | `domain/parcel.py`, `data_holders/time_window.py` |
| A7 | Proof of delivery = delivered date/time + "received by" name + optional notes + confirmation tick | Fulfilment completion | `data_holders/proof_of_delivery.py` |
| A8 | Availability is recorded as dated periods (from/to) of type available or unavailable, with an optional reason | Staff page | `data_holders/availability_period.py` |
| A9 | Completion rate = completed ÷ total deliveries in the period × 100 | Statistics page explanation panel | `statistics_coordinator.py` |
| A10 | Routes for quotations and staff have no route file yet (`routes/` only has request, allocation, fulfilment and statistics) | Quotations, Staff | Team decision: new blueprint files or existing ones |

**Status values.** The `status_badge` macro accepts a display string (`"Picked up"`), a snake_case value (`"picked_up"`) or an Enum member (it uses `.value`, or the text after the last `.`). The CSS class is derived from the value, e.g. `badge--picked-up`. A status the CSS doesn't recognise still renders, in neutral grey. If the final enums use different names, add them to section 11 of `style.css`.

## 3. Shared contract (`base.html`)

| Item | Detail |
|---|---|
| Active navigation | Each page sets `{% set active_page = "<key>" %}`. Keys: `home`, `request_new`, `requests`, `quotes`, `allocation`, `fulfilment`, `staff`, `statistics`. |
| Navigation links | Defined once in `nav_items` at the top of `base.html` as proposed paths. Once Flask endpoints exist, swap each path for `url_for('<endpoint>')` in that one list. |
| `current_user` | Optional object or dict with `.name` and `.role`. If absent, the header shows "Not signed in". Comes from `access/user_account.py` and `access/access_control.py`. |
| Flash messages | `flash(message, category)`. Categories `success`, `error` (or `danger`), `warning` and `info` map to the matching alert style. Errors use `role="alert"`; the others use `role="status"`. |
| CSRF | `ui.csrf_field()` outputs `<input name="csrf_token">` **only if** a `csrf_token()` global is registered (for example, Flask-WTF `CSRFProtect`). Every POST form already calls it. |
| `sample_data` | Pass `True` only when rendering demonstration records. A "Sample data" notice then appears on the page. |
| Static files | `url_for('static', filename='style.css')` and `url_for('static', filename='fonts/InterVariable-latin.woff2')` (self-hosted Inter, preloaded). Flask's default `static` endpoint is the only `url_for` call in the templates. |
| Global search | The top bar has a search box on every page that sends `GET /requests?q=<text>`. This is the same `q` parameter the Requests page filter uses. |
| "New request" button | Shown in the top bar on every page except the New request page. Links to `GET /requests/new`. |
| Workflow stepper | `ui.workflow("request"/"quote"/"allocate"/"fulfil")` links to `/requests`, `/quotes`, `/allocation` and `/fulfilment`. It only shows where the page sits in the process and needs no data. |
| Confirmation steps | Cancel request, reject quotation and deactivate staff use `ui.confirm_action()`, a native `<details>` disclosure. The POST form only becomes visible after the user opens it, so no JavaScript is needed. Python must still re-check status. |
| Error summary | `ui.error_summary(errors)` renders a "There is a problem" box with `role="alert"`, `tabindex="-1"` and `autofocus`, so keyboard and screen reader users land on it after a failed POST. |
| Theme switch | Light / System / Dark links in the top bar go to the **proposed** `GET /theme?mode=<light|dark|system>&next=<current path>`. That route stores a `theme` cookie and redirects back. `base.html` reads `request.cookies["theme"]` and sets `<html data-theme="...">`. No cookie means `system`, which follows the operating system. See §15 for the route code. |
| Value formats | Supply dates and times as display strings (e.g. `"31 Oct 2026"`, `"2 Nov, 09:00"`). Supply money as a number (`float`/`Decimal`): `ui.aud()` formats it as `A$1,234.50`. Form date inputs need ISO values (`YYYY-MM-DD`, `YYYY-MM-DDTHH:MM`). |

### Form error contract (all forms)

```python
errors = {"customer_email": "Enter a valid email address.", "__all__": "Optional form-level message"}
form   = request.form.to_dict()          # re-populates inputs after a failed POST
return render_template("request_form.html", form=form, errors=errors), 400
```

Each field error is shown under its input. The input gets `aria-invalid="true"` and `aria-describedby`, and a summary at the top of the form links to each field.

## 4. Proposed route summary

| Page | Method | Proposed path | Template | Coordinator (from repo structure) |
|---|---|---|---|---|
| Dashboard | GET | `/` | `home.html` | several (read only) |
| New request | GET | `/requests/new` | `request_form.html` | — |
| | POST | `/requests` | redirect → `/requests` or re-render form | `customer_service_coordinator` |
| Requests | GET | `/requests?q=&status=&date_from=&date_to=&page=` | `requests.html` | `customer_service_coordinator` |
| | GET | `/requests/<id>` and `/requests/<id>/edit` | *(no template in scope; see §13)* | — |
| | POST | `/requests/<id>/cancel` | redirect → `/requests` | `customer_service_coordinator` |
| Quotations | GET | `/quotes?request_id=` | `quote.html` | `quotation_coordinator` |
| | POST | `/quotes` | redirect → `/quotes` | `quotation_coordinator` |
| | POST | `/quotes/<quote_id>/accept`, `/quotes/<quote_id>/reject` | redirect → `/quotes` | `quotation_coordinator` |
| Allocation | GET | `/allocation?request_id=` | `allocation.html` | `allocation_coordinator` |
| | POST | `/allocations` | redirect → `/allocation` | `allocation_coordinator` |
| Fulfilment | GET | `/fulfilment?delivery_id=` | `fulfilment.html` | `fulfilment_coordinator` |
| | POST | `/deliveries/<id>/pickup`, `/payment`, `/complete` | redirect → `/fulfilment?delivery_id=<id>` | `fulfilment_coordinator` |
| Staff | GET | `/staff?q=&status=&edit=` | `staff.html` | `workforce_coordinator` |
| | POST | `/staff`, `/staff/<id>`, `/staff/availability`, `/staff/<id>/deactivate` | redirect → `/staff` | `workforce_coordinator` |
| Theme (all pages) | GET | `/theme?mode=&next=` | sets `theme` cookie, redirect → `next` | — (presentation only) |
| Errors | — | 404 / 500 handlers | `error.html` | — |
| Statistics | GET | `/statistics?period=&reference_date=&staff_id=` | `statistics.html` | `statistics_coordinator` |

---

## 5. Page 1 – Dashboard (`home.html`)

**Route:** `GET /` (proposed). The page has no forms.

| Variable | Shape | Notes |
|---|---|---|
| `today_label` | display string, e.g. `"Saturday 31 October 2026"` | Optional. Shown above the page title. |
| `summary` | `{total_requests:int, pending_quotations:int, active_deliveries:int, completed_deliveries:int}` | Any missing key shows "—". |
| `pipeline` | list of `{key, label, count, href}` | Optional. `key` is one of `submitted`, `quoted`, `accepted`, `allocated`, `in-transit`, `delivered` and sets the stage colour. Without it, the six stages show "—". |
| `recent_requests` | list of `{id, customer_name, pickup_suburb, delivery_suburb, requested_date, status}` | Suggest the latest 5–10. |
| `awaiting_allocation` | list of `{id, customer_name, pickup_suburb, delivery_suburb, scheduled_pickup}` | Accepted, not yet allocated. |
| `in_progress` | list of `{id, customer_name, staff_name, status}` | Allocated, not yet delivered. |
| `completed` | list of `{id, customer_name, completed_at}` | Recently delivered. |

**Navigation:** New request → `/requests/new`; View → `/requests/<id>`; quick links to requests, quotations, allocation and statistics.

## 6. Page 2 – New delivery request (`request_form.html`)

**Routes:** `GET /requests/new` shows the form. `POST /requests` creates the request.
**Context:** `form`, `errors`, `today` (ISO date, sets the earliest selectable pickup date).

| Field `name` / `id` | Type | Required | Frontend constraint |
|---|---|---|---|
| `customer_name` | text | ✔ | 2–100 chars |
| `customer_phone` | tel | ✔ | `\+?[0-9 ]{8,20}` |
| `customer_email` | email | — | valid email, ≤254 |
| `pickup_street` | text | ✔ | ≤150 |
| `pickup_suburb` | text | ✔ | ≤60 |
| `pickup_state` | select | ✔ | VIC (default), NSW, QLD, SA, WA, TAS, ACT, NT |
| `pickup_postcode` | text | ✔ | 4 digits |
| `pickup_date` | date | ✔ | `min = today` if supplied |
| `pickup_time_from`, `pickup_time_to` | time | — | 15-min step |
| `recipient_name` | text | ✔ | 2–100 |
| `recipient_phone` | tel | ✔ | as phone above |
| `delivery_street`, `delivery_suburb`, `delivery_state`, `delivery_postcode` | as pickup | ✔ | as pickup |
| `parcel_description` | text | ✔ | 3–200 |
| `parcel_count` | number | ✔ | integer 1–50 (default 1) |
| `parcel_weight_kg` | number | — | 0.1–1000, step 0.1 |
| `special_instructions` | textarea | — | ≤500 |
| `csrf_token` | hidden | if enabled | — |

**Backend must:** check the Greater Melbourne service area (`domain/service_area.py`), confirm the time window is valid (from < to), create or match the `Customer`, create a `DeliveryRequest` with status *submitted*, then `flash("Delivery request REQ-… recorded.", "success")` and redirect to `/requests`. On failure, re-render with `form` and `errors` (HTTP 400).

## 7. Page 3 – Request management (`requests.html`)

**Route:** `GET /requests`. The filter form is `method="get"` with fields `q`, `status`, `date_from`, `date_to`. **Python performs all searching, filtering and pagination.**

| Variable | Shape |
|---|---|
| `summary` | `{total, awaiting_quote, awaiting_decision, accepted}` |
| `filters` | `{q, status, date_from, date_to}` (echo the query args) |
| `sort` | `{key, dir}`, where `key` is `id`, `customer`, `date` or `status` and `dir` is `asc` or `desc`. Optional. The column headers link to `?sort=<key>&dir=<asc|desc>` (keeping the current filters) and the active column gets `aria-sort`. **Python performs the sorting.** |
| `status_options` | list of `(value, label)`. Optional; defaults to assumption A1. |
| `requests` | list of `{id, customer_name, customer_phone?, pickup_suburb, delivery_suburb, requested_date, status, can_edit, can_quote, can_cancel}` |
| `pagination` | `{page, pages, total, prev_url, next_url}`. The footer only shows when `pages > 1`. |

**Actions:** View → `GET /requests/<id>`; Edit (`can_edit`) → `GET /requests/<id>/edit`; Quote (`can_quote`) → `GET /quotes?request_id=<id>`; Cancel (`can_cancel`) → confirmation step → `POST /requests/<id>/cancel`. The status chips above the table link to `GET /requests?status=<value>`. The backend must re-check status before cancelling and keep the record (status *cancelled*), not delete it.
**Empty states:** if no filters are applied it shows "No delivery requests recorded"; with filters it shows "No requests match your search" plus a Clear link.

## 8. Page 4 – Quotations (`quote.html`)

**Routes:** `GET /quotes?request_id=<id>`, `POST /quotes`, `POST /quotes/<quote_id>/accept`, `POST /quotes/<quote_id>/reject`.

| Variable | Shape |
|---|---|
| `summary` | `{total, pending, accepted, rejected}` |
| `awaiting_quote` | list of `{id, customer_name, pickup_suburb, delivery_suburb, requested_date, parcel_count, parcel_weight_kg?}` |
| `selected_request` | `{id, customer_name, customer_phone, pickup_address, delivery_address, pickup_date, pickup_window, parcel_description, parcel_count, parcel_weight_kg, special_instructions}` |
| `quotes` | list of `{id, request_id, customer_name, amount:number, estimated_pickup, estimated_delivery, status, can_record_decision}` |
| `form`, `errors` | as standard |

**Create-quote form fields:** `request_id` (select, required), `amount_aud` (number, required, min 0.01, step 0.01), `estimated_pickup` (datetime-local, required), `estimated_delivery` (datetime-local, required, must be after pickup; **checked in Python**), `quote_notes` (≤300, optional).
The form only appears when `awaiting_quote` is not empty. Pricing rules belong to `quotation_coordinator`. The amount entered is office staff input, and the template calculates nothing.
**Decision forms:** two buttons, shown only when `can_record_decision` is true. Python sets the quote and request statuses. An accepted quote makes the request available on the Allocation page.

## 9. Page 5 – Staff allocation (`allocation.html`)

**Routes:** `GET /allocation?request_id=<id>`, `POST /allocations`.

| Variable | Shape |
|---|---|
| `summary` | `{awaiting_allocation, allocated, available_staff}` |
| `accepted_requests` | list of `{id, customer_name, pickup_suburb, delivery_suburb, scheduled_pickup, allocation_status, can_allocate}` |
| `available_staff` | list of `{id, name, availability, period}` (`period` is a display string) |
| `eligible_staff` | list of `{id, name}`. Optional; the staff select uses this, falling back to `available_staff`. |
| `allocations` | list of `{id, request_id, staff_name, scheduled_pickup, allocated_at, status}` |
| `selected_request_id`, `form`, `errors` | — |

**Form fields:** `request_id` (select of requests with `can_allocate`), `staff_id` (select), `scheduled_pickup` (datetime-local), `allocation_notes` (≤300, optional).
**Backend must:** enforce eligibility (active, available for the period, no clash) inside `allocation_coordinator`, create an `Allocation` for the **existing Delivery created on quote acceptance**, then redirect. Allocation must not create a second Delivery. If allocation is refused, return `errors["staff_id"]` or a flash error. This action is not enabled by the current read-only handover.
**States:** the form is hidden with an explanation when nothing is waiting. A warning shows when requests are waiting but no staff are available.

## 10. Page 6 – Fulfilment (`fulfilment.html`)

**Routes:** `GET /fulfilment?delivery_id=<id>`, `POST /deliveries/<id>/pickup`, `POST /deliveries/<id>/payment`, `POST /deliveries/<id>/complete`.

| Variable | Shape |
|---|---|
| `summary` | `{awaiting_pickup, picked_up, in_transit, delivered}` |
| `deliveries` | list of `{id, request_id, customer_name, staff_name, pickup_suburb, delivery_suburb, status, payment_status}` |
| `selected_delivery` | `{id, request_id, customer_name, staff_name, pickup_address, delivery_address, recipient_name, recipient_phone, parcel_count, quoted_amount:number, status, payment_status, payment_reference, can_confirm_pickup, can_record_payment, can_complete, timeline:[{label, timestamp, state}]}` |
| `payment_methods` | list of `(value, label)`. Optional; defaults to assumption A5. |
| `form`, `errors` | Step-level errors use the keys `pickup`, `payment` and `complete`. |

| Form | Fields |
|---|---|
| Pickup | `picked_up_at` (datetime-local ✔), `parcels_collected` (number 1–50 ✔) |
| Payment | `payment_amount_aud` (number ≥0.01 ✔, pre-filled with the quoted amount), `payment_method` (select ✔), `payment_reference` (≤40) |
| Complete | `delivered_at` (datetime-local ✔), `received_by` (2–100 ✔), `delivery_notes` (≤300), `recipient_confirmed=yes` (checkbox ✔) |

`timeline[].state` must be `done`, `current` or `upcoming`, built from `domain/status_event.py`. Each step's form shows only when its `can_*` flag is true; otherwise an explanatory note appears. **The HTML never marks a step complete.** Python records the status event, the payment (`domain/payment.py`, with an audit entry via `payment_audit_entry.py`) and the proof of delivery, then redirects back to the same delivery.

## 11. Page 7 – Staff management (`staff.html`)

**Routes:** `GET /staff?q=&status=&edit=<id>`, `POST /staff`, `POST /staff/<id>`, `POST /staff/availability`, `POST /staff/<id>/deactivate`.

| Variable | Shape |
|---|---|
| `summary` | `{total, available, unavailable, active}` |
| `staff` | list of `{id, name, phone, email?, employment_status, availability, active_deliveries, can_edit, can_deactivate, deactivate_blocked_reason?}` |
| `editing_staff` | `{id, name, phone, email, start_date}`. When present, the add form becomes an edit form posting to `/staff/<id>`. |
| `staff_options` | list of `(id, label)` for the availability form. Optional; defaults to staff with `can_edit`. |
| `filters` | `{q, status}` |
| `form`, `errors` | When the availability form is submitted, it sends `availability_form=1`. Echo it back in `form` so the error summary appears on the correct form. |

| Form | Fields |
|---|---|
| Add / edit | `staff_name` ✔, `staff_phone` ✔, `staff_email`, `start_date` (date). `staff_id_display` is read-only and only for display: **ignore it on the server.** |
| Availability | `availability_staff_id` ✔, `availability_type` (`available`/`unavailable`) ✔, `period_start` ✔, `period_end` ✔ (after start, checked in Python), `availability_reason` (≤120) |
| Deactivate | POST only; the button shows when `can_deactivate` is true |

**Business rules (Python):** deactivation sets the employment status. It must **not delete** the staff record or historical deliveries, and must be refused while the staff member has active assignments. Provide `deactivate_blocked_reason` to explain why the button is missing.

## 12. Page 8 – Statistics (`statistics.html`)

**Route:** `GET /statistics?period=<day|week|month|year|ytd>&reference_date=YYYY-MM-DD&staff_id=<id>`.

| Variable | Shape |
|---|---|
| `filters` | `{period, reference_date, staff_id}` |
| `staff_options` | list of `(id, name)` |
| `period_label` | e.g. `"October 2026"` |
| `stats` | `{total, completed, in_progress, completion_rate:number 0–100}` |
| `status_breakdown` | list of `{label, count, percent:number 0–100}` |
| `per_staff` | list of `{staff_id, name, assigned, completed, in_progress, completion_rate:number}` |
| `generated_at` | display string |

The progress bars are native `<progress>` elements using the supplied percentages, so no chart library is used. If `stats` is absent, every KPI shows "—" with a note. The template never estimates figures. The wording in the "How these figures are produced" panel should be updated if `statistics_coordinator` uses different definitions (assumption A9).

## 13. Not in scope / follow-up for the backend team

* **Request detail and edit pages** (`/requests/<id>`, `/requests/<id>/edit`) are linked but have no template in the agreed eight-page scope. Options: (a) add `request_detail.html` extending `base.html`, or (b) reuse `request_form.html` in edit mode by passing `form` and changing the action. This needs a team decision.
* **Sign-in and roles:** Implemented through `access/`, `routes/auth_routes.py` and app-level route checks. The backend supplies `current_user`, the selected role and action flags. Customer records are filtered by `customer_id`; delivery access is filtered by the active staff assignment. Roles are loaded from saved accounts, not accepted from login input.
* **Native date pickers** follow the browser's locale. They show `dd/mm/yyyy` on an Australian-locale browser but `mm/dd/yyyy` in a US-locale browser. Submitted values are always ISO.
* **Confirmation steps** for cancel, reject and deactivate are now built from `<details>`. The POST can still be repeated (for example by resubmitting), so Python must keep these actions safe to repeat and re-check status.

## 14. Illustrative route sketch (not committed, for discussion only)

```python
# routes/request_routes.py — ILLUSTRATIVE ONLY, not added to the repository
@bp.get("/requests/new")
def new_request():
    return render_template("request_form.html", today=date.today().isoformat())

@bp.post("/requests")
def create_request():
    result = customer_service_coordinator.submit_request(request.form)   # returns ValidationResult
    if not result.is_valid:
        return render_template("request_form.html", form=request.form, errors=result.errors,
                               today=date.today().isoformat()), 400
    flash(f"Delivery request {result.request_id} recorded.", "success")
    return redirect("/requests")
```

## 15. Theme switch route (needed for the Light / Dark button)

The theme switch works without JavaScript. Add this small route to the real Flask app, for example in `app.py` or a shared routes module. The same code is already in `tools/preview_frontend.py`.

```python
from flask import redirect, request

@app.route("/theme")
def set_theme():
    mode = request.args.get("mode", "system")
    if mode not in ("light", "dark", "system"):
        mode = "system"
    target = request.args.get("next", "/")
    if not target.startswith("/") or target.startswith("//"):
        target = "/"                      # local paths only: prevents open redirects
    response = redirect(target)
    response.set_cookie("theme", mode, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return response
```

Without this route, clicking the buttons returns a 404. Dark mode still works automatically through the operating-system setting.

## 16. Error pages (404 / 500)

`templates/error.html` extends `base.html` and shows a styled error page. Register it in the real app:

```python
from flask import render_template

@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, title="Page not found",
                           message="The page you asked for does not exist or has moved."), 404

@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", code=500, title="Something went wrong",
                           message="The system could not complete the request. Please try again."), 500
```

Expected context: `code` (int), `title` and `message` (strings). All three are optional and have sensible defaults.

## 17. Cross-field checks the backend must do

HTML cannot compare two fields without JavaScript, so these checks are server-side only. Return them through `errors`:

| Form | Check | Suggested error key |
|---|---|---|
| New request | `pickup_time_to` is after `pickup_time_from` (when both are given) | `pickup_time_to` |
| Quotation | `estimated_delivery` is after `estimated_pickup` | `estimated_delivery` |
| Availability | `period_end` is after `period_start` | `period_end` |
| Requests filter | `date_to` is on or after `date_from` | flash a warning |

