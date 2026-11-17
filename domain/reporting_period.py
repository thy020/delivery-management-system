"""Reporting period rules matching StatisticsCoordinator.report filters."""
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class ReportingPeriod:
    period: str = "all"
    reference_date: date | None = None

    def __post_init__(self):
        if self.period not in {"all", "day", "week", "month", "year", "ytd"}:
            raise ValueError("Invalid reporting period.")
        if self.reference_date is not None and not isinstance(self.reference_date, date):
            raise ValueError("Reference date must be a date.")

    @classmethod
    def from_filters(cls, values, today=None):
        raw = values.get("reference_date") or None
        try:
            reference = date.fromisoformat(raw) if raw else (today or date.today())
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid reference date.") from exc
        return cls(period=values.get("period") or "all", reference_date=reference)

    def bounds(self):
        ref = self.reference_date or date.today()
        if self.period == "all":
            return None, None
        if self.period == "day":
            return ref, ref
        if self.period == "week":
            start = ref - timedelta(days=ref.weekday())
            return start, start + timedelta(days=6)
        if self.period == "month":
            start = ref.replace(day=1)
            next_month = (start.replace(year=start.year + 1, month=1)
                          if start.month == 12 else start.replace(month=start.month + 1))
            return start, next_month - timedelta(days=1)
        start = date(ref.year, 1, 1)
        return start, (ref if self.period == "ytd" else date(ref.year, 12, 31))

    def contains(self, value):
        start, end = self.bounds()
        if start is None:
            return True
        if value is None:
            return False
        day = value.date() if hasattr(value, "date") else value
        return start <= day <= end
