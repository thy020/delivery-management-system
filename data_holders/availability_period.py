"""Availability period: one available/unavailable block in a staff member's schedule."""
from dataclasses import asdict, dataclass
from data_holders.time_window import TimeWindow, parse_moment

AVAILABLE = "available"
UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class AvailabilityPeriod:
    id: str
    type: str
    start: str
    end: str
    reason: str = ""

    @classmethod
    def from_form(cls, form, period_id, today, errors):
        kind = form.get("availability_type", "").strip()
        start = form.get("period_start", "").strip()
        end = form.get("period_end", "").strip()
        reason = form.get("availability_reason", "").strip()
        if kind not in {AVAILABLE, UNAVAILABLE}:
            errors["availability_type"] = "Choose available or unavailable."
        moments = {}
        for key, value in (("period_start", start), ("period_end", end)):
            try:
                moments[key] = parse_moment(value)
            except ValueError:
                errors[key] = "Enter a valid date and time."
        if len(moments) == 2 and moments["period_end"] <= moments["period_start"]:
            errors["period_end"] = "The end must be after the start."
        if "period_start" in moments and moments["period_start"].date() < today:
            errors["period_start"] = "Availability cannot be recorded for past dates."
        if len(reason) > 120:
            errors["availability_reason"] = "Enter a reason of at most 120 characters."
        return cls(period_id, kind, start, end, reason)

    @property
    def is_available(self):
        return self.type == AVAILABLE

    @property
    def window(self):
        return TimeWindow.between(self.start, self.end)

    def describe(self):
        kind = "Available" if self.is_available else "Unavailable"
        detail = f" ({self.reason})" if self.reason else ""
        return f"{kind}: {self.window}{detail}"

    def to_dict(self):
        return asdict(self)
