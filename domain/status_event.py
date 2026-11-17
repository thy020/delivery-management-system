"""Append-only history of a recorded workflow event."""
from dataclasses import dataclass


@dataclass(frozen=True)
class StatusEvent:
    occurred_at: str
    from_status: str | None
    to_status: str
    description: str
    actor: str = "local_office_workflow"
