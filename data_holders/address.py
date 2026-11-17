"""A postal address, validated independently of geographical serviceability."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Address:
    street: str
    suburb: str
    state: str
    postcode: str

    @classmethod
    def from_form(cls, form, prefix, errors):
        values = {key: form.get(f"{prefix}_{key}", "").strip() for key in ("street", "suburb", "state", "postcode")}
        values["state"] = values["state"].upper()
        for key, limit in (("street", 150), ("suburb", 60)):
            if not 1 <= len(values[key]) <= limit:
                errors[f"{prefix}_{key}"] = f"Enter a {key} of at most {limit} characters."
        if values["state"] not in {"VIC", "NSW", "QLD", "SA", "WA", "TAS", "ACT", "NT"}:
            errors[f"{prefix}_state"] = "Select an Australian state or territory."
        if not re.fullmatch(r"[0-9]{4}", values["postcode"]):
            errors[f"{prefix}_postcode"] = "Enter a four-digit postcode."
        return cls(**values)

    def __str__(self):
        return f"{self.street}, {self.suburb} {self.state} {self.postcode}"
