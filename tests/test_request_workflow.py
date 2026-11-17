"""Persisted workflow integration tests; every test uses temporary data only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from app import create_app
from data_holders.validation_result import ValidationError
from repositories.json_store import JsonStore, PersistenceError
from access.user_account import UserAccount
from enums.role import Role
from werkzeug.security import generate_password_hash

TEST_PASSWORD_HASH = generate_password_hash("Test-password-123")


class HiddenFields(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.values = {}
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "input" and attrs.get("type") == "hidden" and attrs.get("name"):
            self.values[attrs["name"]] = attrs.get("value", "")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = {"TESTING": True, "DATA_DIR": self.directory.name, "SECRET_KEY": "test-only",
                       "SERVICE_AREA_POSTCODES": ["3000", "3121", "3065"],
                       "CLOCK": lambda: datetime(2030, 11, 2, 9, 0, tzinfo=ZoneInfo("Australia/Melbourne"))}
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.services = self.app.extensions["workflow"]
        account = {
            "id": "USR-TEST-OFFICE",
            "name": "Test Office",
            "email": "office@example.test",
            "roles": ["office_staff"],
            "active": True,
            "password_hash": TEST_PASSWORD_HASH,
        }
        with self.services["store"].transaction() as records:
            records["users"].append(account)
        self.actor = UserAccount.from_dict(account).in_role(Role.OFFICE)
        self.sign_in(self.client)

    def sign_in(self, client):
        with client.session_transaction() as session:
            session.update(user_id=self.actor.id, active_role=self.actor.selected_role.value,
                           auth_version=self.actor.session_version, _csrf="workflow-test-csrf-token")

    def request_data(self, **updates):
        return {
            "customer_name": "Morgan Test",
            "customer_phone": "0412 345 678",
            "customer_email": "morgan@example.test",
            "recipient_name": "Jordan Test",
            "recipient_phone": "0498 765 432",
            "pickup_street": "10 Test Street",
            "pickup_suburb": "Melbourne",
            "pickup_state": "VIC",
            "pickup_postcode": "3000",
            "pickup_date": "2030-11-03",
            "pickup_time_from": "09:00",
            "pickup_time_to": "12:00",
            "delivery_street": "20 Example Street",
            "delivery_suburb": "Richmond",
            "delivery_state": "VIC",
            "delivery_postcode": "3121",
            "parcel_description": "Fictional documents",
            "parcel_count": "2",
            "parcel_weight_kg": "1.2",
            "special_instructions": "Call on arrival",
            "submission_token": secrets.token_urlsafe(24),
            **updates,
        }

    def post(self, path, data, page="/requests/new", follow=False):
        html = self.client.get(page).get_data(as_text=True)
        hidden = HiddenFields(html).values
        return self.client.post(path, data={**hidden, **data}, follow_redirects=follow)

    def create_request(self, **updates):
        form = self.request_data(**updates)
        item, _ = self.services["intake"].create_request(form, actor=self.actor)
        return item, form

    def quote_data(self, request_id, **updates):
        return {"request_id": request_id, "amount_aud": "49.50", "estimated_pickup": "2030-11-03T10:00",
                "estimated_delivery": "2030-11-03T13:00", "quote_notes": "Office-entered terms",
                "submission_token": secrets.token_urlsafe(24), **updates}

    def create_quote(self):
        item, _ = self.create_request()
        quote, _ = self.services["quotation"].issue(self.quote_data(item.id), actor=self.actor)
        return item, quote

    def records(self):
        return self.services["store"].snapshot()

    def test_empty_pages_and_error_pages_render(self):
        for path in ("/", "/customers", "/requests", "/requests/new", "/quotes", "/allocation"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302 if path == "/" else 200)
                self.assertNotIn("Sample data.", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/requests/unknown").status_code, 404)
        self.assertEqual(self.client.get("/staff").status_code, 200)

    def test_customer_creation_and_search_by_all_identifiers(self):
        response = self.post("/customers", self.request_data(), page="/customers")
        self.assertEqual(response.status_code, 303)
        customer = self.records()["customers"][0]
        for query in ("mOrGaN", "0412345678", "morgan@example.test", customer["id"]):
            with self.subTest(query=query):
                self.assertEqual(len(self.services["customers"].search(query)), 1)
                self.assertIn(
                    customer["id"], self.client.get("/customers", query_string={"q": query}).get_data(as_text=True)
                )
        self.assertEqual(self.records()["delivery_requests"], [])

    def test_duplicate_customer_requires_selection_and_does_not_overwrite(self):
        self.services["intake"].create_customer(self.request_data(), actor=self.actor)
        with self.assertRaises(ValidationError):
            self.services["intake"].create_customer(
                self.request_data(
                    customer_name="Different Person", customer_phone="+61 412 345 678", customer_email=""
                ),
                actor=self.actor,
            )
        self.assertEqual(len(self.records()["customers"]), 1)
        self.assertEqual(self.records()["customers"][0]["name"], "Morgan Test")

    def test_existing_customer_selected_without_creating_another(self):
        customer = self.services["intake"].create_customer(self.request_data(), actor=self.actor)
        form = self.request_data(customer_id=customer.id, customer_name="", customer_phone="", customer_email="")
        response = self.post("/requests", form)
        self.assertEqual(response.status_code, 303)
        records = self.records()
        self.assertEqual(len(records["customers"]), 1)
        self.assertEqual(records["delivery_requests"][0]["customer_id"], customer.id)

    def test_request_validation_has_no_partial_side_effects(self):
        response = self.post("/requests", self.request_data(delivery_postcode="2000", recipient_name=""))
        self.assertEqual(response.status_code, 400)
        self.assertIn("outside the configured", response.get_data(as_text=True))
        self.assertIn('value="10 Test Street"', response.get_data(as_text=True))
        self.assertEqual(self.records()["customers"], [])
        self.assertEqual(self.records()["delivery_requests"], [])

    def test_request_validation_boundaries(self):
        cases = ({"customer_phone": "123"}, {"customer_email": "invalid"}, {"pickup_date": "2030-11-01"},
                 {"pickup_time_to": "08:00"}, {"pickup_time_to": ""}, {"pickup_postcode": "9999"},
                 {"delivery_state": "NSW"}, {"parcel_count": "0"}, {"parcel_count": "1.5"},
                 {"parcel_weight_kg": "NaN"}, {"parcel_weight_kg": "Infinity"}, {"parcel_description": ""},
                 {"special_instructions": "x" * 501}, {"customer_id": "CUS-missing"})
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(ValidationError):
                    self.services["intake"].create_request(self.request_data(**changes), actor=self.actor)
        self.assertTrue(
            all(not self.records()[name] for name in ("customers", "delivery_requests", "quotes", "deliveries"))
        )

    def test_request_replay_and_duplicate_content_create_one_record(self):
        item, form = self.create_request()
        again, created = self.services["intake"].create_request(form, actor=self.actor)
        duplicate, created_again = self.services["intake"].create_request(
            {**form, "submission_token": secrets.token_urlsafe(24)}, actor=self.actor
        )
        self.assertEqual(item.id, again.id)
        self.assertEqual(item.id, duplicate.id)
        self.assertFalse(created or created_again)
        self.assertEqual(len(self.records()["customers"]), 1)
        self.assertEqual(len(self.records()["delivery_requests"]), 1)

    def test_reused_submission_token_cannot_create_different_request(self):
        _, form = self.create_request()
        with self.assertRaises(ValidationError) as error:
            self.services["intake"].create_request({**form, "parcel_count": "3"}, actor=self.actor)
        self.assertEqual(error.exception.status, 409)

    def test_selecting_customer_after_inline_creation_does_not_duplicate_request(self):
        item, form = self.create_request()
        selected_form = {**form, "customer_id": item.customer_id, "submission_token": secrets.token_urlsafe(24)}
        again, created = self.services["intake"].create_request(selected_form, actor=self.actor)
        self.assertFalse(created)
        self.assertEqual(again.id, item.id)
        self.assertEqual(len(self.records()["delivery_requests"]), 1)

    def test_http_request_quote_accept_delivery_and_restart(self):
        response = self.post("/requests", self.request_data(), follow=True)
        self.assertEqual(response.status_code, 200)
        item = self.records()["delivery_requests"][0]
        response = self.post(
            "/quotes", self.quote_data(item["id"]), page="/quotes?request_id=" + item["id"], follow=True
        )
        self.assertEqual(response.status_code, 200)
        quote = self.records()["quotes"][0]
        response = self.post(f"/quotes/{quote['id']}/accept", {}, page="/quotes", follow=True)
        self.assertEqual(response.status_code, 200)
        records = self.records()
        delivery = records["deliveries"][0]
        self.assertEqual(delivery["status"], "awaiting_allocation")
        self.assertIsNone(delivery["staff_id"])
        self.assertEqual(delivery["quote_id"], quote["id"])
        self.assertEqual(delivery["amount_aud"], "49.50")
        self.assertEqual(records["delivery_requests"][0]["delivery_id"], delivery["id"])
        for path in (
            "/",
            "/requests",
            "/requests/" + item["id"],
            "/quotes",
            "/deliveries/" + delivery["id"],
            "/allocation",
        ):
            self.assertEqual(self.client.get(path).status_code, 302 if path == "/" else 200)
        restarted = create_app(self.config)
        self.assertEqual(restarted.extensions["workflow"]["store"].snapshot(), records)
        restarted_client = restarted.test_client()
        self.sign_in(restarted_client)
        self.assertIn(item["id"], restarted_client.get("/requests").get_data(as_text=True))

    def test_quotation_validation_does_not_issue_offers(self):
        item, _ = self.create_request()
        cases = (
            {"amount_aud": "-1"},
            {"amount_aud": "NaN"},
            {"amount_aud": "0"},
            {"amount_aud": "1.001"},
            {"estimated_delivery": "2030-11-03T09:00"},
            {"estimated_pickup": "2030-11-01T10:00"},
            {"estimated_pickup": "2030-11-02T10:00"},
            {"estimated_delivery": "not-a-date"},
            {"quote_notes": "x" * 301},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                response = self.post("/quotes", self.quote_data(item.id, **changes), page="/quotes")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.records()["quotes"], [])
        self.assertEqual(self.records()["delivery_requests"][0]["status"], "submitted")

    def test_quote_replay_normalises_money(self):
        item, _ = self.create_request()
        form = self.quote_data(item.id, amount_aud="49")
        first, _ = self.services["quotation"].issue(form, actor=self.actor)
        second, created = self.services["quotation"].issue(form, actor=self.actor)
        self.assertEqual(first.id, second.id)
        self.assertFalse(created)
        self.assertEqual(len(self.records()["quotes"]), 1)

    def test_revision_retains_history_and_rejects_stale_acceptance(self):
        item, old = self.create_quote()
        new, _ = self.services["quotation"].issue(self.quote_data(item.id, amount_aud="65.00"), actor=self.actor)
        records = self.records()
        self.assertEqual([row["status"] for row in records["quotes"]], ["superseded", "pending"])
        response = self.post(f"/quotes/{old.id}/accept", {}, page="/quotes")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.records()["deliveries"], [])
        self.assertEqual(records["delivery_requests"][0]["current_quote_id"], new.id)
        self.assertEqual(len(records["delivery_requests"][0]["history"]), 3)

    def test_repeated_acceptance_creates_exactly_one_delivery_and_history_event(self):
        item, quote = self.create_quote()
        accepted, _ = self.services["quotation"].decide(quote.id, True, actor=self.actor)
        records = self.records()
        again, changed = self.services["quotation"].decide(quote.id, True, actor=self.actor)
        self.assertFalse(changed)
        self.assertEqual(again.delivery_id, accepted.delivery_id)
        self.assertEqual(self.records(), records)
        with self.assertRaises(ValidationError):
            self.services["quotation"].decide(quote.id, False, actor=self.actor)
        with self.assertRaises(ValidationError):
            self.services["quotation"].issue(self.quote_data(item.id, amount_aud="70"), actor=self.actor)

    def test_rejection_creates_no_delivery_and_is_terminal(self):
        item, quote = self.create_quote()
        self.services["quotation"].decide(quote.id, False, actor=self.actor)
        records = self.records()
        _, changed = self.services["quotation"].decide(quote.id, False, actor=self.actor)
        self.assertFalse(changed)
        self.assertEqual(records["deliveries"], [])
        self.assertEqual(records["delivery_requests"][0]["status"], "rejected")
        with self.assertRaises(ValidationError):
            self.services["quotation"].decide(quote.id, True, actor=self.actor)

    def test_simultaneous_acceptance_through_separate_store_instances(self):
        _, quote = self.create_quote()
        other = create_app(self.config).extensions["workflow"]["quotation"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda coordinator: coordinator.decide(quote.id, True, actor=self.actor),
                    (self.services["quotation"], other),
                )
            )
        self.assertEqual(len(self.records()["deliveries"]), 1)
        self.assertEqual(sum(changed for _, changed in results), 1)

    def test_interrupted_acceptance_recovers_complete_transaction_on_restart(self):
        _, quote = self.create_quote()
        store = self.services["store"]
        original = store._atomic_write

        def interrupt(path, value):
            if path.name == "deliveries.json":
                raise OSError("simulated write interruption")
            original(path, value)
        with patch.object(store, "_atomic_write", side_effect=interrupt):
            with self.assertRaises(PersistenceError):
                self.services["quotation"].decide(quote.id, True, actor=self.actor)
        self.assertTrue(store.journal.exists())
        restarted = create_app(self.config).extensions["workflow"]
        records = restarted["store"].snapshot()
        self.assertEqual(records["quotes"][0]["status"], "accepted")
        self.assertEqual(records["delivery_requests"][0]["delivery_id"], records["deliveries"][0]["id"])
        self.assertEqual(len(records["deliveries"]), 1)
        self.assertFalse(restarted["store"].journal.exists())

    def test_invalid_storage_fails_without_overwriting(self):
        path = Path(self.directory.name) / "customers.json"
        path.write_text("not valid json")
        with self.assertRaises(PersistenceError):
            JsonStore(self.directory.name)
        self.assertEqual(path.read_text(), "not valid json")

    def test_csrf_rejects_missing_and_foreign_tokens(self):
        for token in ("", "foreign-token", "invalid-🔒"):
            response = self.client.post("/customers", data={**self.request_data(), "csrf_token": token})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.records()["customers"], [])

    def test_edit_cancel_and_invalid_state_changes(self):
        item, form = self.create_request()
        self.assertEqual(self.client.get(f"/requests/{item.id}/edit").status_code, 200)
        customer = self.records()["customers"][0]
        updated = {**form, "customer_id": customer["id"], "pickup_street": "12 Changed Street"}
        self.assertEqual(self.post(f"/requests/{item.id}/edit", updated).status_code, 303)
        self.assertEqual(self.records()["delivery_requests"][0]["pickup"]["street"], "12 Changed Street")
        quote, _ = self.services["quotation"].issue(self.quote_data(item.id), actor=self.actor)
        quote_csrf = HiddenFields(self.client.get("/quotes").get_data(as_text=True)).values["csrf_token"]
        self.assertEqual(self.client.get(f"/requests/{item.id}/edit").status_code, 409)
        self.assertEqual(self.post(f"/requests/{item.id}/cancel", {}).status_code, 303)
        self.assertEqual(self.records()["quotes"][0]["status"], "cancelled")
        self.assertEqual(
            self.client.post(f"/quotes/{quote.id}/accept", data={"csrf_token": quote_csrf}).status_code, 409
        )
        self.assertEqual(self.records()["deliveries"], [])

    def test_request_search_status_sort_and_bad_filters(self):
        item, _ = self.create_request()
        self.assertIn(
            item.id, self.client.get("/requests?q=morgan&status=submitted&sort=customer&dir=asc").get_data(as_text=True)
        )
        for query in (
            "status=bogus",
            "date_from=invalid",
            "date_from=2030-11-04&date_to=2030-11-03",
            "sort=bogus",
            "page=0",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/requests?" + query).status_code, 400)

    def test_configured_service_area_and_empty_user_file_preserved(self):
        root = Path(self.directory.name)
        (root / "users.json").write_text("[]\n")
        (root / "service_area.json").write_text(json.dumps({"state": "VIC", "postcodes": ["3000"]}))
        configured = create_app({**self.config, "SERVICE_AREA_POSTCODES": None})
        self.assertEqual(configured.extensions["workflow"]["area"].postcodes, frozenset({"3000"}))
        self.assertEqual((root / "users.json").read_text(), "[]\n")

    def test_theme_return_url_cannot_redirect_offsite(self):
        response = self.client.get("/theme?mode=dark&next=//example.test")
        self.assertEqual(response.location, "/")
        self.assertIn("theme=dark", response.headers["Set-Cookie"])


if __name__ == "__main__":
    unittest.main()
