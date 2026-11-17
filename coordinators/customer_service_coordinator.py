"""Coordinate customer identification and validated request intake atomically."""
from datetime import timezone
from dataclasses import replace
from decimal import Decimal, InvalidOperation
import hashlib
import json
from uuid import uuid4
from data_holders.validation_result import ValidationError
from data_holders.contact_details import normalise_phone
from domain.customer import Customer
from domain.delivery_request import DeliveryRequest
from domain.status_event import StatusEvent
from repositories.customer_repository import CustomerRepository
from access.access_control import AccessControl
from enums.role import Role


def new_id(prefix):
    return prefix + "-" + uuid4().hex


def timestamp(now):
    return now.astimezone(timezone.utc).isoformat(timespec="seconds")


REQUEST_FIELDS = (
    "customer_id",
    "customer_name",
    "customer_phone",
    "customer_email",
    "recipient_name",
    "recipient_phone",
    "pickup_street",
    "pickup_suburb",
    "pickup_state",
    "pickup_postcode",
    "pickup_date",
    "pickup_time_from",
    "pickup_time_to",
    "delivery_street",
    "delivery_suburb",
    "delivery_state",
    "delivery_postcode",
    "parcel_description",
    "parcel_count",
    "parcel_weight_kg",
    "special_instructions",
)


def fingerprint(form):
    values = {key: " ".join(form.get(key, "").split()).casefold() for key in REQUEST_FIELDS}
    if values["customer_id"]:
        for key in ("customer_name", "customer_phone", "customer_email"):
            values.pop(key)
    for key in ("customer_phone", "recipient_phone"):
        if key in values:
            values[key] = normalise_phone(values[key])
    for key in ("parcel_count", "parcel_weight_kg"):
        try:
            number = Decimal(values[key])
            if number.is_finite():
                values[key] = str(number.normalize())
        except InvalidOperation:
            pass
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


class CustomerServiceCoordinator:
    def __init__(self, store, service_area, clock):
        self.store, self.service_area, self.clock = store, service_area, clock

    def create_customer(self, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        customer = Customer.from_form(form, new_id("CUS"), timestamp(self.clock()))
        with self.store.transaction() as records:
            duplicate = CustomerRepository.duplicate(records["customers"], customer)
            if duplicate:
                raise ValidationError(
                    {
                        "__all__": f"A customer with these contact details already exists: "
                        f"{duplicate['name']} ({duplicate['id']}). Select that customer instead."
                    },
                    409,
                )
            records["customers"].append(customer.to_dict())
        return customer

    def _prepare(self, form, records, request_id, actor):
        now = self.clock()
        created_at = timestamp(now)
        customer_id = form.get("customer_id", "").strip()
        if actor.selected_role == Role.CUSTOMER:
            AccessControl.require_customer(actor, customer_id)
        errors = {}
        new_customer = None
        if customer_id:
            customer = next((row for row in records["customers"] if row["id"] == customer_id), None)
            if customer is None:
                errors["customer_id"] = "Select an existing customer or create a new one."
        else:
            try:
                new_customer = Customer.from_form(form, new_id("CUS"), created_at)
                duplicate = CustomerRepository.duplicate(records["customers"], new_customer)
                if duplicate:
                    errors["customer_id"] = (
                        f"Customer {duplicate['name']} ({duplicate['id']}) already has these contact details. "
                        "Search and select that record."
                    )
                customer_id = new_customer.id
            except ValidationError as exc:
                errors.update(exc.errors)
        item = None
        try:
            item = DeliveryRequest.from_form(form, request_id, customer_id, created_at,
                                             self.service_area, now.date(), fingerprint(form))
        except ValidationError as exc:
            errors.update(exc.errors)
        if errors:
            raise ValidationError(errors)
        item.content_fingerprint = fingerprint({**form, "customer_id": customer_id})
        item.history[-1] = replace(item.history[-1], actor=actor.id)
        return item, new_customer

    def create_request(self, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE, Role.CUSTOMER)
        if actor.selected_role == Role.CUSTOMER:
            AccessControl.require_customer(actor, form.get("customer_id", ""))
        token = form.get("submission_token", "")
        if not 16 <= len(token) <= 128:
            raise ValidationError({"__all__": "Reopen the request form before submitting."})
        digest = fingerprint(form)
        with self.store.transaction() as records:
            for row in records["delivery_requests"]:
                if row["submission_token"] == token:
                    AccessControl.require_request(actor, row)
                    if row["fingerprint"] != digest:
                        raise ValidationError(
                            {"__all__": "This submission has already been used. Open a new request form."}, 409
                        )
                    return DeliveryRequest.from_dict(row), False
                if row["fingerprint"] == digest:
                    AccessControl.require_request(actor, row)
                    return DeliveryRequest.from_dict(row), False
            item, customer = self._prepare(form, records, new_id("REQ"), actor)
            duplicate = next(
                (
                    row
                    for row in records["delivery_requests"]
                    if row.get("content_fingerprint") == item.content_fingerprint
                ),
                None,
            )
            if duplicate:
                return DeliveryRequest.from_dict(duplicate), False
            if customer:
                records["customers"].append(customer.to_dict())
            records["delivery_requests"].append(item.to_dict())
        return item, True

    def update_request(self, request_id, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE, Role.CUSTOMER)
        with self.store.transaction() as records:
            row = next((row for row in records["delivery_requests"] if row["id"] == request_id), None)
            if row is None:
                raise ValidationError({"__all__": "Request not found."}, 404)
            AccessControl.require_request(actor, row)
            if row["status"] != "submitted":
                raise ValidationError({"__all__": "Only a submitted, unquoted request can be edited."}, 409)
            item, customer = self._prepare(form, records, request_id, actor)
            if any(
                other["id"] != request_id and other.get("content_fingerprint") == item.content_fingerprint
                for other in records["delivery_requests"]
            ):
                raise ValidationError({"__all__": "An identical request already exists."}, 409)
            item.created_at, item.submission_token = row["created_at"], row["submission_token"]
            item.history = [StatusEvent(**event) for event in row["history"]]
            item.history.append(
                StatusEvent(timestamp(self.clock()), "submitted", "submitted", "Request details corrected.", actor.id)
            )
            if customer:
                records["customers"].append(customer.to_dict())
            row.clear()
            row.update(item.to_dict())
        return item

    def cancel_request(self, request_id, actor=None):
        AccessControl.require_role(actor, Role.OFFICE, Role.CUSTOMER)
        with self.store.transaction() as records:
            row = next((row for row in records["delivery_requests"] if row["id"] == request_id), None)
            if row is None:
                raise ValidationError({"__all__": "Request not found."}, 404)
            AccessControl.require_request(actor, row)
            item = DeliveryRequest.from_dict(row)
            if item.status == "cancelled":
                return
            if item.status not in {"submitted", "quoted"} or item.delivery_id:
                raise ValidationError({"__all__": "This request can no longer be cancelled."}, 409)
            for quote in records["quotes"]:
                if quote["id"] == item.current_quote_id and quote["status"] == "pending":
                    quote["status"] = "cancelled"
            item.transition("cancelled", timestamp(self.clock()), "Request cancelled; records retained.")
            item.history[-1] = replace(item.history[-1], actor=actor.id)
            row.update(item.to_dict())
