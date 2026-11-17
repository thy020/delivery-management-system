"""Validated, serializable delivery statistics for reporting views.

This is a data holder. StatisticsCoordinator remains the source of truth and
calculates fresh figures from JsonStore on each request.
"""
from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class DeliveryStatistics:
    total: int = 0
    completed: int = 0
    in_progress: int = 0
    completion_rate: float = 0.0

    def __post_init__(self) -> None:
        for field in ("total", "completed", "in_progress"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field} must be a non-negative integer")
        if self.completed + self.in_progress > self.total:
            raise ValueError("Completed and in-progress deliveries exceed total")
        expected = round(100 * self.completed / self.total, 1) if self.total else 0.0
        if abs(float(self.completion_rate) - expected) > 0.051:
            raise ValueError("completion_rate must match completed / total")

    @classmethod
    def from_counts(cls, total: int, completed: int, in_progress: int) -> "DeliveryStatistics":
        return cls(total, completed, in_progress,
                   round(100 * completed / total, 1) if total else 0.0)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "DeliveryStatistics":
        return cls(total=value["total"], completed=value["completed"],
                   in_progress=value["in_progress"],
                   completion_rate=value["completion_rate"])

    def to_dict(self) -> dict:
        return {"total": self.total, "completed": self.completed,
                "in_progress": self.in_progress, "completion_rate": self.completion_rate}
