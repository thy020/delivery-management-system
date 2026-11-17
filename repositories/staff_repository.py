"""Staff repository: read-only queries over saved delivery staff and allocations."""
from data_holders.contact_details import normalise_phone
from domain.allocation import Allocation
from domain.delivery_staff import DeliveryStaff


class StaffRepository:
    def __init__(self, store):
        self.store = store

    def all(self):
        rows = [DeliveryStaff.from_dict(row) for row in self.store.snapshot()["staff"]]
        return sorted(rows, key=lambda item: (not item.active, item.name.casefold()))

    def active(self):
        return [item for item in self.all() if item.active]

    def get(self, staff_id):
        return next((item for item in self.all() if item.id == staff_id), None)

    def search(self, query="", status=""):
        query = query.strip().casefold()
        return [item for item in self.all() if (not query or query in f"{item.id} {item.name}".casefold())
                and (not status or item.employment_status == status)]

    def allocations(self):
        return [Allocation(**row) for row in self.store.snapshot()["allocations"]]

    @staticmethod
    def duplicate(records, staff):
        return next((row for row in records if row["id"] != staff.id and row.get("employment_status") == "active"
                     and (normalise_phone(row.get("phone", "")) == normalise_phone(staff.phone)
                          or (staff.email and row.get("email", "").casefold() == staff.email.casefold()))), None)
