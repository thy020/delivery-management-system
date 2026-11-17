"""Delivery staff: a staff member, their schedule and the rules for taking or leaving work."""
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from data_holders.contact_details import ContactDetails
from data_holders.validation_result import ValidationError, ValidationResult
from domain.availability_schedule import AvailabilitySchedule


@dataclass(frozen=True)
class DeliveryStaff:
    id: str
    name: str
    phone: str = ""
    email: str = ""
    user_account_id: str | None = None
    start_date: str = ""
    employment_status: str = "active"
    availability_periods: list = field(default_factory=list)
    left_on: str | None = None

    @classmethod
    def from_dict(cls, row):
        return cls(**{key: value for key, value in row.items() if key in cls.__dataclass_fields__})

    @classmethod
    def from_form(cls, form, staff_id, today):
        result = ValidationResult()
        contact = ContactDetails.from_form(form, "staff", result.errors)
        if not contact.email:
            result.errors["staff_email"] = "Enter the email address used for their sign-in account."
        start_date = form.get("start_date", "").strip() or today.isoformat()
        try:
            date.fromisoformat(start_date)
        except ValueError:
            result.errors["start_date"] = "Enter a valid start date."
        result.require_valid()
        return cls(staff_id, contact.name, contact.phone, contact.email, start_date=start_date)

    @property
    def active(self):
        return self.employment_status == "active"

    @property
    def schedule(self):
        return AvailabilitySchedule.from_rows(self.availability_periods)

    def assess(self, window, allocations, exclude_delivery_id=None):
        if not self.active:
            return False, "No longer works for the business"
        if not self.schedule.is_available(window):
            return False, "Not recorded as available for the whole delivery window"
        clash = next((item for item in allocations if item.staff_id == self.id
                      and item.delivery_id != exclude_delivery_id and item.conflicts_with(window)), None)
        if clash:
            return False, f"Already allocated to {clash.request_id} ({clash.window})"
        return True, "Available and no clashing jobs"

    def require_can_leave(self, allocations):
        if not self.active:
            raise ValidationError({"__all__": f"{self.name} has already left the business."}, 409)
        pending = [item.request_id for item in allocations if item.staff_id == self.id and item.is_active]
        if pending:
            raise ValidationError(
                {
                    "__all__": f"{self.name} still has unfinished deliveries ({', '.join(pending)}); "
                    "reallocate them first."
                },
                409,
            )

    def left(self, today):
        return replace(self, employment_status="inactive", left_on=today.isoformat())

    def to_dict(self):
        return asdict(self)
