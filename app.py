"""Local Flask application for the customer/request/quotation workflow.

Run: python app.py. This assignment app uses local JSON accounts and binds to
loopback; staff-assignment and fulfilment mutations remain separate work.
"""
from datetime import datetime, timedelta
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from zoneinfo import ZoneInfo

from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from coordinators.allocation_coordinator import AllocationCoordinator
from coordinators.customer_service_coordinator import CustomerServiceCoordinator
from coordinators.quotation_coordinator import QuotationCoordinator
from coordinators.workforce_coordinator import WorkforceCoordinator
from data_holders.validation_result import ValidationError
from domain.service_area import DEFAULT_POSTCODES, ServiceArea
from repositories.customer_repository import CustomerRepository
from repositories.delivery_repository import DeliveryRepository
from repositories.json_store import JsonStore, PersistenceError
from repositories.request_repository import RequestRepository
from repositories.staff_repository import StaffRepository
from routes.allocation_routes import allocation
from routes.request_routes import workflow
from routes.auth_routes import auth, register_account_command
from routes.fulfilment_routes import fulfilment_bp
from routes.staff_routes import staff
from access.access_control import AccessControl
from enums.role import Role


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATA_DIR=Path(app.root_path) / "data",
        SECRET_KEY=os.environ.get("DMS_SECRET_KEY"),
        SERVICE_AREA_POSTCODES=os.environ.get("DMS_SERVICE_POSTCODES"),
        MAX_CONTENT_LENGTH=64 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        CLOCK=lambda: datetime.now(ZoneInfo("Australia/Melbourne")),
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)
        secret_file = Path(app.instance_path) / "session.key"
        try:
            fd = os.open(secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w") as stream:
                stream.write(secrets.token_hex(32))
        app.config["SECRET_KEY"] = secret_file.read_text().strip()
        if not app.config["SECRET_KEY"]:
            raise RuntimeError("The session key file is empty; restore or remove it before starting.")

    configured = app.config["SERVICE_AREA_POSTCODES"]
    area_file = Path(app.config["DATA_DIR"]) / "service_area.json"
    if configured is None and area_file.exists() and area_file.read_text().strip():
        area_config = json.loads(area_file.read_text())
        if (
            not isinstance(area_config, dict)
            or area_config.get("state", "VIC") != "VIC"
            or "postcodes" not in area_config
        ):
            raise ValueError("service_area.json needs state VIC and a postcodes list.")
        configured = area_config["postcodes"]
    postcodes = DEFAULT_POSTCODES if configured is None else configured
    if isinstance(postcodes, str):
        postcodes = postcodes.replace(",", " ").split()
    if (
        not isinstance(postcodes, (list, tuple, set, frozenset))
        or not postcodes
        or any(not re.fullmatch(r"[0-9]{4}", str(code)) for code in postcodes)
    ):
        raise ValueError("Configure at least one valid four-digit service postcode.")
    area = ServiceArea(frozenset(str(code) for code in postcodes))
    store = JsonStore(app.config["DATA_DIR"])
    access = AccessControl(store)
    app.extensions["workflow"] = {
        "store": store, "area": area, "access": access,
        "customers": CustomerRepository(store), "requests": RequestRepository(store),
        "deliveries": DeliveryRepository(store),
        "intake": CustomerServiceCoordinator(store, area, app.config["CLOCK"]),
        "quotation": QuotationCoordinator(store, app.config["CLOCK"]),
        "staff": StaffRepository(store),
        "allocation": AllocationCoordinator(store, app.config["CLOCK"]),
        "workforce": WorkforceCoordinator(store, app.config["CLOCK"]),
        "clock": app.config["CLOCK"],
    }
    app.extensions["login_attempts"] = {}

    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_urlsafe(32)
        return session["_csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def verify_csrf():
        g.current_user = None
        account_id = session.get("user_id")
        if account_id:
            account = access.get(account_id)
            try:
                role = Role(session.get("active_role"))
            except ValueError:
                role = None
            if (account and account.active and (account.password_hash or account.demo_password)
                    and session.get("auth_version") == account.session_version
                    and role in access.usable_roles(account)):
                g.current_user = account.in_role(role)
            else:
                session.clear()
        if request.method == "POST":
            expected, supplied = session.get("_csrf", ""), request.form.get("csrf_token", "")
            if not expected or not supplied or not hmac.compare_digest(expected.encode(), supplied.encode()):
                abort(400, description="The form session expired. Reopen the page and submit again.")

    @app.before_request
    def authorize_route():
        if request.endpoint is None:
            return None
        if request.endpoint in {"static", "auth.login", "auth.logout", "theme"}:
            return None
        if not g.current_user:
            target = request.full_path.rstrip("?") if request.method == "GET" else request.path
            return redirect(url_for("auth.login", next=target), code=303)
        permissions = {
            "workflow.customers": {Role.OFFICE},
            "workflow.new_request": {Role.OFFICE, Role.CUSTOMER},
            "workflow.create_request": {Role.OFFICE, Role.CUSTOMER},
            "workflow.requests_list": {Role.OFFICE, Role.CUSTOMER},
            "workflow.request_details": {Role.OFFICE, Role.CUSTOMER, Role.DELIVERY},
            "workflow.edit_request": {Role.OFFICE, Role.CUSTOMER},
            "workflow.cancel_request": {Role.OFFICE, Role.CUSTOMER},
            "workflow.quotes": {Role.OFFICE} if request.method == "POST" else {Role.OFFICE, Role.CUSTOMER},
            "workflow.quote_decision": {Role.OFFICE, Role.CUSTOMER},
            "workflow.delivery_details": {Role.OFFICE, Role.CUSTOMER, Role.DELIVERY},
            "allocation.allocation_overview": {Role.OFFICE},
            "allocation.allocate": {Role.OFFICE},
            "workflow.assigned_deliveries": {Role.DELIVERY},
            "workflow.statistics": {Role.OWNER, Role.OFFICE},
            "fulfilment.index": {Role.OFFICE, Role.DELIVERY},
            "fulfilment.update": {Role.OFFICE, Role.DELIVERY},
            "staff.staff_list": {Role.OFFICE} if request.method == "POST" else {Role.OFFICE, Role.DELIVERY, Role.OWNER},
            "staff.add_availability": {Role.OFFICE, Role.DELIVERY},
            "staff.update_staff": {Role.OFFICE},
            "staff.remove_availability": {Role.OFFICE, Role.DELIVERY},
            "staff.deactivate": {Role.OFFICE},
        }
        if request.endpoint in permissions:
            access.require_role(g.current_user, *permissions[request.endpoint])

    @app.after_request
    def private_response(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def local_context():
        account = getattr(g, "current_user", None)
        role = account.selected_role if account else None
        return {"current_user": account, "active_role": role.value if role else "",
                "assigned_roles": access.usable_roles(account) if account else [],
                "is_office": role == Role.OFFICE, "is_customer": role == Role.CUSTOMER,
                "is_delivery_staff": role == Role.DELIVERY, "is_owner": role == Role.OWNER,
                "service_postcodes": sorted(area.postcodes)}

    @app.get("/theme")
    def theme():
        mode, target = request.args.get("mode", "system"), request.args.get("next", "/")
        if mode not in {"light", "dark", "system"}:
            abort(400)
        if (
            not target.startswith("/")
            or target.startswith("//")
            or "\\" in target
            or any(ord(char) < 32 for char in target)
        ):
            target = "/"
        response = redirect(target)
        response.set_cookie("theme", mode, max_age=31536000, httponly=True, samesite="Lax")
        return response

    @app.errorhandler(ValidationError)
    def validation_error(exc):
        return render_template("error.html", code=exc.status, title="Unable to complete this action",
                               message=" ".join(exc.errors.values())), exc.status

    @app.errorhandler(PersistenceError)
    def storage_error(exc):
        app.logger.exception("Workflow persistence failed")
        return (
            render_template(
                "error.html",
                code=503,
                title="Records temporarily unavailable",
                message="No success has been confirmed. Ask the office to check the data files before trying again.",
            ),
            503,
        )

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return render_template("error.html", code=exc.code, title=exc.name, message=exc.description), exc.code

    @app.errorhandler(500)
    def unexpected_error(exc):
        return (
            render_template(
                "error.html",
                code=500,
                title="Unable to complete this action",
                message="Please return to the requests page and check the current record before trying again.",
            ),
            500,
        )

    app.register_blueprint(workflow)
    app.register_blueprint(fulfilment_bp)
    app.register_blueprint(allocation)
    app.register_blueprint(staff)
    app.register_blueprint(auth)
    register_account_command(app)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
