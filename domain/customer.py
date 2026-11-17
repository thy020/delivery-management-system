"""Persistent customer identity, separate from authentication."""
from dataclasses import asdict, dataclass
from data_holders.contact_details import ContactDetails
from data_holders.validation_result import ValidationResult


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    phone: str
    email: str
    created_at: str

    @classmethod
    def from_form(cls, form, customer_id, created_at):
        result = ValidationResult()
        contact = ContactDetails.from_form(form, "customer", result.errors)
        result.require_valid()
        return cls(customer_id, contact.name, contact.phone, contact.email, created_at)

    def to_dict(self):
        return asdict(self)
