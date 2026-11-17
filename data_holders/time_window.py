"""Time window: a start/end pair in Melbourne local time, used for pickups and availability."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

BUSINESS_ZONE = ZoneInfo("Australia/Melbourne")


def parse_moment(value):
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return moment.astimezone(BUSINESS_ZONE).replace(tzinfo=None) if moment.tzinfo else moment


@dataclass(frozen=True)
class TimeWindow:
    start: datetime
    end: datetime

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError("The end of a time window must be after its start.")

    @classmethod
    def between(cls, start, end):
        return cls(parse_moment(start), parse_moment(end))

    def overlaps(self, other):
        return self.start < other.end and other.start < self.end

    def covers(self, other):
        return self.start <= other.start and other.end <= self.end

    def __str__(self):
        if self.start.date() == self.end.date():
            return f"{self.start:%a %d %b %Y}, {self.start:%H:%M}–{self.end:%H:%M}"
        return f"{self.start:%d %b %Y %H:%M} to {self.end:%d %b %Y %H:%M}"
