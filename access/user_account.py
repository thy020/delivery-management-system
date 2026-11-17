"""Authentication identity, separate from Customer and DeliveryStaff records."""
from dataclasses import dataclass, field, replace
from hashlib import sha256
from enums.role import Role


@dataclass(frozen=True)
class UserAccount:
    id: str
    name: str
    email: str
    roles: tuple[Role, ...]
    active: bool
    password_hash: str = ""
    customer_id: str | None = None
    delivery_staff_id: str | None = None
    selected_role: Role | None = None
    demo_password: str = field(default="", repr=False)

    @classmethod
    def from_dict(cls, row):
        return cls(id=row["id"], name=row["name"], email=row["email"],
                   roles=tuple(Role(role) for role in row.get("roles", [])), active=row.get("active") is True,
                   password_hash=row.get("password_hash") or "", customer_id=row.get("customer_id"),
                   delivery_staff_id=row.get("delivery_staff_id"),
                   demo_password=(row.get("password") or "") if cls.is_demo_record(row) else "")

    @staticmethod
    def is_demo_record(row):
        return row.get("id", "").startswith("USR-DEMO-") and row.get("email", "").casefold().endswith("@example.test")

    @property
    def role(self):
        return self.selected_role.label if self.selected_role else "Role not selected"

    @property
    def session_version(self):
        return sha256((self.password_hash or self.demo_password).encode()).hexdigest()

    def in_role(self, role):
        selected = Role(role)
        if selected not in self.roles:
            raise ValueError("Role is not assigned to this account.")
        return replace(self, selected_role=selected)
