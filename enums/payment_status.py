"""Payment states persisted in deliveries.json."""
from enum import Enum


class PaymentStatus(str, Enum):
    UNPAID = "unpaid"
    PAID = "paid"

    @classmethod
    def parse(cls, value):
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except ValueError as exc:
            raise ValueError("Payment status must be 'unpaid' or 'paid'.") from exc
