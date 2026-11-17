"""Customer lookup and duplicate detection over persistent records."""
from data_holders.contact_details import normalise_phone
from domain.customer import Customer


class CustomerRepository:
    def __init__(self, store):
        self.store = store

    def all(self):
        return [Customer(**row) for row in self.store.snapshot()["customers"]]

    def search(self, query=""):
        query = query.strip().casefold()
        digits = normalise_phone(query)
        return [item for item in self.all() if not query or
                query in " ".join((item.id, item.name, item.email, item.phone)).casefold() or
                (digits and digits in normalise_phone(item.phone))]

    def get(self, customer_id):
        return next((item for item in self.all() if item.id == customer_id), None)

    @staticmethod
    def duplicate(records, customer):
        # Similar names alone never merge two people. Shared contacts require
        # explicit selection by the office user instead of silently overwriting.
        return next((row for row in records if normalise_phone(row["phone"]) == normalise_phone(customer.phone)
                     or (customer.email and row["email"].casefold() == customer.email.casefold())), None)
