"""Fulfilment operations stored atomically alongside deliveries."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
from data_holders.validation_result import ValidationError
from enums.role import Role


class FulfilmentCoordinator:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    def _check_actor(self, actor, delivery):
        if actor.selected_role not in {Role.OFFICE, Role.DELIVERY}:
            raise ValidationError({'__all__': 'Not permitted to update fulfilment.'}, 403)
        if actor.selected_role == Role.DELIVERY and delivery.get('staff_id') != actor.delivery_staff_id:
            raise ValidationError({'__all__': 'This delivery is not assigned to you.'}, 403)

    def _timestamp(self, value, field):
        try:
            dt = datetime.fromisoformat(value)
            if not value or dt.tzinfo is not None or dt > self.clock().replace(tzinfo=None):
                raise ValueError
            return dt.isoformat(timespec='minutes')
        except (ValueError, TypeError):
            raise ValidationError({field: 'Enter a valid date/time that is not in the future.'})

    def update(self, delivery_id, action, form, actor):
        with self.store.transaction() as records:
            row = next((d for d in records['deliveries'] if d['id'] == delivery_id), None)
            if row is None:
                raise ValidationError({'__all__': 'Delivery not found.'}, 404)
            self._check_actor(actor, row)
            now = self.clock().isoformat()
            events = row.setdefault('fulfilment_events', [])
            if action == 'pickup':
                if row['status'] != 'allocated':
                    raise ValidationError({'pickup': 'Only allocated deliveries can be picked up.'}, 409)
                try:
                    count = int(form.get('parcels_collected', ''))
                    request_row = next(r for r in records['delivery_requests'] if r['id'] == row['request_id'])
                    expected = len(request_row['parcels'])
                    if count != expected:
                        raise ValueError
                except (ValueError, StopIteration):
                    raise ValidationError({'parcels_collected': 'Parcel count must match the delivery request.'})
                picked_at = self._timestamp(form.get('picked_up_at'), 'picked_up_at')
                row.update(status='picked_up', picked_up_at=picked_at, parcels_collected=count)
                events.append({'label': 'Picked up', 'timestamp': now})
            elif action == 'payment':
                if row['status'] not in {'picked_up', 'in_transit'} or row.get('payment_status') == 'paid':
                    raise ValidationError({'payment': 'Payment cannot be recorded in the current state.'}, 409)
                try:
                    amount = Decimal(str(form.get('payment_amount_aud', '')))
                    expected = Decimal(str(row['amount_aud']))
                    if not amount.is_finite() or amount <= 0 or amount != expected:
                        raise ValueError
                except (InvalidOperation, ValueError):
                    raise ValidationError({'payment_amount_aud': 'Enter the exact quoted amount.'})
                method = form.get('payment_method', '')
                if method not in {'cash', 'card'}:
                    raise ValidationError({'payment_method': 'Choose Cash or Card (EFTPOS).'})
                if form.get('payment_confirmed') != 'yes':
                    raise ValidationError({'payment': 'Confirm that the full payment was received successfully.'})
                reference = form.get('payment_reference', '').strip()
                if method == 'card' and not reference:
                    raise ValidationError({'payment_reference': 'Enter the approved EFTPOS transaction reference.'})
                # Do not allow apparent card numbers to be stored as references.
                if re.search(r'(?:\d[ -]?){13,19}', reference):
                    raise ValidationError(
                        {'payment_reference': 'Do not enter a card number. Use the EFTPOS transaction reference.'}
                    )
                if len(reference) > 40:
                    raise ValidationError({'payment_reference': 'Reference must be 40 characters or fewer.'})
                row.update(status='in_transit', payment_status='paid', payment_amount_aud=str(amount),
                           payment_method=method, payment_reference=reference, paid_at=now)
                events.append({'label': 'Payment received', 'timestamp': now})
            elif action == 'complete':
                if row['status'] != 'in_transit' or row.get('payment_status') != 'paid':
                    raise ValidationError({'complete': 'Record pickup and payment before completing delivery.'}, 409)
                delivered_at = self._timestamp(form.get('delivered_at'), 'delivered_at')
                if delivered_at < row.get('picked_up_at', ''):
                    raise ValidationError({'delivered_at': 'Delivery cannot precede pickup.'})
                name = form.get('received_by', '').strip()
                notes = form.get('delivery_notes', '').strip()
                if not 2 <= len(name) <= 100:
                    raise ValidationError({'received_by': 'Enter a recipient name (2–100 characters).'})
                if len(notes) > 300:
                    raise ValidationError({'delivery_notes': 'Use at most 300 characters.'})
                if form.get('recipient_confirmed') != 'yes':
                    raise ValidationError({'complete': 'Recipient handover must be confirmed.'})
                row.update(status='delivered', delivered_at=delivered_at,
                           proof_of_delivery={'received_by': name, 'notes': notes,
                                              'recipient_confirmed': True, 'recorded_at': now})
                events.append({'label': 'Delivered', 'timestamp': now})
            else:
                raise ValidationError({'__all__': 'Unknown fulfilment action.'}, 400)
            return row['id']
