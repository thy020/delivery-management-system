"""Allocation: the assignment of one Delivery to one staff member for a pickup window."""
from dataclasses import asdict, dataclass, replace
from data_holders.time_window import TimeWindow
from enums.allocation_status import AllocationStatus


@dataclass(frozen=True)
class Allocation:
    id: str
    delivery_id: str
    request_id: str
    staff_id: str
    allocated_by: str
    allocated_at: str
    scheduled_pickup: str
    scheduled_delivery: str
    status: str = AllocationStatus.ACTIVE
    notes: str = ""
    ended_at: str | None = None

    @property
    def is_active(self):
        return self.status == AllocationStatus.ACTIVE

    @property
    def window(self):
        return TimeWindow.between(self.scheduled_pickup, self.scheduled_delivery)

    def conflicts_with(self, window):
        return self.is_active and self.window.overlaps(window)

    def replaced(self, ended_at):
        return replace(self, status=AllocationStatus.REPLACED, ended_at=ended_at)

    def completed(self, ended_at):
        return replace(self, status=AllocationStatus.COMPLETED, ended_at=ended_at)

    def to_dict(self):
        return asdict(self)
