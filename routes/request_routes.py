"""HTTP adapters for customer intake, requests, quotations and delivery handover."""
from datetime import date
from decimal import Decimal
from math import ceil
import secrets
from urllib.parse import urlencode

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from data_holders.validation_result import ValidationError
from domain.delivery_request import DeliveryRequest
from enums.role import Role

workflow = Blueprint("workflow", __name__)


def services():
    return current_app.extensions["workflow"]


def request_views():
    records = services()["store"].snapshot()
    actor = g.current_user
    if actor.selected_role == Role.CUSTOMER:
        allowed = {row["id"] for row in records["delivery_requests"] if row["customer_id"] == actor.customer_id}
    elif actor.selected_role == Role.DELIVERY:
        allowed = {row["request_id"] for row in records["deliveries"] if row["staff_id"] == actor.delivery_staff_id}
    else:
        allowed = {row["id"] for row in records["delivery_requests"]}
    records["delivery_requests"] = [row for row in records["delivery_requests"] if row["id"] in allowed]
    records["quotes"] = [row for row in records["quotes"] if row["request_id"] in allowed]
    records["deliveries"] = [row for row in records["deliveries"] if row["request_id"] in allowed]
    customers = {row["id"]: row for row in records["customers"]}
    items = []
    for row in records["delivery_requests"]:
        item = DeliveryRequest.from_dict(row)
        customer = customers.get(item.customer_id, {"name": "Customer unavailable", "phone": ""})
        weight = sum((Decimal(parcel.weight_kg) for parcel in item.parcels if parcel.weight_kg is not None), Decimal(0))
        items.append(
            {
                **row,
                "customer_name": customer["name"],
                "customer_phone": customer["phone"],
                "pickup_suburb": item.pickup.suburb,
                "delivery_suburb": item.destination.suburb,
                "requested_date": item.pickup_date,
                "pickup_address": str(item.pickup),
                "delivery_address": str(item.destination),
                "pickup_window": "–".join(filter(None, (item.pickup_time_from, item.pickup_time_to))),
                "parcel_count": len(item.parcels),
                "parcel_description": item.parcels[0].description,
                "parcel_weight_kg": weight or None,
                "can_edit": actor.selected_role in {Role.OFFICE, Role.CUSTOMER} and item.status == "submitted",
                "can_quote": actor.selected_role == Role.OFFICE and item.status in {"submitted", "quoted"},
                "can_cancel": actor.selected_role in {Role.OFFICE, Role.CUSTOMER}
                and item.status in {"submitted", "quoted"},
            }
        )
    return records, items


def get_request(request_id):
    item = services()["requests"].get(request_id)
    if item is None:
        abort(404, description="Delivery request not found.")
    services()["access"].require_request(g.current_user, item.to_dict())
    return item


def request_form(form=None, errors=None, item=None, status=200):
    values = dict(form or {})
    selected_id = values.get("customer_id", "")
    if request.method == "GET":
        selected_id = request.args.get("customer_id", selected_id)
        if request.args.get("new_customer") == "1":
            selected_id = ""
    values["customer_id"] = selected_id
    if g.current_user.selected_role == Role.CUSTOMER:
        selected_id = g.current_user.customer_id
        values["customer_id"] = selected_id
    selected = services()["customers"].get(selected_id) if selected_id else None
    query = request.args.get("customer_q", "")[:100]
    customers = services()["customers"].search(query) if g.current_user.selected_role == Role.OFFICE else []
    if selected and selected.id not in {row.id for row in customers}:
        customers.insert(0, selected)
    values.setdefault("submission_token", secrets.token_urlsafe(24))
    return (
        render_template(
            "request_form.html",
            form=values,
            errors=errors or {},
            today=current_app.config["CLOCK"]().date().isoformat(),
            customers=customers,
            selected_customer=selected,
            customer_q=query,
            editing=item,
            form_action=(
                url_for("workflow.edit_request", request_id=item.id) if item else url_for("workflow.create_request")
            ),
        ),
        status,
    )


@workflow.get("/")
def home():
    if g.current_user.selected_role != Role.OWNER:
        return redirect(g.current_user.selected_role.landing)
    records, items = request_views()
    deliveries = records["deliveries"]
    waiting = [row for row in deliveries if row["status"] == "awaiting_allocation"]
    lookup = {row["id"]: row for row in items}
    return render_template(
        "owner_overview.html",
        today_label=current_app.config["CLOCK"]().strftime("%A %d %B %Y"),
        summary={
            "total_requests": len(items),
            "pending_quotations": sum(row["status"] in {"submitted", "quoted"} for row in items),
            "active_deliveries": sum(row["status"] in {"allocated", "picked_up", "in_transit"} for row in deliveries),
            "completed_deliveries": sum(row["status"] == "delivered" for row in deliveries),
        },
        recent_requests=sorted(items, key=lambda row: row["created_at"], reverse=True)[:8],
        awaiting_allocation=[
            {**lookup[row["request_id"]], "id": row["id"], "scheduled_pickup": row["estimated_pickup"]}
            for row in waiting
        ],
        pipeline=[
            {
                "key": state.replace("_", "-"),
                "label": state.replace("_", " ").title(),
                "count": sum(row["status"] == state for row in items),
                "href": "/requests?status=" + state,
            }
            for state in ("submitted", "quoted", "accepted", "rejected", "cancelled")
        ],
    )


@workflow.route("/customers", methods=["GET", "POST"])
def customers():
    form, errors, status = {}, {}, 200
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            customer = services()["intake"].create_customer(form, actor=g.current_user)
        except ValidationError as exc:
            errors, status = exc.errors, exc.status
        else:
            flash(f"Customer {customer.name} recorded. You can now create their delivery request.", "success")
            return redirect(url_for("workflow.new_request", customer_id=customer.id), code=303)
    query = request.args.get("q", "")[:100]
    return render_template("customers.html", customers=services()["customers"].search(query), q=query,
                           form=form, errors=errors), status


@workflow.get("/requests/new")
def new_request():
    return request_form()


@workflow.post("/requests")
def create_request():
    form = request.form.to_dict()
    try:
        item, created = services()["intake"].create_request(form, actor=g.current_user)
    except ValidationError as exc:
        return request_form(form, exc.errors, status=exc.status)
    flash(
        f"Delivery request {item.id} recorded." if created else f"This submission was already recorded as {item.id}.",
        "success" if created else "info",
    )
    return redirect(url_for("workflow.request_details", request_id=item.id), code=303)


@workflow.get("/requests")
def requests_list():
    _, items = request_views()
    filters = {key: request.args.get(key, "").strip()[:100] for key in ("q", "status", "date_from", "date_to")}
    allowed = {"submitted", "quoted", "accepted", "rejected", "cancelled"}
    if filters["status"] and filters["status"] not in allowed:
        abort(400, description="Select a valid request status.")
    for key in ("date_from", "date_to"):
        if filters[key]:
            try:
                date.fromisoformat(filters[key])
            except ValueError:
                abort(400, description="Enter a valid filter date.")
    if filters["date_from"] and filters["date_to"] and filters["date_from"] > filters["date_to"]:
        abort(400, description="The end date must be on or after the start date.")
    summary = {
        "total": len(items),
        "awaiting_quote": sum(row["status"] == "submitted" for row in items),
        "awaiting_decision": sum(row["status"] == "quoted" for row in items),
        "accepted": sum(row["status"] == "accepted" for row in items),
    }
    rows = [
        row
        for row in items
        if (not filters["q"] or filters["q"].casefold() in (row["id"] + row["customer_name"]).casefold())
        and (not filters["status"] or row["status"] == filters["status"])
        and (not filters["date_from"] or row["pickup_date"] >= filters["date_from"])
        and (not filters["date_to"] or row["pickup_date"] <= filters["date_to"])
    ]
    key, direction = request.args.get("sort", "date"), request.args.get("dir", "desc")
    if key not in {"id", "customer", "date", "status"} or direction not in {"asc", "desc"}:
        abort(400, description="Choose a valid sort order.")
    rows.sort(
        key=lambda row: (
            row[{"id": "id", "customer": "customer_name", "date": "pickup_date", "status": "status"}[key]].casefold(),
            row["id"],
        ),
        reverse=direction == "desc",
    )
    pages = max(1, ceil(len(rows) / 20))
    page = request.args.get("page", 1, type=int)
    if page is None or not 1 <= page <= pages:
        abort(400, description="Choose a valid results page.")

    def page_url(number):
        return "/requests?" + urlencode({**filters, "sort": key, "dir": direction, "page": number})
    return render_template(
        "requests.html",
        requests=rows[(page - 1) * 20 : page * 20],
        summary=summary,
        filters=filters,
        sort={"key": key, "dir": direction},
        status_options=[
            (state, state.title()) for state in ("submitted", "quoted", "accepted", "rejected", "cancelled")
        ],
        pagination={
            "page": page,
            "pages": pages,
            "total": len(rows),
            "prev_url": page_url(page - 1) if page > 1 else None,
            "next_url": page_url(page + 1) if page < pages else None,
        },
    )


@workflow.get("/requests/<request_id>")
def request_details(request_id):
    records, items = request_views()
    row = next((row for row in items if row["id"] == request_id), None)
    if row is None:
        abort(404, description="Delivery request not found.")
    return render_template(
        "request_details.html",
        item=row,
        quotes=[
            {**quote, "amount": Decimal(quote["amount_aud"])}
            for quote in records["quotes"]
            if quote["request_id"] == request_id
        ],
    )


@workflow.route("/requests/<request_id>/edit", methods=["GET", "POST"])
def edit_request(request_id):
    item = get_request(request_id)
    if item.status != "submitted":
        abort(409, description="Only submitted, unquoted requests can be edited.")
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            services()["intake"].update_request(request_id, form, actor=g.current_user)
        except ValidationError as exc:
            return request_form(form, exc.errors, item=item, status=exc.status)
        flash("Request details updated.", "success")
        return redirect(url_for("workflow.request_details", request_id=request_id), code=303)
    form = {
        "customer_id": item.customer_id,
        "recipient_name": item.recipient.name,
        "recipient_phone": item.recipient.phone,
        "pickup_date": item.pickup_date,
        "pickup_time_from": item.pickup_time_from,
        "pickup_time_to": item.pickup_time_to,
        "parcel_description": item.parcels[0].description,
        "parcel_count": len(item.parcels),
        "parcel_weight_kg": (
            str(sum(Decimal(parcel.weight_kg or "0") for parcel in item.parcels)) if item.parcels[0].weight_kg else ""
        ),
        "special_instructions": item.special_instructions,
    }
    for prefix, address in (("pickup", item.pickup), ("delivery", item.destination)):
        form.update({f"{prefix}_{key}": value for key, value in vars(address).items()})
    return request_form(form, item=item)


@workflow.post("/requests/<request_id>/cancel")
def cancel_request(request_id):
    services()["intake"].cancel_request(request_id, actor=g.current_user)
    flash("Request cancelled; its history has been retained.", "success")
    return redirect(url_for("workflow.request_details", request_id=request_id), code=303)


def quotation_page(form=None, errors=None, status=200):
    records, items = request_views()
    lookup = {row["id"]: row for row in items}
    values = dict(form or {})
    values.setdefault("submission_token", secrets.token_urlsafe(24))
    selected_id = values.get("request_id", request.args.get("request_id", ""))
    if selected_id and selected_id not in lookup and not errors:
        abort(404, description="Delivery request not found.")
    quotes = [
        {
            **row,
            "amount": Decimal(row["amount_aud"]),
            "customer_name": lookup[row["request_id"]]["customer_name"],
            "can_record_decision": row["status"] == "pending"
            and lookup[row["request_id"]]["current_quote_id"] == row["id"]
            and lookup[row["request_id"]]["status"] == "quoted",
            "is_current": lookup[row["request_id"]]["current_quote_id"] == row["id"],
        }
        for row in records["quotes"]
    ]
    return (
        render_template(
            "quote.html",
            form=values,
            errors=errors or {},
            selected_request=lookup.get(selected_id),
            awaiting_quote=[row for row in items if row["can_quote"]],
            quotes=list(reversed(quotes)),
            summary={
                "total": len(quotes),
                **{
                    state: sum(row["status"] == state for row in quotes)
                    for state in ("pending", "accepted", "rejected")
                },
            },
        ),
        status,
    )


@workflow.route("/quotes", methods=["GET", "POST"])
def quotes():
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            quote, created = services()["quotation"].issue(form, actor=g.current_user)
        except ValidationError as exc:
            return quotation_page(form, exc.errors, exc.status)
        flash(
            (
                "Quotation issued; any previous open offer has been superseded."
                if created
                else "This quotation has already been recorded."
            ),
            "success",
        )
        return redirect(url_for("workflow.quotes", request_id=quote.request_id), code=303)
    return quotation_page()


@workflow.post("/quotes/<quote_id>/<decision>")
def quote_decision(quote_id, decision):
    if decision not in {"accept", "reject"}:
        abort(404)
    item, changed = services()["quotation"].decide(quote_id, decision == "accept", actor=g.current_user)
    flash(
        (
            (
                f"Quotation accepted. Delivery {item.delivery_id} is awaiting allocation."
                if decision == "accept"
                else "Quotation rejected; no delivery was created."
            )
            if changed
            else "This decision was already recorded; no duplicate record was created."
        ),
        "success",
    )
    return redirect(url_for("workflow.request_details", request_id=item.id), code=303)


@workflow.get("/deliveries/<delivery_id>")
def delivery_details(delivery_id):
    records, items = request_views()
    row = next((row for row in records["deliveries"] if row["id"] == delivery_id), None)
    if row is None:
        abort(404, description="Delivery not found.")
    delivery = services()["deliveries"].get(delivery_id)
    item = next(row for row in items if row["id"] == delivery.request_id)
    return render_template("delivery_details.html", delivery=delivery, item=item, amount=Decimal(delivery.amount_aud))


@workflow.get("/assigned-deliveries")
def assigned_deliveries():
    records, items = request_views()
    lookup = {row["id"]: row for row in items}
    rows = [{**row, "customer_name": lookup[row["request_id"]]["customer_name"],
             "pickup_address": lookup[row["request_id"]]["pickup_address"],
             "delivery_address": lookup[row["request_id"]]["delivery_address"]} for row in records["deliveries"]]
    return render_template("assigned_deliveries.html", deliveries=rows)


@workflow.get("/statistics")
def statistics():
    from coordinators.statistics_coordinator import StatisticsCoordinator
    report = StatisticsCoordinator(services()["store"], current_app.config["CLOCK"]).report(
        request.args, g.current_user
    )
    return render_template("statistics.html", **report)
