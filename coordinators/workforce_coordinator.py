"""Workforce coordinator: registers, updates and deactivates staff and manages their availability."""
from access.access_control import AccessControl
from coordinators.customer_service_coordinator import new_id
from data_holders.availability_period import AvailabilityPeriod
from data_holders.validation_result import ValidationError
from domain.allocation import Allocation
from domain.delivery_staff import DeliveryStaff
from enums.role import Role
from repositories.staff_repository import StaffRepository


def find_staff(records, staff_id):
    row = next((row for row in records["staff"] if row["id"] == staff_id), None)
    if row is None:
        raise ValidationError({"__all__": "Staff member not found."}, 404)
    return row


class WorkforceCoordinator:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    @staticmethod
    def require_staff_record(actor, staff_id):
        AccessControl.require_role(actor, Role.OFFICE, Role.DELIVERY)
        if actor.selected_role == Role.DELIVERY and actor.delivery_staff_id != staff_id:
            raise ValidationError({"__all__": "You do not have permission to perform this action."}, 403)

    @staticmethod
    def _require_unique(records, staff, account_id=None):
        duplicate = StaffRepository.duplicate(records["staff"], staff)
        if duplicate:
            raise ValidationError(
                {"__all__": f"{duplicate['name']} ({duplicate['id']}) already uses that phone or email."}, 409
            )
        if any(
            row["id"] != account_id and row.get("email", "").casefold() == staff.email.casefold()
            for row in records["users"]
        ):
            raise ValidationError({"staff_email": "A sign-in account already uses this email address."}, 409)

    def register_staff(self, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        staff = DeliveryStaff.from_form(form, new_id("STF"), self.clock().date())
        account_id = new_id("USR")
        with self.store.transaction() as records:
            self._require_unique(records, staff)
            row = {**staff.to_dict(), "user_account_id": account_id}
            records["staff"].append(row)
            records["users"].append({"id": account_id, "name": staff.name, "email": staff.email,
                                     "roles": [Role.DELIVERY.value], "active": False, "password_hash": "",
                                     "customer_id": None, "delivery_staff_id": staff.id})
        return DeliveryStaff.from_dict(row)

    def update_staff(self, staff_id, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        with self.store.transaction() as records:
            row = find_staff(records, staff_id)
            staff = DeliveryStaff.from_form(form, staff_id, self.clock().date())
            account = next((item for item in records["users"] if item.get("delivery_staff_id") == staff_id), None)
            self._require_unique(records, staff, account["id"] if account else None)
            row.update(name=staff.name, phone=staff.phone, email=staff.email, start_date=staff.start_date)
            if account:
                account.update(name=staff.name, email=staff.email)
        return staff

    def add_availability(self, form, actor=None):
        staff_id = form.get("availability_staff_id", "")
        self.require_staff_record(actor, staff_id)
        errors = {}
        period = AvailabilityPeriod.from_form(form, new_id("AVP"), self.clock().date(), errors)
        if errors:
            raise ValidationError(errors)
        with self.store.transaction() as records:
            row = find_staff(records, staff_id)
            staff = DeliveryStaff.from_dict(row)
            if not staff.active:
                raise ValidationError({"availability_staff_id": f"{staff.name} has left the business."}, 409)
            existing = staff.schedule.overlapping(period)
            if existing:
                raise ValidationError(
                    {"period_start": f"This overlaps an existing period: {existing.describe()}."}, 409
                )
            row["availability_periods"] = [*row.get("availability_periods", []), period.to_dict()]
        return period

    def remove_availability(self, staff_id, period_id, actor=None):
        self.require_staff_record(actor, staff_id)
        with self.store.transaction() as records:
            row = find_staff(records, staff_id)
            remaining = [item for item in row.get("availability_periods", []) if item["id"] != period_id]
            if len(remaining) == len(row.get("availability_periods", [])):
                raise ValidationError({"__all__": "Availability period not found."}, 404)
            row["availability_periods"] = remaining

    def deactivate(self, staff_id, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        with self.store.transaction() as records:
            row = find_staff(records, staff_id)
            staff = DeliveryStaff.from_dict(row)
            staff.require_can_leave([Allocation(**item) for item in records["allocations"]])
            row.update(staff.left(self.clock().date()).to_dict())
            for account in records["users"]:
                if account.get("delivery_staff_id") == staff_id and account.get("roles") == [Role.DELIVERY.value]:
                    account["active"] = False
        return staff
