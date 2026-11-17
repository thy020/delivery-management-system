"""
AI-gen
Frontend preview server for SWE30003 "Your Order We Deliver" (NOT the real backend).

This script is an isolated UI preview, independent of the real customer/request/
quotation backend in app.py. It only renders the Jinja2 templates with sample
records so the frontend can be viewed, tested and screenshot. For saved records,
run python app.py instead.

    python tools/preview_frontend.py      then open http://127.0.0.1:5000
    add ?sample=1 to any page URL to show labelled sample records

Form submissions are NOT saved: each form returns to its own page with a
"preview only" message. The New request form also demonstrates server-side
error display (missing fields, pickup time window).
Run from the project root:  python tools/preview_frontend.py
(or pass the project folder: python tools/preview_frontend.py --project path/to/project)
"""
import argparse
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request

parser = argparse.ArgumentParser(description="Preview the DMS frontend templates.")
parser.add_argument("--project", default=None, help="project folder containing templates/ and static/")
parser.add_argument("--port", type=int, default=5000)
args = parser.parse_args()

candidates = [Path(args.project)] if args.project else [Path.cwd(), Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent]
PROJECT = next((p for p in candidates if (p / "templates" / "base.html").exists()), None)
if PROJECT is None:
    raise SystemExit("Could not find templates/base.html. Run this from the project folder or use --project.")

app = Flask(__name__, template_folder=str(PROJECT / "templates"), static_folder=str(PROJECT / "static"))
app.secret_key = "preview-only-not-a-secret"

REQ = [
    dict(id="REQ-1031", customer_name="Priya Natarajan", customer_phone="0412 345 678", pickup_suburb="Richmond", delivery_suburb="Box Hill", requested_date="31 Oct 2026", status="Submitted", can_edit=True, can_quote=True, can_cancel=True, parcel_count=2, parcel_weight_kg=6.5),
    dict(id="REQ-1030", customer_name="Liam O'Connor", customer_phone="0398 765 432", pickup_suburb="Footscray", delivery_suburb="St Kilda", requested_date="30 Oct 2026", status="Quoted", can_cancel=True, parcel_count=1),
    dict(id="REQ-1029", customer_name="Mei Chen", pickup_suburb="Carlton", delivery_suburb="Dandenong", requested_date="30 Oct 2026", status="Accepted", parcel_count=3),
    dict(id="REQ-1028", customer_name="Ahmed Hassan", pickup_suburb="Brunswick", delivery_suburb="Geelong", requested_date="29 Oct 2026", status="In transit", parcel_count=1),
    dict(id="REQ-1027", customer_name="Sophie Williams", pickup_suburb="Hawthorn", delivery_suburb="Frankston", requested_date="28 Oct 2026", status="Delivered", parcel_count=4),
    dict(id="REQ-1026", customer_name="Daniel Nguyen", pickup_suburb="Werribee", delivery_suburb="Melbourne CBD", requested_date="27 Oct 2026", status="Rejected", parcel_count=1),
]
STAFF = [
    dict(id="ST-01", name="Jordan Lee", phone="0411 222 333", email="jordan.lee@example.com", employment_status="Active", availability="Available", active_deliveries=1, can_edit=True, can_deactivate=False, deactivate_blocked_reason="Has active deliveries", period="Sat 31 Oct, 08:00–16:00"),
    dict(id="ST-02", name="Aisha Rahman", phone="0422 555 666", email="aisha.r@example.com", employment_status="Active", availability="Available", active_deliveries=0, can_edit=True, can_deactivate=True, period="Sat 31 Oct, 10:00–18:00"),
    dict(id="ST-03", name="Tom Becker", phone="0433 777 888", employment_status="Active", availability="Unavailable", active_deliveries=0, can_edit=True, can_deactivate=True, period="Annual leave to 6 Nov"),
    dict(id="ST-04", name="Grace Kim", phone="0444 999 000", employment_status="Inactive", availability="Unavailable", active_deliveries=0),
]


def sample(name):
    if name == "home":
        return dict(today_label="Saturday 31 October 2026",
                    pipeline=[dict(key="submitted", label="Submitted", count=5, href="/requests?status=submitted"), dict(key="quoted", label="Quoted", count=3, href="/quotes"), dict(key="accepted", label="Accepted", count=2, href="/allocation"), dict(key="allocated", label="Allocated", count=3, href="/fulfilment"), dict(key="in-transit", label="In transit", count=4, href="/fulfilment"), dict(key="delivered", label="Delivered", count=28, href="/statistics")],
                    summary=dict(total_requests=42, pending_quotations=5, active_deliveries=7, completed_deliveries=28),
                    recent_requests=REQ[:5],
                    awaiting_allocation=[dict(id="REQ-1029", customer_name="Mei Chen", pickup_suburb="Carlton", delivery_suburb="Dandenong", scheduled_pickup="2 Nov, 09:00")],
                    in_progress=[dict(id="DEL-0208", customer_name="Ahmed Hassan", staff_name="Jordan Lee", status="In transit"), dict(id="DEL-0209", customer_name="Ravi Patel", staff_name="Aisha Rahman", status="Awaiting pickup")],
                    completed=[dict(id="DEL-0205", customer_name="Sophie Williams", completed_at="29 Oct, 14:20")])
    if name == "requests":
        return dict(summary=dict(total=42, awaiting_quote=5, awaiting_decision=3, accepted=4), requests=REQ, sort=dict(key="date", dir="desc"),
                    pagination=dict(page=1, pages=3, total=42, next_url="/requests?page=2"))
    if name == "quotes":
        return dict(summary=dict(total=18, pending=3, accepted=12, rejected=3),
                    awaiting_quote=[REQ[0], dict(id="REQ-1032", customer_name="Hannah Brown", pickup_suburb="Preston", delivery_suburb="Ringwood", requested_date="1 Nov 2026", parcel_count=1)],
                    selected_request=dict(id="REQ-1031", customer_name="Priya Natarajan", customer_phone="0412 345 678", pickup_address="12 Swan St, Richmond VIC 3121", delivery_address="5 Station St, Box Hill VIC 3128", pickup_date="2 Nov 2026", pickup_window="09:00–12:00", parcel_count=2, parcel_weight_kg=6.5, parcel_description="Two boxes of books"),
                    quotes=[dict(id="Q-0410", request_id="REQ-1030", customer_name="Liam O'Connor", amount=38.5, estimated_pickup="1 Nov, 10:00", estimated_delivery="1 Nov, 15:00", status="Pending", can_record_decision=True),
                            dict(id="Q-0409", request_id="REQ-1029", customer_name="Mei Chen", amount=64.0, estimated_pickup="2 Nov, 09:00", estimated_delivery="2 Nov, 13:00", status="Accepted"),
                            dict(id="Q-0408", request_id="REQ-1026", customer_name="Daniel Nguyen", amount=1120.0, estimated_pickup="28 Oct, 08:00", estimated_delivery="28 Oct, 12:00", status="Rejected")])
    if name == "allocation":
        return dict(summary=dict(awaiting_allocation=2, allocated=7, available_staff=2),
                    accepted_requests=[dict(id="REQ-1029", customer_name="Mei Chen", pickup_suburb="Carlton", delivery_suburb="Dandenong", scheduled_pickup="2 Nov, 09:00", allocation_status="Awaiting allocation", can_allocate=True),
                                       dict(id="REQ-1025", customer_name="Olivia Martin", pickup_suburb="Coburg", delivery_suburb="Doncaster", scheduled_pickup="2 Nov, 13:00", allocation_status="Awaiting allocation", can_allocate=True),
                                       dict(id="REQ-1028", customer_name="Ahmed Hassan", pickup_suburb="Brunswick", delivery_suburb="Geelong", scheduled_pickup="30 Oct, 10:00", allocation_status="Allocated")],
                    selected_request_id="REQ-1029",
                    available_staff=STAFF[:3], eligible_staff=STAFF[:2],
                    allocations=[dict(id="AL-0207", request_id="REQ-1028", staff_name="Jordan Lee", scheduled_pickup="30 Oct, 10:00", allocated_at="29 Oct 2026", status="Allocated")])
    if name == "fulfilment":
        return dict(summary=dict(awaiting_pickup=2, picked_up=1, in_transit=4, delivered=28),
                    deliveries=[dict(id="DEL-0209", request_id="REQ-1024", customer_name="Ravi Patel", staff_name="Aisha Rahman", pickup_suburb="Kew", delivery_suburb="Bentleigh", status="Awaiting pickup", payment_status="Pending"),
                                dict(id="DEL-0208", request_id="REQ-1028", customer_name="Ahmed Hassan", staff_name="Jordan Lee", pickup_suburb="Brunswick", delivery_suburb="Geelong", status="In transit", payment_status="Received"),
                                dict(id="DEL-0205", request_id="REQ-1027", customer_name="Sophie Williams", staff_name="Jordan Lee", pickup_suburb="Hawthorn", delivery_suburb="Frankston", status="Delivered", payment_status="Received")],
                    selected_delivery=dict(id="DEL-0208", request_id="REQ-1028", customer_name="Ahmed Hassan", staff_name="Jordan Lee", pickup_address="80 Sydney Rd, Brunswick VIC 3056", delivery_address="3 Moorabool St, Geelong VIC 3220", recipient_name="Sara Hassan", recipient_phone="0455 123 456", parcel_count=1, quoted_amount=72.0, status="In transit", payment_status="Received", payment_reference="RC-55821", can_complete=True,
                                           timeline=[dict(label="Allocated", timestamp="29 Oct 2026, 16:05", state="done"), dict(label="Picked up", timestamp="30 Oct 2026, 10:12", state="done"), dict(label="Payment received", timestamp="30 Oct 2026, 10:15", state="done"), dict(label="In transit", timestamp="30 Oct 2026, 10:20", state="current"), dict(label="Delivered", state="upcoming")]))
    if name == "staff":
        return dict(summary=dict(total=4, available=2, unavailable=2, active=3), staff=STAFF)
    if name == "statistics":
        return dict(filters=dict(period="month", reference_date="2026-10-31"), period_label="October 2026",
                    staff_options=[(s["id"], s["name"]) for s in STAFF],
                    stats=dict(total=40, completed=28, in_progress=7, completion_rate=70.0),
                    status_breakdown=[dict(label="Delivered", count=28, percent=70.0), dict(label="In transit", count=4, percent=10.0), dict(label="Awaiting pickup", count=3, percent=7.5), dict(label="Cancelled", count=5, percent=12.5)],
                    per_staff=[dict(staff_id="ST-01", name="Jordan Lee", assigned=18, completed=14, in_progress=3, completion_rate=77.8), dict(staff_id="ST-02", name="Aisha Rahman", assigned=15, completed=10, in_progress=4, completion_rate=66.7), dict(staff_id="ST-03", name="Tom Becker", assigned=7, completed=4, in_progress=0, completion_rate=57.1)],
                    generated_at="31 Oct 2026, 09:00")
    return {}


def page(template, key):
    ctx = {"today": "2026-10-31"}
    if request.args.get("sample"):
        ctx.update(sample(key))
        ctx["sample_data"] = True
        ctx["current_user"] = dict(name="Office staff (sample)", role="Office staff")
    if request.args.get("edit") and key == "staff":
        ctx["editing_staff"] = dict(id="ST-02", name="Aisha Rahman", phone="0422 555 666", email="aisha.r@example.com", start_date="2025-02-10")
    return render_template(template, **ctx)


PAGES = [
    ("/", "home", "home.html"),
    ("/requests/new", "request_new", "request_form.html"),
    ("/requests", "requests", "requests.html"),
    ("/quotes", "quotes", "quote.html"),
    ("/allocation", "allocation", "allocation.html"),
    ("/fulfilment", "fulfilment", "fulfilment.html"),
    ("/staff", "staff", "staff.html"),
    ("/statistics", "statistics", "statistics.html"),
]
for path, key, template in PAGES:
    app.add_url_rule(path, key, (lambda t=template, k=key: page(t, k)))


@app.route("/theme")
def set_theme():
    """Store the chosen colour theme in a cookie and return to the same page (no JavaScript)."""
    mode = request.args.get("mode", "system")
    if mode not in ("light", "dark", "system"):
        mode = "system"
    target = request.args.get("next", "/")
    if not target.startswith("/") or target.startswith("//"):
        target = "/"          # only allow local paths (prevents open redirects)
    response = redirect(target)
    response.set_cookie("theme", mode, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return response


# ---------------------------------------------------------------------------
# Form submissions (POST). Nothing is saved: the backend does not exist yet.
# Each form returns to its own page with a neutral "preview only" message.
# ---------------------------------------------------------------------------
PREVIEW_NOTE = ("Preview only: the form was received, but nothing was saved "
                "because the Python backend is not implemented yet.")

REQUIRED_REQUEST_FIELDS = {
    "customer_name": "Enter the customer's full name.",
    "customer_phone": "Enter the customer's phone number.",
    "pickup_street": "Enter the pickup street address.",
    "pickup_suburb": "Enter the pickup suburb.",
    "pickup_postcode": "Enter the pickup postcode.",
    "pickup_date": "Choose a pickup date.",
    "recipient_name": "Enter the recipient's name.",
    "recipient_phone": "Enter the recipient's phone number.",
    "delivery_street": "Enter the delivery street address.",
    "delivery_suburb": "Enter the delivery suburb.",
    "delivery_postcode": "Enter the delivery postcode.",
    "parcel_description": "Describe the parcel.",
    "parcel_count": "Enter the number of parcels.",
}


def preview_done(target):
    flash(PREVIEW_NOTE, "info")
    return redirect(target)


@app.post("/requests")
def post_new_request():
    """Demonstrates the server-side error contract (form + errors, HTTP 400).
    Real validation belongs in the backend (customer_service_coordinator)."""
    form = request.form.to_dict()
    errors = {k: msg for k, msg in REQUIRED_REQUEST_FIELDS.items() if not form.get(k, "").strip()}
    t_from, t_to = form.get("pickup_time_from"), form.get("pickup_time_to")
    if t_from and t_to and t_to <= t_from:
        errors["pickup_time_to"] = "The latest pickup time must be after the earliest time."
    if errors:
        return render_template("request_form.html", form=form, errors=errors, today="2026-10-31"), 400
    flash(PREVIEW_NOTE, "info")
    # Re-render with the entered values so test data is not lost (a real app would redirect).
    return render_template("request_form.html", form=form, today="2026-10-31")


@app.post("/requests/<request_id>/cancel")
def post_cancel_request(request_id):
    return preview_done("/requests")


@app.post("/quotes")
@app.post("/quotes/<quote_id>/accept")
@app.post("/quotes/<quote_id>/reject")
def post_quotes(quote_id=None):
    return preview_done("/quotes")


@app.post("/allocations")
def post_allocation():
    return preview_done("/allocation")


@app.post("/deliveries/<delivery_id>/<step>")
def post_delivery_step(delivery_id, step):
    return preview_done(f"/fulfilment?delivery_id={delivery_id}")


@app.post("/staff")
@app.post("/staff/availability")
@app.post("/staff/<staff_id>")
@app.post("/staff/<staff_id>/deactivate")
def post_staff(staff_id=None):
    return preview_done("/staff")


@app.route("/favicon.ico")
def favicon():
    return redirect("/static/favicon.svg")


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, title="Page not found",
                           message="The page you asked for does not exist in this preview. "
                                   "Request detail and edit pages are not part of the eight-page scope yet."), 404


@app.errorhandler(405)
def not_allowed(error):
    return render_template("error.html", code=405, title="Action not available",
                           message="This address only accepts form submissions."), 405


@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", code=500, title="Something went wrong",
                           message="The preview could not display this page."), 500


if __name__ == "__main__":
    print(f"Serving templates from {PROJECT}")
    print(f"Open http://127.0.0.1:{args.port}/  (add ?sample=1 for sample data)")
    app.run(host="127.0.0.1", port=args.port, debug=False)
