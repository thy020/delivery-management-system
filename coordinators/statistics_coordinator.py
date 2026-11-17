"""Live statistics derived from the current persisted delivery and staff records.

Period filters use delivery creation time in Australia/Melbourne, while completion
uses the delivery's *current* status. No separate statistics cache is maintained.
"""
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from access.access_control import AccessControl
from data_holders.validation_result import ValidationError
from enums.role import Role

MELBOURNE = ZoneInfo("Australia/Melbourne")
IN_PROGRESS = {"allocated", "picked_up", "in_transit"}


class StatisticsCoordinator:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    def report(self, values, actor):
        AccessControl.require_role(actor, Role.OWNER, Role.OFFICE)
        period = values.get("period") or "all"
        if period not in {"all", "day", "week", "month", "year", "ytd"}:
            raise ValidationError({"__all__": "Choose a valid reporting period."})
        try:
            reference = date.fromisoformat(values.get("reference_date") or self.clock().date().isoformat())
        except (ValueError, TypeError):
            raise ValidationError({"__all__": "Choose a valid reference date."})

        start = end = None
        if period == "day":
            start = end = reference
        elif period == "week":
            start = reference - timedelta(days=reference.weekday())
            end = start + timedelta(days=6)
        elif period == "month":
            start = reference.replace(day=1)
            next_month = (start.replace(year=start.year + 1, month=1) if start.month == 12
                          else start.replace(month=start.month + 1))
            end = next_month - timedelta(days=1)
        elif period in {"year", "ytd"}:
            start = date(reference.year, 1, 1)
            end = date(reference.year, 12, 31) if period == "year" else reference

        # Read fresh data on EVERY request, including automatic refreshes.
        records = self.store.snapshot()
        members = {row["id"]: row for row in records["staff"]}
        selected = (values.get("staff_id") or "").strip()
        # Include historic staff IDs even when a staff record has been removed.
        staff_ids = set(members) | {r.get("staff_id") for r in records["deliveries"] if r.get("staff_id")}
        if selected and selected not in staff_ids:
            raise ValidationError({"__all__": "Choose an existing staff member."})

        def created_on(row):
            try:
                timestamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=MELBOURNE)
                return timestamp.astimezone(MELBOURNE).date()
            except (KeyError, TypeError, ValueError, OverflowError):
                return None

        deliveries = [row for row in records["deliveries"]
                      if (start is None or (created_on(row) is not None and start <= created_on(row) <= end))
                      and (not selected or row.get("staff_id") == selected)]

        def metrics(rows):
            total = len(rows)
            completed = sum(row.get("status") == "delivered" for row in rows)
            in_progress = sum(row.get("status") in IN_PROGRESS for row in rows)
            return {"total": total, "completed": completed, "in_progress": in_progress,
                    "completion_rate": round(100 * completed / total, 1) if total else 0.0}

        counts = Counter(row.get("status") or "unknown" for row in deliveries)
        per_staff = []
        for staff_id in sorted(staff_ids, key=lambda sid: (members.get(sid, {}).get("name", sid).casefold(), sid)):
            if selected and selected != staff_id:
                continue
            member = members.get(staff_id, {})
            numbers = metrics([row for row in deliveries if row.get("staff_id") == staff_id])
            per_staff.append({"staff_id": staff_id, "name": member.get("name", f"Former staff ({staff_id})"),
                              "assigned": numbers["total"], "completed": numbers["completed"],
                              "in_progress": numbers["in_progress"], "completion_rate": numbers["completion_rate"]})

        options = [
            (sid, members.get(sid, {}).get("name", f"Former staff ({sid})") + f" ({sid})")
            for sid in sorted(staff_ids, key=lambda sid: (members.get(sid, {}).get("name", sid).casefold(), sid))
        ]
        return {
            "filters": {"period": period, "reference_date": reference.isoformat(), "staff_id": selected},
            "period_label": "All time" if period == "all" else f"{start:%d %b %Y} – {end:%d %b %Y}",
            "stats": metrics(deliveries),
            "status_breakdown": [{"label": status.replace("_", " ").title(), "count": count,
                                  "percent": round(100 * count / len(deliveries), 1)}
                                 for status, count in sorted(counts.items())],
            "per_staff": per_staff,
            "staff_options": options,
            "unassigned": sum(not row.get("staff_id") for row in deliveries),
            "generated_at": self.clock().strftime("%d %b %Y %H:%M:%S"),
        }
