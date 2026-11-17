"""
AI-gen
Capture execution-evidence screenshots for Assignment 3, section 8.

Runs the real application on a temporary copy of ``data/`` (your saved records are
never changed), drives it in a headless Chromium browser and saves numbered,
full-page screenshots plus ``captions.md`` describing each one.

One-time setup (inside the activated virtual environment)::

    python -m pip install playwright
    python -m playwright install chromium

Run from the project root::

    python tools/capture_evidence.py              # saves to evidence_screenshots/
    python tools/capture_evidence.py --show       # watch the browser while it runs
    python tools/capture_evidence.py --out shots  # choose another folder

Invalid-input steps switch off the browser's own pop-up checks for that form so
the server-side validation messages are visible in the screenshot.
"""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

import logging  # noqa: E402

from werkzeug.serving import make_server  # noqa: E402

from app import create_app  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - guidance for first-time users
    sys.exit("Playwright is not installed. Run:\n  python -m pip install playwright\n"
             "  python -m playwright install chromium")

PASSWORD = "DeliveryDemo123!"
ZONE = ZoneInfo("Australia/Melbourne")


class Evidence:
    """Browser helper that numbers screenshots and records their captions."""

    def __init__(self, page, base_url, out_dir, app):
        self.page, self.base, self.out, self.app = page, base_url, out_dir, app
        self.captions, self.scenario, self.step = [], "", 0

    @property
    def records(self):
        return self.app.extensions["workflow"]["store"].snapshot()

    def start(self, code, title):
        self.scenario, self.step = code, 0
        self.captions.append(f"\n## {code} — {title}\n")
        print(f"{code}: {title}")

    def shot(self, slug, caption):
        self.step += 1
        name = f"{self.scenario}_{self.step:02d}_{slug}.png"
        self.page.wait_for_load_state("networkidle")
        # Full-page captures must start at the top, or sticky headers repeat mid-page.
        self.page.evaluate("window.scrollTo(0, 0)")
        self.page.screenshot(path=str(self.out / name), full_page=True)
        self.captions.append(f"- **{name}** — {caption}")

    def go(self, path):
        self.page.goto(self.base + path)
        self.page.wait_for_load_state("networkidle")

    def fill(self, values):
        for field, value in values.items():
            locator = self.page.locator(f"#{field}")
            if locator.evaluate("e => e.tagName") == "SELECT":
                locator.select_option(value)
            else:
                locator.fill(value)

    def no_browser_checks(self):
        self.page.evaluate("document.querySelectorAll('form').forEach(f => f.noValidate = true)")

    def click(self, name):
        self.page.get_by_role("button", name=name, exact=False).first.click()
        self.page.wait_for_load_state("networkidle")

    def submit(self, form_selector):
        self.page.locator(f"{form_selector} button[type=submit]").last.click()
        self.page.wait_for_load_state("networkidle")

    def confirm(self, action):
        """Open a confirm-action panel, screenshot is taken by the caller, then confirm."""
        self.page.locator(f'details:has(form[action="{action}"]) summary').first.click()
        # Wide tables scroll sideways: show the opened panel, which sits in the last column.
        self.page.locator(f'form[action="{action}"]').first.evaluate(
            "f => { const w = f.closest('.table-wrap'); if (w) w.scrollLeft = w.scrollWidth; }")

    def do_confirm(self, action):
        self.page.locator(f'form[action="{action}"] button[type=submit]').first.click()
        self.page.wait_for_load_state("networkidle")

    def login(self, email):
        self.go("/login")
        self.fill({"email": email, "password": PASSWORD})
        self.click("Log in")

    def logout(self):
        self.page.locator('form[action="/logout"] button').first.click()
        self.page.wait_for_load_state("networkidle")


def local(moment):
    return moment.strftime("%Y-%m-%dT%H:%M")


def run(ev):
    today = datetime.now(ZONE)
    pickup_day = (today + timedelta(days=3)).date().isoformat()
    later_day = (today + timedelta(days=4)).date().isoformat()
    yesterday = (today - timedelta(days=1)).date().isoformat()
    est_pickup, est_delivery = f"{pickup_day}T15:00", f"{pickup_day}T17:30"

    # ------------------------------------------------------------------ S0
    ev.start("S0", "Start-up, login and home screen")
    ev.go("/login")
    ev.shot("login_empty", "Initial screen: the empty login form shown when the application starts.")
    ev.fill({"email": "office@example.test", "password": "wrong-password"})
    ev.click("Log in")
    ev.shot("login_invalid", "Invalid input: a wrong password is rejected and the user stays signed out.")
    ev.login("office@example.test")
    ev.shot("office_home", "Successful login as office staff; the home screen lists customer-service work.")

    # ------------------------------------------------------------------ S1
    ev.start("S1", "Register a customer and submit a delivery request (office staff)")
    ev.go("/customers")
    ev.shot("customers_empty", "Customers page before any input: search box and empty new-customer form.")
    ev.no_browser_checks()
    ev.fill({"customer_name": "M", "customer_phone": "12", "customer_email": "test@"})
    ev.submit('form[action="/customers"][method="post"]')
    ev.shot("customer_invalid", "Invalid input: short name, invalid phone and email are rejected; nothing is saved.")
    ev.go("/customers")
    ev.fill({"customer_name": "Mia Nguyen (Demo)", "customer_phone": "0412 555 019",
             "customer_email": "mia.nguyen@example.test"})
    ev.shot("customer_filled", "Correct input entered for a new customer.")
    ev.submit('form[action="/customers"][method="post"]')
    ev.shot("customer_saved", "Customer saved and given a unique customer ID.")

    ev.go("/requests/new")
    ev.shot("request_empty", "New delivery request form before any input.")
    ev.go("/requests/new?customer_q=Morgan")
    ev.shot("customer_search", "Searching for an existing customer by name.")
    ev.page.locator('a[href*="customer_id=CUS-DEMO-001"]').first.click()
    ev.page.wait_for_load_state("networkidle")
    ev.no_browser_checks()
    ev.click("Submit request")
    ev.shot("request_blank", "Invalid input: submitting with required fields blank lists every problem.")
    ev.no_browser_checks()
    ev.fill({"pickup_street": "12 Collins Street", "pickup_suburb": "Melbourne", "pickup_postcode": "3999",
             "pickup_date": yesterday, "pickup_time_from": "12:00", "pickup_time_to": "09:00",
             "recipient_name": "J", "recipient_phone": "123",
             "delivery_street": "45 Swan Street", "delivery_suburb": "Richmond", "delivery_postcode": "31",
             "parcel_description": "Documents", "parcel_count": "0", "parcel_weight_kg": "-2"})
    ev.click("Submit request")
    ev.shot("request_invalid", "Invalid input: postcode outside the service area, past date, latest time before "
            "earliest time, invalid phone, parcel count 0 and negative weight are all rejected.")
    ev.fill({"pickup_postcode": "3000", "pickup_date": pickup_day, "pickup_time_from": "09:00",
             "pickup_time_to": "12:00", "recipient_name": "Jordan Lee", "recipient_phone": "0498 765 432",
             "delivery_postcode": "3121", "parcel_count": "2", "parcel_weight_kg": "1.5",
             "parcel_description": "Signed contracts in two envelopes",
             "special_instructions": "Call recipient on arrival"})
    ev.shot("request_corrected", "Change of input: the user corrects the invalid values before submitting.")
    ev.click("Submit request")
    request_id = max((r for r in ev.records["delivery_requests"] if r["customer_id"] == "CUS-DEMO-001"),
                     key=lambda r: r["created_at"])["id"]
    ev.shot("request_submitted", f"Successful completion and output: request {request_id} saved with status "
            "'submitted', showing its stored details and status history.")

    # ------------------------------------------------------------------ S2
    ev.start("S2", "Prepare, issue and revise a quotation (office staff)")
    ev.go("/quotes")
    ev.shot("quotes_list", "Quotations page listing requests awaiting a quotation.")
    ev.go(f"/quotes?request_id={request_id}")
    ev.shot("quote_empty", f"Empty quotation form for request {request_id}.")
    ev.no_browser_checks()
    ev.fill({"amount_aud": "0", "estimated_pickup": est_delivery, "estimated_delivery": est_pickup})
    ev.click("Issue quotation")
    ev.shot("quote_invalid", "Invalid input: zero price and a delivery time before pickup are rejected.")
    ev.fill({"amount_aud": "55.00", "estimated_pickup": est_pickup, "estimated_delivery": est_delivery,
             "quote_notes": "Standard same-day metro delivery"})
    ev.shot("quote_filled", "Correct quotation details entered.")
    ev.click("Issue quotation")
    ev.shot("quote_issued", "Quotation issued; the request status changes to 'quoted'.")
    ev.go(f"/quotes?request_id={request_id}")
    ev.fill({"amount_aud": "49.50", "estimated_pickup": est_pickup, "estimated_delivery": est_delivery,
             "quote_notes": "Revised after customer call: discount applied"})
    ev.shot("quote_revise", "Change of mind: the office revises the price before the customer decides.")
    ev.click("Issue quotation")
    ev.go(f"/requests/{request_id}")
    ev.shot("quote_history", "Output: quotation history keeps the old offer as 'superseded'.")
    ev.logout()

    # ------------------------------------------------------------------ S3
    ev.start("S3", "Customer accepts a quotation; office records a rejection")
    ev.login("morgan.lee@example.test")
    ev.shot("customer_home", "Customer Morgan Lee signs in and sees only their own requests.")
    ev.go("/quotes")
    ev.shot("customer_quotes", "The customer's open quotation awaiting a decision.")
    quote_id = next(r for r in ev.records["delivery_requests"] if r["id"] == request_id)["current_quote_id"]
    ev.page.locator(f'form[action="/quotes/{quote_id}/accept"] button').first.click()
    ev.page.wait_for_load_state("networkidle")
    ev.shot("quote_accepted", "Successful completion: quotation accepted.")
    delivery = next(d for d in ev.records["deliveries"] if d["request_id"] == request_id)
    ev.go(f"/deliveries/{delivery['id']}")
    ev.shot("delivery_created", f"Output: Delivery {delivery['id']} created, status 'awaiting allocation'.")
    ev.logout()
    ev.login("office@example.test")
    ev.go("/quotes")
    reject = "/quotes/QUO-DEMO-001/reject"
    ev.confirm(reject)
    ev.shot("reject_confirm", "Office records a customer's rejection; a confirmation step prevents mistakes.")
    ev.do_confirm(reject)
    ev.shot("quote_rejected", "Rejection recorded; no Delivery is created for a rejected quotation.")

    # ------------------------------------------------------------------ S4
    ev.start("S4", "Edit and cancel delivery requests")
    ev.go("/requests")
    ev.shot("requests_list", "Delivery requests list with Edit and Cancel actions.")
    ev.go("/requests/REQ-DEMO-002/edit")
    ev.shot("edit_form", "Edit form opened with the saved values of REQ-DEMO-002.")
    ev.no_browser_checks()
    ev.fill({"delivery_postcode": "3999", "pickup_date": later_day})
    ev.click("Save changes")
    ev.shot("edit_invalid", "Invalid edit: a postcode outside the service area is rejected; the record is unchanged.")
    ev.fill({"delivery_postcode": "3121", "parcel_description": "Updated: framed artwork (fragile)",
             "special_instructions": "Fragile, keep upright"})
    ev.click("Save changes")
    ev.shot("edit_saved", "Change of input saved: new pickup date, description and instructions.")
    ev.go("/requests/REQ-DEMO-003")
    cancel = "/requests/REQ-DEMO-003/cancel"
    ev.confirm(cancel)
    ev.shot("cancel_confirm", "Deleting input: the user cancels REQ-DEMO-003 and must confirm first.")
    ev.do_confirm(cancel)
    ev.shot("cancelled", "Request cancelled: status 'cancelled', and the status history records it.")
    ev.go("/requests?status=cancelled")
    ev.shot("cancelled_list", "Output: cancelled requests are kept and can be filtered in the list.")

    # ------------------------------------------------------------------ S5
    ev.start("S5", "Staff management and availability (office staff)")
    ev.go("/staff")
    ev.shot("staff_page", "Staff management page: directory, add-staff form and availability.")
    ev.no_browser_checks()
    ev.fill({"staff_name": "", "staff_phone": "12", "staff_email": "bad"})
    ev.click("Add staff member")
    ev.shot("staff_invalid", "Invalid input: blank name, short phone and invalid email are rejected.")
    ev.fill({"staff_name": "Noah Kim (Demo)", "staff_phone": "0400 000 399",
             "staff_email": "noah.kim@example.test"})
    ev.click("Add staff member")
    ev.shot("staff_added", "New staff member registered with a unique staff ID.")
    staff_id = next(s for s in ev.records["staff"] if s["name"] == "Noah Kim (Demo)")["id"]
    ev.go(f"/staff?edit={staff_id}")
    ev.fill({"staff_phone": "0400 000 398"})
    ev.shot("staff_edit", "Change of input: editing the new staff member's phone number.")
    ev.click("Save changes")
    ev.shot("staff_updated", "Staff details updated.")
    start, end = today + timedelta(days=1), today + timedelta(days=8)
    ev.no_browser_checks()
    ev.fill({"availability_staff_id": staff_id, "period_start": local(end.replace(hour=8, minute=0)),
             "period_end": local(start.replace(hour=8, minute=0))})
    ev.click("Save availability")
    ev.shot("availability_invalid", "Invalid input: an availability period that ends before it starts.")
    ev.fill({"availability_staff_id": staff_id, "period_start": local(start.replace(hour=8, minute=0)),
             "period_end": local(end.replace(hour=18, minute=0)), "availability_reason": "Rostered shifts"})
    ev.click("Save availability")
    ev.shot("availability_saved", "Availability recorded and listed under 'Recorded availability'.")
    period = next(s for s in ev.records["staff"] if s["id"] == staff_id)["availability_periods"][0]["id"]
    remove = f"/staff/{staff_id}/availability/{period}/remove"
    ev.confirm(remove)
    ev.shot("availability_remove", "Deleting input: removing an availability period after confirmation.")
    ev.do_confirm(remove)
    ev.shot("availability_removed", "Availability period removed.")
    deactivate = f"/staff/{staff_id}/deactivate"
    ev.confirm(deactivate)
    ev.do_confirm(deactivate)
    ev.shot("staff_deactivated", "Staff member recorded as having left; history is kept and sign-in disabled.")

    # ------------------------------------------------------------------ S6
    ev.start("S6", "Allocate the accepted delivery to delivery staff (office staff)")
    accounts = {u.get("delivery_staff_id"): u for u in ev.records["users"] if u.get("active")}
    ev.go(f"/allocation?request_id={request_id}")
    options = [v for v in ev.page.locator("#staff_id option").evaluate_all("o => o.map(x => x.value)") if v]
    choices = [v for v in options if v in accounts]
    if not choices:
        # Every demo staff member is busy or unavailable: give one with no future periods a new roster.
        now_naive = datetime.now(ZONE).replace(tzinfo=None)
        free = next(s for s in ev.records["staff"] if s["id"] in accounts and s["employment_status"] == "active"
                    and all(datetime.fromisoformat(p["end"]).astimezone(ZONE).replace(tzinfo=None) < now_naive
                            for p in s["availability_periods"]))
        ev.go("/staff")
        ev.fill({"availability_staff_id": free["id"], "period_start": local(today + timedelta(minutes=5)),
                 "period_end": local(today + timedelta(days=10)), "availability_reason": "Rostered shifts"})
        ev.click("Save availability")
        choices = [free["id"]]
    chosen = next(s for s in ev.records["staff"] if s["id"] == choices[0])
    ev.go("/allocation")
    ev.shot("allocation_page", "Staff allocation page listing deliveries awaiting allocation.")
    ev.go(f"/allocation?request_id={request_id}")
    ev.shot("allocation_selected", f"Request {request_id} selected; staff availability is checked for its window.")
    ev.no_browser_checks()
    ev.fill({"staff_id": "", "scheduled_pickup": ""})
    ev.click("Assign staff")
    ev.shot("allocation_invalid", "Invalid input: no staff member or pickup time chosen.")
    ev.fill({"request_id": request_id, "staff_id": chosen["id"], "scheduled_pickup": est_pickup,
             "allocation_notes": "Contracts: hand to recipient only"})
    ev.shot("allocation_filled", "Correct allocation details entered.")
    ev.click("Assign staff")
    ev.shot("allocated", f"Successful completion: delivery allocated to {chosen['name']}.")
    ev.logout()

    # ------------------------------------------------------------------ S7
    ev.start("S7", "Pickup, payment and delivery completion (delivery staff)")
    ev.login(accounts[chosen["id"]]["email"])
    ev.shot("assigned", "Delivery staff member sees only their assigned deliveries.")
    ev.go(f"/fulfilment?request_id={request_id}")
    ev.shot("fulfilment_start", "Fulfilment page for the allocated delivery before any input.")
    now = datetime.now(ZONE)
    ev.fill({"parcels_collected": "3", "picked_up_at": local(now - timedelta(minutes=20))})
    ev.click("Confirm pickup")
    ev.shot("pickup_invalid", "Invalid input: the parcel count does not match the request (2 parcels).")
    ev.fill({"parcels_collected": "2", "picked_up_at": local(now - timedelta(minutes=20))})
    ev.click("Confirm pickup")
    ev.shot("pickup_done", "Pickup confirmed; payment can now be recorded.")
    ev.fill({"payment_amount_aud": "40.00", "payment_method": "cash"})
    ev.page.locator("#payment_confirmed").check()
    ev.click("Record payment")
    ev.shot("payment_invalid", "Invalid input: the amount differs from the accepted quotation ($49.50).")
    ev.fill({"payment_amount_aud": "49.50", "payment_method": "cash"})
    ev.page.locator("#payment_confirmed").check()
    ev.click("Record payment")
    ev.shot("payment_done", "Payment recorded (a confirmation message only; no real payment is processed).")
    ev.no_browser_checks()
    ev.fill({"delivered_at": local(now - timedelta(minutes=5)), "received_by": ""})
    ev.click("Mark as delivered")
    ev.shot("complete_invalid", "Invalid input: the recipient's name is missing.")
    ev.fill({"delivered_at": local(now - timedelta(minutes=5)), "received_by": "Jordan Lee",
             "delivery_notes": "Handed to recipient at reception"})
    ev.page.locator("#recipient_confirmed").check()
    ev.click("Mark as delivered")
    ev.shot("delivered", "Successful completion: delivery marked as delivered with proof of delivery.")
    ev.logout()

    # ------------------------------------------------------------------ S8
    ev.start("S8", "Business owner outputs")
    ev.login("owner@example.test")
    ev.shot("owner_overview", "Business owner's overview after signing in.")
    ev.go("/statistics")
    ev.shot("statistics", "Output: delivery statistics for the selected period, including today's delivery.")
    ev.go("/staff")
    ev.shot("owner_staff", "Owners can view the staff directory but not change it.")
    ev.logout()

    # ------------------------------------------------------------------ S9
    ev.start("S9", "Access control, error pages and exit")
    ev.login("morgan.lee@example.test")
    ev.go("/staff")
    ev.shot("forbidden", "A customer who opens a staff page is refused (403).")
    ev.go("/requests/REQ-DOES-NOT-EXIST")
    ev.shot("not_found", "An unknown record shows the styled 'not found' page (404).")
    ev.logout()
    ev.shot("logged_out", "Exit: after logging out the user is returned to the login screen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(PROJECT / "evidence_screenshots"), help="output folder")
    parser.add_argument("--show", action="store_true", help="show the browser window while capturing")
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(PROJECT / "data", Path(temp) / "data",
                        ignore=shutil.ignore_patterns(".store.lock", ".transaction.json", ".write-*"))
        app = create_app({"DATA_DIR": Path(temp) / "data", "SECRET_KEY": secrets.token_hex(16)})
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=not args.show)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                ev = Evidence(page, base, out, app)
                try:
                    run(ev)
                finally:
                    (out / "captions.md").write_text("# Execution evidence screenshots\n"
                                                     + "\n".join(ev.captions) + "\n", encoding="utf-8")
                    browser.close()
        finally:
            server.shutdown()
    print(f"\nSaved {len(list(out.glob('*.png')))} screenshots and captions.md to {out}")


if __name__ == "__main__":
    main()
