# Your Order We Deliver

Flask implementation of the delivery management system for SWE30003 Assignment 3.

Implemented business areas:

1. **Delivery request** — customer creation/search, request entry, editing and cancellation.
2. **Quotation** — office-entered quotations, revisions and superseded history.
3. **Customer decision** — accept or reject the current quotation.
4. **Fulfilment creation** — acceptance creates exactly one Delivery awaiting allocation.

Supporting operations also implemented: login and roles, staff management and
availability, staff allocation, pickup, payment recording (no real payment
processing), delivery completion and owner statistics.

## Run the real application

Requires Python 3.11 or newer. From this project's root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000/login. On Windows, use `py` to create the environment
and `.venv\Scripts\activate` to activate it. If port 5000 is occupied, on macOS/Linux
run `PORT=5050 python app.py`; in PowerShell set `$env:PORT = "5050"` first.

The factory also supports `flask --app app run`. Stop the separate
`tools/preview_frontend.py` server before opening the real application's address.
The preview server deliberately does not save records.

## Try the workflow

1. Log in as office staff, then open **Customers**. Search by name, ID, phone or email. Select an existing
   customer with **Create request**, or save a new customer.
2. Complete **New delivery request**. For initial testing, use VIC postcodes
   `3000` (Melbourne) and `3121` (Richmond), and a future pickup date.
   The form also supports recording a new customer together with the request.
3. Submit. Open the request's details to inspect its stored addresses, recipient,
   individually identified parcels and status history.
4. Choose **Prepare quotation**, enter the agreed price and estimated pickup/
   delivery times, then **Issue quotation**. There is no automatic price calculation.
5. Record the customer's **Accept** or **Reject** decision on **Quotations**.
   Office staff can record a decision communicated to them. Customers can sign in
   to view and accept/reject only their own current open quotations.
6. Acceptance creates one Delivery with the accepted price/time terms and status
   `awaiting_allocation`. Follow **View Delivery** and **Allocate staff**.
   Rejection creates no Delivery.
7. On **Staff management**, add or edit delivery staff and record when they are
   available. Periods can be removed, and staff without unfinished deliveries can be
   deactivated.
8. On **Staff allocation**, select the request and an available staff member, then
   **Assign staff**. Choosing another staff member later reallocates the delivery.
9. Sign in as the assigned delivery staff member and use **Fulfilment** to confirm
   pickup, record payment (a confirmation message only) and complete the delivery.
   The owner can then see it on **Statistics**.

## Included fictional data

The `data/` directory includes 10 demo customers, 12 requests, 10 quotations,
4 deliveries, 4 staff, 8 user fixtures, 2 allocations and 4 payment records.
Names contain `(Demo)` and email addresses use the reserved `example.test` domain.
The records share IDs across files and include a superseded quotation, rejected
and cancelled requests, two deliveries awaiting allocation, one allocated delivery
and one historical completed delivery with a fictional cash receipt.

Requests awaiting action have pickup dates shortly after 3 November 2026; choose
new future dates when testing later. Staff, user, allocation and payment records
are example fixtures that the allocation, staff and fulfilment pages update. User
fixtures use the readable local-demo password `DeliveryDemo123!` in `users.json`.
Seven accounts are active; the inactive delivery-staff member remains disabled.

## Login and assigned roles

For the fictional local demo, sign in with `office@example.test` and password
`DeliveryDemo123!`. The other active demo accounts listed below use the same
password. The login page also displays an available demo account. Readable-password
support is limited to fixture IDs beginning `USR-DEMO-` with `example.test` emails.

To replace a demo password with a normally hashed password, or activate an existing
non-demo account, use a terminal in the project root with the virtual environment active:

```sh
flask --app app set-account-password --email office@example.test
```

Enter and confirm your own password at the hidden terminal prompts (10–128
characters). No password is supplied on the command line or saved as plaintext.
The command hashes it, activates that account and invalidates its old sessions.
It removes any readable demo password and does not change roles or profile associations.

Example accounts in `data/users.json`:

| Role | Example account | Landing page |
| --- | --- | --- |
| Office staff | `office@example.test` | Customers, requests and quotations |
| Business owner | `owner@example.test` | Business overview and statistics |
| Customer | `morgan.lee@example.test` | Their own requests and quotations |
| Delivery staff | `staff1@example.test` | Their assigned deliveries |

Use the chosen email with the demo password to test another role. Inactive
staff cannot sign in to delivery work. Accounts and roles are provisioned
by the office; the login form cannot create accounts or grant roles.

Normal accounts use Werkzeug password hashes. The fictional local fixtures also
support their explicitly readable demo password. Disabled accounts are
refused. Signed sessions expire after eight hours; refreshing preserves sign-in,
and logout clears the session. Disabling an account or changing its password
invalidates existing sessions. Failed sign-ins have a local per-IP rate limit.

Users with multiple assigned roles can switch between those roles after login.
Backend route and coordinator checks enforce permissions and record ownership;
navigation only displays the current role's pages. Owner access does not imply
office editing rights. Delivery-staff access follows current assignment and active
employment status. POST requests require a CSRF token; private pages use `no-store`.

## Persistence and workflow rules

- `data/customers.json`, `delivery_requests.json`, `quotes.json`, `deliveries.json`,
  `staff.json`, `allocations.json` and `users.json` contain the real saved records.
  Restarting Flask retains them. Payment details are stored on the Delivery record;
  `payments.json` holds historical demo fixtures only.
- Customer contact matches require explicit selection; creating a customer does
  not create a login account. Registering staff creates an inactive delivery-staff
  account that is activated with `set-account-password`.
- Failed validation writes nothing, including no partial customer registration.
- Requests have unique IDs, submission tokens and duplicate-content checks.
- Unquoted submitted requests can be edited. Submitted/quoted requests can be
  cancelled; cancellation retains history and closes the pending quotation.
- Quote revisions retain the old offer as `superseded`. Only the current pending
  quotation can receive a decision. Accepted/rejected requests are terminal for
  this workflow; reopening requires a separately agreed business rule.
- Replayed identical decisions are harmless. Stale or opposite decisions return
  HTTP 409. Accepting a quotation never creates another Delivery for the request.
- JSON writes use an OS file lock and recoverable transaction journal. Keep the
  complete data directory together; do not edit JSON files while the app is running.
  Malformed files fail visibly instead of being silently erased.
- A form CSRF token is checked for every POST. The local session key is persisted
  in ignored `instance/session.key`, or supplied using `DMS_SECRET_KEY`.

## Service area configuration

The specification identifies Greater Melbourne but does not supply an approved
postcode boundary. The initial allowlist in `domain/service_area.py` covers a
limited set of inner-Melbourne postcodes; it is **not complete metropolitan coverage**.
Both pickup and destination must be in VIC and have an allowed postcode.

Configure the business's approved list using either:

```sh
export DMS_SERVICE_POSTCODES="3000,3065,3121"
python app.py
```

or a non-empty `data/service_area.json`:

```json
{"state": "VIC", "postcodes": ["3000", "3065", "3121"]}
```

The environment setting takes precedence. The supplied service-area file contains
the initial allowlist; an empty file also falls back to that list. A malformed
non-empty configuration stops startup. The request form lists supported postcodes.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use temporary data directories. They cover the complete HTTP flow, validation,
customer selection, duplicate submissions, quote revisions, repeated/concurrent
acceptance, JSON restart/recovery, form protection, login and roles, statistics,
staff management, availability and allocation. They do not seed project data.

## Execution evidence screenshots

`tools/capture_evidence.py` runs the app on a temporary copy of `data/` (saved
records are not changed), works through nine scenarios in a headless browser and
saves numbered screenshots with `captions.md` to `evidence_screenshots/`:

```sh
python -m pip install playwright
python -m playwright install chromium
python tools/capture_evidence.py          # add --show to watch it run
```

## Coding standard

Python code follows [PEP 8](https://peps.python.org/pep-0008/) with a team line
length of 120 characters, and modules carry [PEP 257](https://peps.python.org/pep-0257/)
docstrings. Long statements are wrapped in [Black](https://black.readthedocs.io/) style.
The settings are in `setup.cfg`. To check:

```sh
python -m pip install pycodestyle
python -m pycodestyle .
```

No output means the code meets the standard.

## Scope and limitations

The app is intended for local assignment use and binds to `127.0.0.1`. Login,
role routing, customer ownership and delivery-assignment checks are implemented.
Public deployment would require a production server, HTTPS configuration and an
account-management/password-recovery workflow beyond the local provisioning command.

Payment is recorded as a confirmation only; no banking system is contacted, as
permitted by the assignment specification. Owners can view statistics for
deliveries created in a selected period, using Melbourne dates and current
delivery states. No runtime sample data is substituted for missing real records.
