"""Deliveries are identified by both delivery ID and originating request ID."""
from domain.delivery import Delivery


class DeliveryRepository:
    def __init__(self, store):
        self.store = store

    def all(self):
        return [Delivery.from_dict(row) for row in self.store.snapshot()["deliveries"]]

    def get(self, delivery_id):
        return next((item for item in self.all() if item.id == delivery_id), None)

    def for_request(self, request_id):
        return next((item for item in self.all() if item.request_id == request_id), None)
