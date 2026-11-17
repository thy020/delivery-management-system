"""Request aggregate: intake details, current offer, delivery and status history."""
from dataclasses import asdict, dataclass, field
from datetime import date, time
import re
from data_holders.address import Address
from data_holders.contact_details import ContactDetails
from data_holders.validation_result import ValidationResult, ValidationError
from domain.parcel import Parcel
from domain.status_event import StatusEvent
from enums.delivery_request_status import DeliveryRequestStatus as State


@dataclass
class DeliveryRequest:
    id: str
    customer_id: str
    recipient: ContactDetails
    pickup: Address
    destination: Address
    pickup_date: str
    pickup_time_from: str
    pickup_time_to: str
    parcels: list[Parcel]
    special_instructions: str
    created_at: str
    submission_token: str
    fingerprint: str
    status: str = State.SUBMITTED
    current_quote_id: str | None = None
    delivery_id: str | None = None
    history: list[StatusEvent] = field(default_factory=list)
    content_fingerprint: str = ""

    @classmethod
    def from_form(cls, form, request_id, customer_id, created_at, service_area, today, fingerprint):
        result = ValidationResult()
        recipient = ContactDetails.from_form(form, "recipient", result.errors)
        pickup = Address.from_form(form, "pickup", result.errors)
        destination = Address.from_form(form, "delivery", result.errors)
        service_area.validate(pickup, "pickup", result.errors)
        service_area.validate(destination, "delivery", result.errors)
        pickup_date = form.get("pickup_date", "")
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", pickup_date) or date.fromisoformat(pickup_date) < today:
                raise ValueError
        except ValueError:
            result.errors["pickup_date"] = "Choose today or a future pickup date."
        start, end = form.get("pickup_time_from", ""), form.get("pickup_time_to", "")
        if bool(start) != bool(end):
            result.errors["pickup_time_to"] = "Enter both ends of the pickup window, or leave both blank."
        if start and end:
            try:
                lower, upper = time.fromisoformat(start), time.fromisoformat(end)
                if (
                    not all(re.fullmatch(r"[0-9]{2}:[0-9]{2}", value) for value in (start, end))
                    or lower.tzinfo
                    or upper.tzinfo
                    or lower >= upper
                ):
                    raise ValueError
            except ValueError:
                result.errors["pickup_time_to"] = "Enter valid times with the latest time after the earliest."
        parcels = Parcel.from_form(form, result.errors)
        instructions = form.get("special_instructions", "").strip()
        if len(instructions) > 500:
            result.errors["special_instructions"] = "Use at most 500 characters."
        result.require_valid()
        item = cls(request_id, customer_id, recipient, pickup, destination, pickup_date, start, end,
                   parcels, instructions, created_at, form.get("submission_token", ""), fingerprint)
        item.history.append(StatusEvent(created_at, None, State.SUBMITTED, "Delivery request recorded."))
        return item

    @classmethod
    def from_dict(cls, row):
        return cls(**{**row, "recipient": ContactDetails(**row["recipient"]),
                      "pickup": Address(**row["pickup"]), "destination": Address(**row["destination"]),
                      "parcels": [Parcel(**p) for p in row["parcels"]],
                      "history": [StatusEvent(**event) for event in row["history"]]})

    def record_quote(self, quote, occurred_at):
        if self.status not in {State.SUBMITTED, State.QUOTED} or self.delivery_id:
            raise ValidationError({"request_id": "Only submitted requests or open quotations can be quoted."}, 409)
        self.current_quote_id = quote.id
        self.transition(State.QUOTED, occurred_at, f"Quotation {quote.id} issued.")

    def record_decision(self, quote, accepted, occurred_at, delivery_id=None):
        quote.require_open(self.current_quote_id)
        if self.status != State.QUOTED or self.delivery_id:
            raise ValidationError({"__all__": "This request is no longer awaiting a quotation decision."}, 409)
        if accepted and not delivery_id:
            raise ValueError("Acceptance requires a delivery identity.")
        quote.status = "accepted" if accepted else "rejected"
        quote.decided_at = occurred_at
        self.delivery_id = delivery_id if accepted else None
        self.transition(State.ACCEPTED if accepted else State.REJECTED, occurred_at,
                        f"Customer {quote.status} quotation {quote.id}." +
                        (f" Delivery {delivery_id} created, awaiting allocation." if accepted else ""))

    def transition(self, status, occurred_at, description):
        self.history.append(StatusEvent(occurred_at, self.status, status, description))
        self.status = status

    def to_dict(self):
        return asdict(self)
