"""Allocation status values stored with each allocation record."""
from enum import StrEnum


class AllocationStatus(StrEnum):
    ACTIVE = "active"
    REPLACED = "replaced"
    COMPLETED = "completed"
