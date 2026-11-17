"""Delivery fulfilment states, independent of the originating request."""
from enum import StrEnum


class DeliveryStatus(StrEnum):
    AWAITING_ALLOCATION = "awaiting_allocation"
    ALLOCATED = "allocated"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
