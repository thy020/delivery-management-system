"""Central account, role, ownership and current-assignment checks."""
import secrets
import hmac
from werkzeug.security import check_password_hash, generate_password_hash
from access.user_account import UserAccount
from data_holders.validation_result import ValidationError
from enums.role import Role


class AccessControl:
    def __init__(self, store):
        self.store = store
        self._dummy_hash = generate_password_hash(secrets.token_urlsafe(24))

    def get(self, account_id):
        row = next((row for row in self.store.snapshot()["users"] if row["id"] == account_id), None)
        return UserAccount.from_dict(row) if row else None

    def usable_roles(self, account):
        records = self.store.snapshot()
        customers = {row["id"] for row in records["customers"]}
        active_staff = {row["id"] for row in records["staff"] if row.get("employment_status") == "active"}
        return tuple(role for role in account.roles
                     if (role != Role.CUSTOMER or account.customer_id in customers)
                     and (role != Role.DELIVERY or account.delivery_staff_id in active_staff))

    def authenticate(self, email, password):
        rows = [
            row for row in self.store.snapshot()["users"] if row.get("email", "").casefold() == email.strip().casefold()
        ]
        account = UserAccount.from_dict(rows[0]) if len(rows) == 1 else None
        password_hash = account.password_hash if account and account.password_hash else self._dummy_hash
        try:
            valid = check_password_hash(password_hash, password)
        except (ValueError, TypeError):
            valid = False
        # Readable passwords are supported only for the fictional, reserved-domain
        # demo fixtures. A configured hash always takes precedence.
        if account and not account.password_hash and account.demo_password:
            valid = hmac.compare_digest(account.demo_password.encode(), password.encode())
        if not valid or account is None or not account.active:
            return None
        roles = self.usable_roles(account)
        return account.in_role(roles[0]) if roles else None

    @staticmethod
    def require_role(actor, *roles):
        if actor is None or not actor.active or actor.selected_role not in roles:
            raise ValidationError({"__all__": "You do not have permission to perform this action."}, 403)

    @classmethod
    def require_customer(cls, actor, customer_id):
        cls.require_role(actor, Role.OFFICE, Role.CUSTOMER)
        if actor.selected_role == Role.CUSTOMER and actor.customer_id != customer_id:
            raise ValidationError({"__all__": "Record not found."}, 404)

    @classmethod
    def require_request(cls, actor, row):
        if row is None:
            raise ValidationError({"__all__": "Request not found."}, 404)
        cls.require_customer(actor, row["customer_id"])
