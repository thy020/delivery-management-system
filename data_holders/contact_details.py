"""Contact information; a customer record does not require a user account."""
from dataclasses import dataclass
import re


def normalise_phone(value):
    digits = re.sub(r"\D", "", value)
    return "0" + digits[2:] if digits.startswith("61") else digits


@dataclass(frozen=True)
class ContactDetails:
    name: str
    phone: str
    email: str = ""

    @classmethod
    def from_form(cls, form, prefix, errors):
        name = form.get(f"{prefix}_name", "").strip()
        phone = form.get(f"{prefix}_phone", "").strip()
        email = form.get(f"{prefix}_email", "").strip().lower()
        if not 2 <= len(name) <= 100:
            errors[f"{prefix}_name"] = "Enter a name between 2 and 100 characters."
        if not re.fullmatch(r"\+?[0-9 ]{8,20}", phone) or not 8 <= len(normalise_phone(phone)) <= 15:
            errors[f"{prefix}_phone"] = "Enter a valid phone number (8–15 digits)."
        if email and (len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
            errors[f"{prefix}_email"] = "Enter a valid email address."
        return cls(name, phone, email)
