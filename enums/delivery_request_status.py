"""Request states used by the intake and quotation workflow."""
from enum import StrEnum


class DeliveryRequestStatus(StrEnum):
    SUBMITTED = "submitted"
    QUOTED = "quoted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
