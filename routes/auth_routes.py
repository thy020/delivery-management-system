"""Sign in, role selection, logout and terminal-only account provisioning."""
from time import monotonic
import secrets
from urllib.parse import unquote, urlsplit

import click
from flask import Blueprint, current_app, g, redirect, render_template, request, session
from werkzeug.security import generate_password_hash
from access.user_account import UserAccount
from enums.role import Role

auth = Blueprint("auth", __name__)


def safe_return_path(value):
    decoded = unquote(value or "")
    try:
        parsed = urlsplit(decoded)
    except ValueError:
        return None
    if (not decoded.startswith("/") or decoded.startswith("//") or parsed.netloc or parsed.scheme
            or len(decoded) > 2000 or "\\" in decoded or any(ord(char) < 32 for char in decoded)):
        return None
    return decoded


@auth.route("/login", methods=["GET", "POST"])
def login():
    access = current_app.extensions["workflow"]["access"]
    if g.current_user:
        return redirect(g.current_user.selected_role.landing)
    error, status = "", 200
    email = request.form.get("email", "").strip()[:254]
    target = safe_return_path(request.form.get("next", request.args.get("next", ""))) or ""
    if request.method == "POST":
        # A small local-app throttle; never trust a caller-supplied forwarded IP.
        attempts = current_app.extensions["login_attempts"]
        key, now = request.remote_addr or "local", monotonic()
        attempts[key] = [when for when in attempts.get(key, []) if now - when < 60]
        if len(attempts[key]) >= 8:
            error, status = "Too many sign-in attempts. Please wait a minute and try again.", 429
        else:
            account = access.authenticate(email, request.form.get("password", ""))
            if account is None:
                attempts[key].append(now)
                error, status = "Unable to sign in. Check your email and password, or contact the office.", 400
            else:
                attempts.pop(key, None)
                session.clear()
                session.update(user_id=account.id, active_role=account.selected_role.value,
                               auth_version=account.session_version, _csrf=secrets.token_urlsafe(32))
                session.permanent = True
                return redirect(
                    (
                        target
                        if target not in {"/login", "/logout", "/role"} and target
                        else account.selected_role.landing
                    ),
                    code=303,
                )
    demo_accounts = [row for row in access.store.snapshot()["users"] if UserAccount.is_demo_record(row)
                     and row.get("active") is True and row.get("password") and not row.get("password_hash")]
    demo = next(
        (row for row in demo_accounts if row.get("email") == "office@example.test"), next(iter(demo_accounts), None)
    )
    demo_login = {"email": demo["email"], "password": demo["password"]} if demo else None
    return render_template("login.html", email=email, next_path=target, error=error, demo_login=demo_login), status


@auth.post("/logout")
def logout():
    session.clear()
    return redirect("/login", code=303)


@auth.post("/role")
def switch_role():
    account = g.current_user
    try:
        role = Role(request.form.get("role", ""))
    except ValueError:
        return (
            render_template("error.html", code=403, title="Role unavailable", message="Choose an assigned role."),
            403,
        )
    access = current_app.extensions["workflow"]["access"]
    if account is None or role not in access.usable_roles(account):
        return (
            render_template("error.html", code=403, title="Role unavailable", message="Choose an assigned role."),
            403,
        )
    session["active_role"] = role.value
    return redirect(role.landing, code=303)


def register_account_command(app):
    @app.cli.command("set-account-password")
    @click.option("--email", required=True, help="Email of an existing office-provisioned account.")
    @click.password_option(confirmation_prompt=True)
    def set_account_password(email, password):
        """Set a password and activate an existing account; does not grant roles."""
        if not 10 <= len(password) <= 128:
            raise click.ClickException("Use a password between 10 and 128 characters.")
        store = app.extensions["workflow"]["store"]
        access = app.extensions["workflow"]["access"]
        matches = [
            UserAccount.from_dict(row)
            for row in store.snapshot()["users"]
            if row.get("email", "").casefold() == email.strip().casefold()
        ]
        account = matches[0] if len(matches) == 1 else None
        if account is None or not access.usable_roles(account):
            raise click.ClickException("Account not found, or its assigned roles/profiles are not ready.")
        encoded = generate_password_hash(password)
        with store.transaction() as records:
            row = next(row for row in records["users"] if row["id"] == account.id)
            row.update(password_hash=encoded, active=True)
            row.pop("password", None)
        click.echo("Password saved securely. Account is active; previous sessions are invalidated.")
