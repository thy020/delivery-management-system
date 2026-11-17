"""Request aggregates and their retained quotation records."""
from domain.delivery_request import DeliveryRequest
from domain.quote import Quote


class RequestRepository:
    def __init__(self, store):
        self.store = store

    def all(self):
        return [DeliveryRequest.from_dict(row) for row in self.store.snapshot()["delivery_requests"]]

    def get(self, request_id):
        return next((item for item in self.all() if item.id == request_id), None)

    def quotes(self, request_id=None):
        return [Quote(**row) for row in self.store.snapshot()["quotes"]
                if request_id is None or row["request_id"] == request_id]
