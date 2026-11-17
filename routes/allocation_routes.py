"""Allocation routes: office staff assign accepted deliveries to available delivery staff."""
from datetime import timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from access.access_control import AccessControl
from data_holders.time_window import TimeWindow
from data_holders.validation_result import ValidationError
from enums.delivery_status import DeliveryStatus
from enums.role import Role
from routes.request_routes import request_views, services

allocation = Blueprint("allocation", __name__)


def allocation_page(form=None, errors=None, status=200):
    AccessControl.require_role(g.current_user, Role.OFFICE)
    records, items = request_views()
    lookup = {row["id"]: row for row in items}
    values = dict(form or {})
    selected_id = values.get("request_id", request.args.get("request_id", ""))
    if selected_id and selected_id not in lookup and not errors:
        abort(404, description="Delivery request not found.")
    open_deliveries = [
        row
        for row in records["deliveries"]
        if row["status"] in {DeliveryStatus.AWAITING_ALLOCATION, DeliveryStatus.ALLOCATED}
    ]
    accepted = [
        {
            **lookup[row["request_id"]],
            "scheduled_pickup": row["estimated_pickup"],
            "allocation_status": row["status"],
            "can_allocate": True,
        }
        for row in open_deliveries
    ]
    selected = next((row for row in open_deliveries if row["request_id"] == selected_id), None)
    moment = services()["clock"]().replace(tzinfo=None)
    today = TimeWindow(moment, moment + timedelta(minutes=1))
    active = services()["staff"].active()
    available_now = sum(item.schedule.is_available(today) for item in active)
    if selected:
        values.setdefault("scheduled_pickup", selected["estimated_pickup"])
        candidates = services()["allocation"].candidates(
            selected["id"], selected["estimated_pickup"], actor=g.current_user
        )
        available = [
            {
                "id": item.id,
                "name": item.name,
                "availability": "available" if eligible else "unavailable",
                "period": reason,
            }
            for item, eligible, reason in candidates
        ]
        eligible_staff = [{"id": item.id, "name": item.name} for item, eligible, _ in candidates if eligible]
    else:
        available = [
            {
                "id": item.id,
                "name": item.name,
                "availability": "available" if item.schedule.is_available(today) else "unavailable",
                "period": item.schedule.describe_at(today),
            }
            for item in active
        ]
        eligible_staff = [{"id": item.id, "name": item.name} for item in active if item.availability_periods]
    names = {item.id: item.name for item in services()["staff"].all()}
    allocations = [{**row.to_dict(), "staff_name": names.get(row.staff_id, row.staff_id)}
                   for row in reversed(services()["staff"].allocations())]
    return (
        render_template(
            "allocation.html",
            accepted_requests=accepted,
            available_staff=available,
            eligible_staff=eligible_staff,
            allocations=allocations,
            selected_request_id=selected_id,
            form=values,
            errors=errors or {},
            summary={
                "awaiting_allocation": sum(
                    row["status"] == DeliveryStatus.AWAITING_ALLOCATION for row in open_deliveries
                ),
                "allocated": sum(row["status"] == DeliveryStatus.ALLOCATED for row in open_deliveries),
                "available_staff": available_now,
            },
        ),
        status,
    )


@allocation.get("/allocation")
def allocation_overview():
    return allocation_page()


@allocation.post("/allocations")
def allocate():
    form = request.form.to_dict()
    try:
        record, staff, reallocation = services()["allocation"].allocate(form, actor=g.current_user)
    except ValidationError as exc:
        return allocation_page(form, exc.errors, exc.status)
    flash(
        f"{record.request_id} {'reallocated' if reallocation else 'allocated'} to {staff.name} "
        f"for pickup {record.window}.",
        "success",
    )
    return redirect(url_for("allocation.allocation_overview"), code=303)
