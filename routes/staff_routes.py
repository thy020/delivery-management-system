"""Staff routes: staff directory, staff records, availability and deactivation."""
from datetime import timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from access.access_control import AccessControl
from data_holders.time_window import TimeWindow
from data_holders.validation_result import ValidationError
from enums.role import Role
from routes.request_routes import services

staff = Blueprint("staff", __name__)


def staff_page(form=None, errors=None, status=200):
    actor = g.current_user
    AccessControl.require_role(actor, Role.OFFICE, Role.DELIVERY, Role.OWNER)
    repository = services()["staff"]
    is_office = actor.selected_role == Role.OFFICE
    own_only = actor.selected_role == Role.DELIVERY
    filters = {key: request.args.get(key, "").strip()[:100] for key in ("q", "status")}
    if filters["status"] not in {"", "active", "inactive"}:
        abort(400, description="Select a valid employment status.")
    moment = services()["clock"]().replace(tzinfo=None)
    now = TimeWindow(moment, moment + timedelta(minutes=1))
    pending = {}
    for item in repository.allocations():
        if item.is_active:
            pending[item.staff_id] = pending.get(item.staff_id, 0) + 1
    members = [
        item
        for item in repository.search(filters["q"], filters["status"])
        if not own_only or item.id == actor.delivery_staff_id
    ]
    rows = []
    for item in members:
        available = item.active and item.schedule.is_available(now)
        blocked = pending.get(item.id, 0)
        rows.append(
            {
                **item.to_dict(),
                "availability": "available" if available else "unavailable",
                "active_deliveries": blocked,
                "can_edit": is_office and item.active,
                "can_deactivate": is_office and item.active and not blocked,
                "deactivate_blocked_reason": "Has active deliveries" if is_office and item.active and blocked else None,
            }
        )
    everyone = repository.all() if not own_only else members
    editing = repository.get(request.args.get("edit", "")) if is_office and request.args.get("edit") else None
    if request.args.get("edit") and is_office and editing is None:
        abort(404, description="Staff member not found.")
    periods = [
        {
            "staff_id": item.id,
            "staff_name": item.name,
            "id": period.id,
            "type": period.type,
            "description": period.describe(),
        }
        for item in members
        if item.active
        for period in item.schedule.periods
    ]
    return (
        render_template(
            "staff.html",
            staff=rows,
            filters=filters,
            form=form or {},
            errors=errors or {},
            editing_staff=editing,
            staff_options=(
                [(item.id, f"{item.name} ({item.id})") for item in everyone if item.active]
                if not actor.selected_role == Role.OWNER
                else []
            ),
            availability_periods=periods,
            can_manage_staff=is_office,
            can_manage_availability=is_office or own_only,
            summary={
                "total": len(everyone),
                "active": sum(item.active for item in everyone),
                "available": sum(item.active and item.schedule.is_available(now) for item in everyone),
                "unavailable": sum(item.active and not item.schedule.is_available(now) for item in everyone),
            },
        ),
        status,
    )


def back_to_staff():
    return redirect(url_for("staff.staff_list"), code=303)


@staff.route("/staff", methods=["GET", "POST"])
def staff_list():
    if request.method == "GET":
        return staff_page()
    form = request.form.to_dict()
    try:
        member = services()["workforce"].register_staff(form, actor=g.current_user)
    except ValidationError as exc:
        return staff_page(form, exc.errors, exc.status)
    flash(
        f"{member.name} registered as {member.id}. Set their password with the set-account-password command.", "success"
    )
    return back_to_staff()


@staff.post("/staff/availability")
def add_availability():
    form = request.form.to_dict()
    try:
        period = services()["workforce"].add_availability(form, actor=g.current_user)
    except ValidationError as exc:
        if exc.status == 403:
            raise
        return staff_page(form, exc.errors, exc.status)
    flash(f"Added: {period.describe()}.", "success")
    return back_to_staff()


@staff.post("/staff/<staff_id>")
def update_staff(staff_id):
    form = request.form.to_dict()
    try:
        services()["workforce"].update_staff(staff_id, form, actor=g.current_user)
    except ValidationError as exc:
        if exc.status in {403, 404}:
            raise
        return staff_page(form, exc.errors, exc.status)
    flash("Staff details updated.", "success")
    return back_to_staff()


@staff.post("/staff/<staff_id>/availability/<period_id>/remove")
def remove_availability(staff_id, period_id):
    services()["workforce"].remove_availability(staff_id, period_id, actor=g.current_user)
    flash("Availability period removed.", "success")
    return back_to_staff()


@staff.post("/staff/<staff_id>/deactivate")
def deactivate(staff_id):
    try:
        member = services()["workforce"].deactivate(staff_id, actor=g.current_user)
    except ValidationError as exc:
        if exc.status in {403, 404}:
            raise
        flash(" ".join(exc.errors.values()), "error")
        return back_to_staff()
    flash(f"{member.name} has been recorded as having left; sign-in disabled.", "success")
    return back_to_staff()
