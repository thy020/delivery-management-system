"""Issue/revise quotes and commit decisions together with delivery creation."""
from data_holders.validation_result import ValidationError
from datetime import datetime
from decimal import Decimal, InvalidOperation
from dataclasses import replace
from domain.delivery import Delivery
from domain.delivery_request import DeliveryRequest
from domain.quote import Quote
from coordinators.customer_service_coordinator import new_id, timestamp
from access.access_control import AccessControl
from enums.role import Role


class QuotationCoordinator:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    @staticmethod
    def _same_offer(quote, form):
        try:
            amount = Decimal(form.get("amount_aud", ""))
            if not amount.is_finite():
                return False
            pickup = datetime.fromisoformat(form.get("estimated_pickup", "")).isoformat(timespec="minutes")
            destination = datetime.fromisoformat(form.get("estimated_delivery", "")).isoformat(timespec="minutes")
        except (ValueError, InvalidOperation):
            return False
        return (
            quote.request_id,
            Decimal(quote.amount_aud),
            quote.estimated_pickup,
            quote.estimated_delivery,
            quote.notes,
        ) == (form.get("request_id", ""), amount, pickup, destination, form.get("quote_notes", "").strip())

    def issue(self, form, actor=None):
        AccessControl.require_role(actor, Role.OFFICE)
        token = form.get("submission_token", "")
        if not 16 <= len(token) <= 128:
            raise ValidationError({"__all__": "Reopen the quotation form before submitting."})
        now = self.clock()
        with self.store.transaction() as records:
            for previous in records["quotes"]:
                if previous["submission_token"] == token:
                    quote = Quote(**previous)
                    if not self._same_offer(quote, form):
                        raise ValidationError(
                            {"__all__": "This quotation submission was already used. Reopen the quotation form."}, 409
                        )
                    return quote, False
            row = next((row for row in records["delivery_requests"] if row["id"] == form.get("request_id")), None)
            if row is None:
                raise ValidationError({"request_id": "Select a recorded delivery request."}, 404)
            item = DeliveryRequest.from_dict(row)
            quote = Quote.from_form(form, new_id("QUO"), timestamp(now), now.replace(tzinfo=None))
            if quote.estimated_pickup[:10] < item.pickup_date:
                raise ValidationError(
                    {"estimated_pickup": "Estimated pickup cannot precede the requested pickup date."}
                )
            old = next((old for old in records["quotes"] if old["id"] == item.current_quote_id), None)
            if (
                old
                and old["status"] == "pending"
                and self._same_offer(Quote(**old), {**form, "amount_aud": quote.amount_aud})
            ):
                return Quote(**old), False
            item.record_quote(quote, timestamp(now))
            item.history[-1] = replace(item.history[-1], actor=actor.id)
            if old and old["status"] == "pending":
                old["status"] = "superseded"
            records["quotes"].append(quote.to_dict())
            row.update(item.to_dict())
        return quote, True

    def decide(self, quote_id, accepted, actor=None):
        AccessControl.require_role(actor, Role.OFFICE, Role.CUSTOMER)
        with self.store.transaction() as records:
            quote_row = next((row for row in records["quotes"] if row["id"] == quote_id), None)
            if quote_row is None:
                raise ValidationError({"__all__": "Quotation not found."}, 404)
            quote = Quote(**quote_row)
            row = next((row for row in records["delivery_requests"] if row["id"] == quote.request_id), None)
            if row is None:
                raise ValidationError({"__all__": "The quotation's request no longer exists."}, 409)
            AccessControl.require_request(actor, row)
            item = DeliveryRequest.from_dict(row)
            expected = "accepted" if accepted else "rejected"
            # Replayed identical decisions succeed without appending history or
            # creating another delivery. Opposite/stale decisions are conflicts.
            if quote.status == expected and item.status == expected and item.current_quote_id == quote.id:
                delivery = next((entry for entry in records["deliveries"] if entry["request_id"] == item.id), None)
                if accepted and (delivery is None or delivery["id"] != item.delivery_id):
                    raise ValidationError(
                        {"__all__": "Delivery records are inconsistent; ask the office to review this request."}, 409
                    )
                return item, False
            quote.require_open(item.current_quote_id)
            if any(entry["request_id"] == item.id for entry in records["deliveries"]):
                raise ValidationError({"__all__": "A delivery already exists for this request."}, 409)
            occurred_at = timestamp(self.clock())
            delivery_id = new_id("DEL") if accepted else None
            item.record_decision(quote, accepted, occurred_at, delivery_id)
            item.history[-1] = replace(item.history[-1], actor=actor.id)
            if accepted:
                records["deliveries"].append(Delivery.from_acceptance(delivery_id, item, quote, occurred_at).to_dict())
            quote_row.update(quote.to_dict())
            row.update(item.to_dict())
        return item, True
