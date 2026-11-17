"""Value object for the payment fields stored on a delivery record."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from datetime import datetime
import re

from enums.payment_status import PaymentStatus


@dataclass(frozen=True)
class Payment:
    amount_aud: Decimal
    method: str
    reference: str
    paid_at: str
    status: PaymentStatus = PaymentStatus.PAID

    def __post_init__(self):
        try:
            amount = Decimal(str(self.amount_aud))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("Enter a valid payment amount.") from exc
        if not amount.is_finite() or amount <= 0:
            raise ValueError("Payment amount must be positive.")
        object.__setattr__(self, "amount_aud", amount)
        if self.method not in {"cash", "card"}:
            raise ValueError("Payment method must be cash or card.")
        if self.method == "card" and not self.reference.strip():
            raise ValueError("Card payments require an EFTPOS reference.")
        if len(self.reference) > 40 or re.search(r'(?:\d[ -]?){13,19}', self.reference):
            raise ValueError("Invalid payment reference; never store card numbers.")
        if not self.paid_at:
            raise ValueError("Payment timestamp is required.")
        try:
            datetime.fromisoformat(self.paid_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Invalid payment timestamp.") from exc
        if PaymentStatus.parse(self.status) != PaymentStatus.PAID:
            raise ValueError("A recorded payment must have paid status.")

    def to_delivery_fields(self):
        return {
            "payment_status": PaymentStatus.PAID.value,
            "payment_amount_aud": str(self.amount_aud),
            "payment_method": self.method,
            "payment_reference": self.reference,
            "paid_at": self.paid_at,
        }

    @classmethod
    def from_delivery(cls, delivery):
        if PaymentStatus.parse(delivery.get("payment_status", "unpaid")) != PaymentStatus.PAID:
            raise ValueError("Delivery has not been paid.")
        return cls(
            amount_aud=delivery["payment_amount_aud"],
            method=delivery["payment_method"],
            reference=delivery.get("payment_reference", ""),
            paid_at=delivery["paid_at"],
        )
