"""Flask routes for the existing fulfilment template."""
from decimal import Decimal
from urllib.parse import urlencode
from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for
from data_holders.validation_result import ValidationError
from domain.delivery_request import DeliveryRequest
from enums.role import Role
from coordinators.fulfilment_coordinator import FulfilmentCoordinator

fulfilment_bp = Blueprint('fulfilment', __name__)


def service():
    return FulfilmentCoordinator(current_app.extensions['workflow']['store'], current_app.config['CLOCK'])


def page(form=None, errors=None, status=200):
    records = current_app.extensions['workflow']['store'].snapshot()
    requests = {r['id']: DeliveryRequest.from_dict(r) for r in records['delivery_requests']}
    customers = {c['id']: c for c in records['customers']}
    staff = {s['id']: s for s in records['staff']}
    actor = g.current_user
    deliveries = [r for r in records['deliveries'] if r.get('staff_id') and
                  (actor.selected_role != Role.DELIVERY or r['staff_id'] == actor.delivery_staff_id)]
    # Apply all six filters together. Restrict to authorised deliveries first.
    filters = {key: request.args.get(key, '').strip()[:100] for key in
               ('request_id', 'customer', 'staff', 'route', 'status', 'payment_status')}
    rows = []
    for d in deliveries:
        req = requests.get(d['request_id'])
        rows.append({'id': d['id'], 'request_id': d['request_id'],
                     'customer_name': customers.get(d['customer_id'], {}).get('name', 'Unknown'),
                     'staff_name': staff.get(d['staff_id'], {}).get('name', 'Unknown'),
                     'pickup_suburb': req.pickup.suburb if req else 'Unknown',
                     'delivery_suburb': req.destination.suburb if req else 'Unknown',
                     'status': d['status'], 'payment_status': d.get('payment_status', 'unpaid')})

    def matches(row):
        values = {
            'request_id': row['request_id'],
            'customer': row['customer_name'],
            'staff': row['staff_name'],
            'route': f"{row['pickup_suburb']} {row['delivery_suburb']}",
            'status': row['status'],
            'payment_status': row['payment_status'],
        }
        return all((not needle or
                    (values[key].casefold() == needle.casefold() if key in ('status', 'payment_status')
                     else needle.casefold() in values[key].casefold()))
                   for key, needle in filters.items())
    rows = [row for row in rows if matches(row)]
    filtered_ids = {row['id'] for row in rows}
    # Do not open a record excluded by the filters.
    visible_deliveries = [d for d in deliveries if d['id'] in filtered_ids]
    filter_query = urlencode({k: v for k, v in filters.items() if v})
    status_options = [(v, v.replace('_', ' ').title()) for v in sorted({r['status'] for r in deliveries})]
    payment_options = [(v, v.title()) for v in sorted({r.get('payment_status', 'unpaid') for r in deliveries})]
    selected_id = request.args.get('request_id') or (form or {}).get('request_id')
    if not selected_id and visible_deliveries:
        selected_id = visible_deliveries[0]['request_id']
    chosen = next((d for d in visible_deliveries if d['request_id'] == selected_id), None)
    selected = {}
    if chosen:
        req = requests.get(chosen['request_id'])
        state = chosen['status']
        paid = chosen.get('payment_status') == 'paid'
        timeline = []
        for label, done in [('Allocated', True), ('Picked up', state in {'picked_up', 'in_transit', 'delivered'}),
                            ('Payment received', paid), ('Delivered', state == 'delivered')]:
            timeline.append(
                {
                    'label': label,
                    'timestamp': next(
                        (e['timestamp'] for e in chosen.get('fulfilment_events', []) if e['label'] == label),
                        chosen['created_at'] if label == 'Allocated' else '',
                    ),
                    'state': (
                        'done'
                        if done
                        else 'current' if not any(t['state'] == 'current' for t in timeline) else 'upcoming'
                    ),
                }
            )
        selected = {**chosen, 'customer_name': customers.get(chosen['customer_id'], {}).get('name', 'Unknown'),
                    'staff_name': staff.get(chosen['staff_id'], {}).get('name', 'Unknown'),
                    'pickup_address': str(req.pickup) if req else 'Request record unavailable',
                    'delivery_address': str(req.destination) if req else 'Request record unavailable',
                    'recipient_name': req.recipient.name if req else 'Unknown',
                    'recipient_phone': req.recipient.phone if req else '',
                    'parcel_count': len(req.parcels) if req else 0, 'quoted_amount': Decimal(chosen['amount_aud']),
                    'payment_status': chosen.get('payment_status', 'unpaid'),
                    'can_confirm_pickup': state == 'allocated' and req is not None,
                    'can_record_payment': state in {'picked_up', 'in_transit'} and not paid and req is not None,
                    'can_complete': state == 'in_transit' and paid and req is not None, 'timeline': timeline}
    summary = {key: sum(d['status'] == state for d in deliveries) for key, state in
               [('awaiting_pickup', 'allocated'), ('picked_up', 'picked_up'),
                ('in_transit', 'in_transit'), ('delivered', 'delivered')]}
    return render_template('fulfilment.html', summary=summary, deliveries=rows, selected_delivery=selected,
                           payment_methods=[('cash', 'Cash'), ('card', 'Card (EFTPOS)')],
                           form=form or {}, errors=errors or {}, filters=filters,
                           filter_query=filter_query, status_options=status_options,
                           payment_options=payment_options), status


@fulfilment_bp.get('/fulfilment')
def index():
    return page()


@fulfilment_bp.post('/requests/<request_id>/fulfilment/<action>')
def update(request_id, action):
    # Resolve the public Request ID to its internal delivery record.
    # All mutations still use the existing coordinator and transaction store.
    if action not in {'pickup', 'payment', 'complete'}:
        return 'Not found', 404
    deliveries = current_app.extensions['workflow']['store'].snapshot()['deliveries']
    matches = [d for d in deliveries if d.get('request_id') == request_id]
    if len(matches) != 1:
        return 'Request has no unique delivery record', 404 if not matches else 409
    delivery_id = matches[0]['id']
    try:
        service().update(delivery_id, action, request.form, g.current_user)
    except ValidationError as exc:
        return page(form={**request.form.to_dict(), 'request_id': request_id}, errors=exc.errors, status=exc.status)
    flash(
        {'pickup': 'Pickup confirmed.', 'payment': 'Payment recorded.', 'complete': 'Delivery completed.'}[action],
        'success',
    )
    return redirect(url_for('fulfilment.index', request_id=request_id), code=303)
