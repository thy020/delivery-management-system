"""Payment audit record matching Main v4 fulfilment payment fields.

This is a data holder only. Creating an instance does not persist an audit log.
The FulfilmentCoordinator must explicitly save audit entries if required.
Never store card numbers, CVV or other sensitive card credentials here.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
import re


@dataclass(frozen=True)
class PaymentAuditEntry:
    delivery_id: str
    amount_aud: str
    method: str
    reference: str
    recorded_at: str
    recorded_by: str = ""

    def __post_init__(self) -> None:
        if not self.delivery_id.strip():
            raise ValueError("Delivery ID is required")
        try:
            amount = Decimal(str(self.amount_aud))
        except (InvalidOperation, TypeError) as exc:
            raise ValueError("Invalid payment amount") from exc
        if not amount.is_finite() or amount <= 0:
            raise ValueError("Payment amount must be positive")
        if self.method not in {"cash", "card"}:
            raise ValueError("Payment method must be cash or card")
        if len(self.reference) > 40:
            raise ValueError("Payment reference must be at most 40 characters")
        if self.method == "card" and not self.reference.strip():
            raise ValueError("Card payments require a transaction reference")
        if re.search(r"(?:\d[ -]?){13,19}", self.reference):
            raise ValueError("Do not store payment card numbers")
        try:
            datetime.fromisoformat(self.recorded_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise ValueError("recorded_at must be an ISO datetime") from exc

    @classmethod
    def from_delivery(cls, delivery: Mapping[str, Any], recorded_by: str = "") -> "PaymentAuditEntry":
        if delivery.get("payment_status") != "paid":
            raise ValueError("Cannot create payment audit entry for an unpaid delivery")
        return cls(delivery_id=delivery["id"],
                   amount_aud=str(delivery["payment_amount_aud"]),
                   method=delivery["payment_method"],
                   reference=delivery.get("payment_reference", ""),
                   recorded_at=delivery["paid_at"], recorded_by=recorded_by)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PaymentAuditEntry":
        return cls(delivery_id=value["delivery_id"],
                   amount_aud=str(value["amount_aud"]),
                   method=value["method"], reference=value.get("reference", ""),
                   recorded_at=value["recorded_at"],
                   recorded_by=value.get("recorded_by", ""))

    def to_dict(self) -> dict:
        return {"delivery_id": self.delivery_id, "amount_aud": self.amount_aud,
                "method": self.method, "reference": self.reference,
                "recorded_at": self.recorded_at, "recorded_by": self.recorded_by}
