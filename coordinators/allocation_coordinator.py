"""Allocation coordinator: lists eligible staff and records (re)allocation of a Delivery."""
from dataclasses import asdict
from access.access_control import AccessControl
from coordinators.customer_service_coordinator import new_id, timestamp
from data_holders.time_window import TimeWindow
from data_holders.validation_result import ValidationError
from domain.allocation import Allocation
from domain.delivery_staff import DeliveryStaff
from domain.status_event import StatusEvent
from enums.delivery_status import DeliveryStatus
from enums.role import Role

ALLOCATABLE = {DeliveryStatus.AWAITING_ALLOCATION, DeliveryStatus.ALLOCATED}


class AllocationCoordinator:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    def candidates(self, delivery_id, scheduled_pickup, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        records = self.store.snapshot()
        delivery = next((row for row in records["deliveries"] if row["id"] == delivery_id), None)
        if delivery is None:
            raise ValidationError({"__all__": "Delivery not found."}, 404)
        window = TimeWindow.between(scheduled_pickup, delivery["estimated_delivery"])
        allocations = [Allocation(**row) for row in records["allocations"]]
        results = []
        for row in records["staff"]:
            staff = DeliveryStaff.from_dict(row)
            if staff.active:
                eligible, reason = staff.assess(window, allocations, delivery_id)
                if staff.id == delivery["staff_id"]:
                    eligible, reason = False, "Currently allocated to this delivery"
                results.append((staff, eligible, reason))
        return sorted(results, key=lambda item: (not item[1], item[0].name.casefold()))

    def allocate(self, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        errors = {}
        if not form.get("request_id", "").strip():
            errors["request_id"] = "Select an accepted request."
        if not form.get("staff_id", "").strip():
            errors["staff_id"] = "Select a delivery staff member."
        if not form.get("scheduled_pickup", "").strip():
            errors["scheduled_pickup"] = "Enter the scheduled pickup time."
        notes = form.get("allocation_notes", "").strip()
        if len(notes) > 300:
            errors["allocation_notes"] = "Enter notes of at most 300 characters."
        if errors:
            raise ValidationError(errors)
        now = timestamp(self.clock())
        with self.store.transaction() as records:
            delivery = next((row for row in records["deliveries"] if row["request_id"] == form.get("request_id")), None)
            if delivery is None:
                raise ValidationError({"request_id": "Select a request that has an accepted Delivery."}, 404)
            if delivery["status"] not in ALLOCATABLE:
                raise ValidationError(
                    {"request_id": "The parcels have been picked up; it can no longer be reallocated."}, 409
                )
            row = next((row for row in records["staff"] if row["id"] == form.get("staff_id")), None)
            if row is None:
                raise ValidationError({"staff_id": "Select a recorded staff member."}, 404)
            staff = DeliveryStaff.from_dict(row)
            if delivery["staff_id"] == staff.id:
                raise ValidationError({"staff_id": f"The delivery is already allocated to {staff.name}."}, 409)
            try:
                window = TimeWindow.between(form.get("scheduled_pickup", "").strip(), delivery["estimated_delivery"])
            except ValueError:
                raise ValidationError(
                    {"scheduled_pickup": "Enter a valid pickup time before the estimated delivery."}
                ) from None
            allocations = [Allocation(**item) for item in records["allocations"]]
            eligible, reason = staff.assess(window, allocations, delivery["id"])
            if not eligible:
                raise ValidationError({"staff_id": f"{staff.name} cannot take this delivery: {reason}."}, 409)
            reallocation = delivery["status"] == DeliveryStatus.ALLOCATED
            for item in records["allocations"]:
                if item["delivery_id"] == delivery["id"] and item["status"] == "active":
                    item.update(Allocation(**item).replaced(now).to_dict())
            allocation = Allocation(
                new_id("ALC"),
                delivery["id"],
                delivery["request_id"],
                staff.id,
                actor.id,
                now,
                window.start.isoformat(timespec="minutes"),
                window.end.isoformat(timespec="minutes"),
                notes=notes,
            )
            records["allocations"].append(allocation.to_dict())
            delivery.update(status=DeliveryStatus.ALLOCATED.value, allocation_id=allocation.id, staff_id=staff.id)
            request_row = next(
                (item for item in records["delivery_requests"] if item["id"] == delivery["request_id"]), None
            )
            if request_row:
                action = "reallocated" if reallocation else "allocated"
                request_row["history"].append(asdict(StatusEvent(now, request_row["status"], request_row["status"],
                                                                 f"Delivery {action} to {staff.name}.", actor.id)))
        return allocation, staff, reallocation
