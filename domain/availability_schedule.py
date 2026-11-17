"""Availability schedule: answers whether a staff member is available for a time window."""
from dataclasses import dataclass
from data_holders.availability_period import AvailabilityPeriod


@dataclass(frozen=True)
class AvailabilitySchedule:
    periods: tuple[AvailabilityPeriod, ...] = ()

    @classmethod
    def from_rows(cls, rows):
        return cls(tuple(AvailabilityPeriod(**row) for row in rows))

    def overlapping(self, period):
        return next((item for item in self.periods if item.type == period.type
                     and item.window.overlaps(period.window)), None)

    def is_available(self, window):
        if any(not item.is_available and item.window.overlaps(window) for item in self.periods):
            return False
        return any(item.is_available and item.window.covers(window) for item in self.periods)

    def describe_at(self, window):
        current = next((item for item in self.periods if item.window.overlaps(window)
                        and not item.is_available), None)
        current = current or next((item for item in self.periods if item.window.covers(window)), None)
        upcoming = sorted((item for item in self.periods if item.window.start >= window.end),
                          key=lambda item: item.window.start)
        chosen = current or next(iter(upcoming), None)
        return chosen.describe() if chosen else "No availability recorded"
