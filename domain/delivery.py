"""An operational delivery created once, from an accepted quotation."""
from dataclasses import asdict, dataclass, fields
from enums.delivery_status import DeliveryStatus


@dataclass(frozen=True)
class Delivery:
    id: str
    request_id: str
    customer_id: str
    quote_id: str
    amount_aud: str
    estimated_pickup: str
    estimated_delivery: str
    created_at: str
    status: str = DeliveryStatus.AWAITING_ALLOCATION
    allocation_id: str | None = None
    staff_id: str | None = None

    @classmethod
    def from_dict(cls, row):
        """Build from a saved record; pickup, payment and proof-of-delivery fields are read separately."""
        known = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in row.items() if key in known})

    @classmethod
    def from_acceptance(cls, delivery_id, delivery_request, quote, created_at):
        return cls(delivery_id, delivery_request.id, delivery_request.customer_id, quote.id,
                   quote.amount_aud, quote.estimated_pickup, quote.estimated_delivery, created_at)

    def to_dict(self):
        return asdict(self)
