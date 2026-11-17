"""An office-entered offer. Revisions create new offers, preserving history."""
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
from data_holders.validation_result import ValidationResult, ValidationError


@dataclass
class Quote:
    id: str
    request_id: str
    amount_aud: str
    estimated_pickup: str
    estimated_delivery: str
    notes: str
    created_at: str
    submission_token: str
    status: str = "pending"
    decided_at: str | None = None

    @classmethod
    def from_form(cls, form, quote_id, created_at, now):
        result = ValidationResult()
        amount = Decimal("0")
        try:
            amount = Decimal(form.get("amount_aud", ""))
            if (
                not amount.is_finite()
                or not Decimal("0.01") <= amount <= 100000
                or amount != amount.quantize(Decimal("0.01"))
            ):
                raise ValueError
        except (ValueError, InvalidOperation):
            result.errors["amount_aud"] = "Enter an amount from A$0.01 to A$100,000 with at most two decimal places."
        times = {}
        for key in ("estimated_pickup", "estimated_delivery"):
            try:
                value = datetime.fromisoformat(form.get(key, ""))
                if value.tzinfo is not None or not re.fullmatch(
                    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", form[key]
                ):
                    raise ValueError
                times[key] = value
            except (ValueError, KeyError):
                result.errors[key] = "Enter a valid local date and time."
        if "estimated_pickup" in times and times["estimated_pickup"] < now:
            result.errors["estimated_pickup"] = "Estimated pickup cannot be in the past."
        if len(times) == 2 and times["estimated_delivery"] <= times["estimated_pickup"]:
            result.errors["estimated_delivery"] = "Estimated delivery must be after estimated pickup."
        notes = form.get("quote_notes", "").strip()
        if len(notes) > 300:
            result.errors["quote_notes"] = "Use at most 300 characters."
        result.require_valid()
        return cls(
            quote_id,
            form.get("request_id", ""),
            str(amount.quantize(Decimal("0.01"))),
            times["estimated_pickup"].isoformat(timespec="minutes"),
            times["estimated_delivery"].isoformat(timespec="minutes"),
            notes,
            created_at,
            form.get("submission_token", ""),
        )

    def require_open(self, current_quote_id):
        if self.id != current_quote_id or self.status != "pending":
            raise ValidationError({"__all__": "Only the current open quotation can receive a decision."}, 409)

    def to_dict(self):
        return asdict(self)
