"""Proof-of-delivery value object matching fulfilment_coordinator.py."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ProofOfDelivery:
    received_by: str
    notes: str
    recipient_confirmed: bool
    recorded_at: str

    def __post_init__(self):
        name = self.received_by.strip()
        if not 2 <= len(name) <= 100:
            raise ValueError("Recipient name must be 2–100 characters.")
        if len(self.notes) > 300:
            raise ValueError("Delivery notes must be 300 characters or fewer.")
        if self.recipient_confirmed is not True:
            raise ValueError("Recipient handover must be confirmed.")
        try:
            datetime.fromisoformat(self.recorded_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise ValueError("Valid confirmation timestamp is required.") from exc
        object.__setattr__(self, "received_by", name)

    def to_dict(self):
        return {
            "received_by": self.received_by,
            "notes": self.notes,
            "recipient_confirmed": self.recipient_confirmed,
            "recorded_at": self.recorded_at,
        }

    @classmethod
    def from_dict(cls, value):
        return cls(
            received_by=value["received_by"],
            notes=value.get("notes", ""),
            recipient_confirmed=value.get("recipient_confirmed", False),
            recorded_at=value["recorded_at"],
        )
