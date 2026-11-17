"""Each physical parcel has an identity; the entry form describes the batch."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import uuid4


@dataclass(frozen=True)
class Parcel:
    id: str
    description: str
    weight_kg: str | None = None

    @classmethod
    def from_form(cls, form, errors):
        description = form.get("parcel_description", "").strip()
        if not 3 <= len(description) <= 200:
            errors["parcel_description"] = "Describe the parcels in 3–200 characters."
        try:
            count = int(form.get("parcel_count", ""))
            if not 1 <= count <= 50:
                raise ValueError
        except ValueError:
            errors["parcel_count"] = "Enter a whole number of parcels between 1 and 50."
            count = 1
        weight = None
        if form.get("parcel_weight_kg", "").strip():
            try:
                total = Decimal(form["parcel_weight_kg"])
                if not total.is_finite() or not Decimal("0.1") <= total <= 1000:
                    raise ValueError
                weight = str(total / count)
            except (InvalidOperation, ValueError):
                errors["parcel_weight_kg"] = "Enter a total weight between 0.1 and 1000 kg."
        return [cls("PAR-" + uuid4().hex, description, weight) for _ in range(count)]
