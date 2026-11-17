"""Roles assigned by the office, never accepted from the login form."""
from enum import StrEnum


class Role(StrEnum):
    CUSTOMER = "customer"
    OFFICE = "office_staff"
    DELIVERY = "delivery_staff"
    OWNER = "business_owner"

    @property
    def label(self):
        return {self.CUSTOMER: "Customer", self.OFFICE: "Office staff",
                self.DELIVERY: "Delivery staff", self.OWNER: "Business owner"}[self]

    @property
    def landing(self):
        return {self.CUSTOMER: "/requests", self.OFFICE: "/customers",
                self.DELIVERY: "/assigned-deliveries", self.OWNER: "/"}[self]
