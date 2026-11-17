"""Login/session and role/ownership regression tests using temporary records."""
from tempfile import TemporaryDirectory
from datetime import datetime
import unittest
from zoneinfo import ZoneInfo
from werkzeug.security import generate_password_hash

from app import create_app
from access.user_account import UserAccount
from data_holders.validation_result import ValidationError
from enums.role import Role
from test_request_workflow import HiddenFields

PASSWORD = "Fictional-test-password-123"
ENCODED = generate_password_hash(PASSWORD)


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.app = create_app(
            {
                "TESTING": True,
                "DATA_DIR": self.directory.name,
                "SECRET_KEY": "authentication-test-only",
                "CLOCK": lambda: datetime(2030, 11, 2, 9, 0, tzinfo=ZoneInfo("Australia/Melbourne")),
            }
        )
        self.client = self.app.test_client()
        self.services = self.app.extensions["workflow"]
        self.accounts = {}
        definitions = [
            ("office", ["office_staff"], None, None),
            ("owner", ["business_owner"], None, None),
            ("first", ["customer"], "CUS-FIRST", None),
            ("second", ["customer"], "CUS-SECOND", None),
            ("staff1", ["delivery_staff"], None, "STF-FIRST"),
            ("staff2", ["delivery_staff"], None, "STF-SECOND"),
            ("multi", ["customer", "office_staff"], "CUS-FIRST", None),
            ("disabled", ["office_staff"], None, None),
        ]
        with self.services["store"].transaction() as records:
            for name, roles, customer_id, staff_id in definitions:
                row = {
                    "id": "USR-" + name,
                    "name": name.title(),
                    "email": name + "@example.test",
                    "roles": roles,
                    "active": name != "disabled",
                    "password_hash": ENCODED,
                    "customer_id": customer_id,
                    "delivery_staff_id": staff_id,
                }
                records["users"].append(row)
                self.accounts[name] = UserAccount.from_dict(row).in_role(roles[0])
            records["customers"] = [
                {
                    "id": "CUS-" + name.upper(),
                    "name": name.title() + " Customer",
                    "phone": "040000000" + str(index),
                    "email": name + "@example.test",
                    "created_at": "2030-11-01T00:00:00+00:00",
                }
                for index, name in enumerate(("first", "second"), 1)
            ]
            records["staff"] = [{"id": "STF-FIRST", "name": "First Driver", "employment_status": "active"},
                                {"id": "STF-SECOND", "name": "Second Driver", "employment_status": "active"}]
        self.items, self.quotes, self.deliveries = [], [], []
        for index, customer_id in enumerate(("CUS-FIRST", "CUS-FIRST", "CUS-SECOND"), 1):
            form = {
                "customer_id": customer_id,
                "recipient_name": f"Recipient {index}",
                "recipient_phone": "0400000099",
                "pickup_street": f"{index} Fictional Street",
                "pickup_suburb": "Melbourne",
                "pickup_state": "VIC",
                "pickup_postcode": "3000",
                "pickup_date": "2030-11-03",
                "pickup_time_from": "09:00",
                "pickup_time_to": "12:00",
                "delivery_street": "2 Example Street",
                "delivery_suburb": "Richmond",
                "delivery_state": "VIC",
                "delivery_postcode": "3121",
                "parcel_description": "Fictional documents",
                "parcel_count": "1",
                "submission_token": f"auth-request-token-{index}",
            }
            item, _ = self.services["intake"].create_request(form, actor=self.accounts["office"])
            offer, _ = self.services["quotation"].issue(
                {
                    "request_id": item.id,
                    "amount_aud": "49.50",
                    "estimated_pickup": "2030-11-03T10:00",
                    "estimated_delivery": "2030-11-03T14:00",
                    "submission_token": f"auth-quotation-token-{index}",
                },
                actor=self.accounts["office"],
            )
            self.items.append(item)
            self.quotes.append(offer)
            if index > 1:
                accepted, _ = self.services["quotation"].decide(offer.id, True, actor=self.accounts["office"])
                self.deliveries.append(accepted.delivery_id)
        with self.services["store"].transaction() as records:
            for index, row in enumerate(records["deliveries"]):
                row.update(
                    staff_id="STF-FIRST" if index == 0 else "STF-SECOND",
                    status="allocated" if index == 0 else "delivered",
                )

    def login(self, name, password=PASSWORD, next_path="", client=None):
        client = client or self.client
        html = client.get("/login", query_string={"next": next_path}).get_data(as_text=True)
        data = HiddenFields(html).values
        return client.post("/login", data={**data, "email": name + "@example.test", "password": password})

    def post(self, path, **data):
        with self.client.session_transaction() as session:
            token = session.get("_csrf", "")
        return self.client.post(path, data={"csrf_token": token, **data})

    def test_anonymous_requests_go_to_login_without_private_data(self):
        for path in ("/", "/customers", "/requests", "/quotes", "/assigned-deliveries", "/statistics"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 303)
                self.assertIn("/login?next=", response.location)
        html = self.client.get("/login").get_data(as_text=True)
        self.assertIn("Welcome back", html)
        self.assertNotIn("Sign-in and role restrictions are not connected", html)
        self.assertNotIn("Customer directory", html)

    def test_each_role_has_the_expected_landing(self):
        for name, target in (
            ("first", "/requests"),
            ("office", "/customers"),
            ("staff1", "/assigned-deliveries"),
            ("owner", "/"),
        ):
            with self.subTest(name=name):
                client = self.app.test_client()
                response = self.login(name, client=client)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.location, target)
                self.assertEqual(client.get(target).status_code, 200)
                self.assertEqual(client.get(target).headers["Cache-Control"], "no-store")

    def test_bad_password_and_disabled_accounts_have_generic_errors(self):
        for name, password in (("office", "wrong-password"), ("disabled", PASSWORD), ("missing", PASSWORD)):
            response = self.login(name, password)
            self.assertEqual(response.status_code, 400)
            self.assertIn("Unable to sign in. Check your email and password", response.get_data(as_text=True))
            with self.client.session_transaction() as session:
                self.assertNotIn("user_id", session)

    def test_customer_lists_and_actions_are_scoped_to_own_records(self):
        self.login("first")
        own_id, other_id = self.items[0].id, self.items[2].id
        for path in ("/requests", "/quotes"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn(own_id, html)
            self.assertNotIn(other_id, html)
            self.assertNotIn("Customer directory", html)
        self.assertEqual(self.client.get("/requests/" + other_id).status_code, 404)
        self.assertEqual(self.client.get("/quotes?request_id=" + other_id).status_code, 404)
        self.assertEqual(self.post(f"/quotes/{self.quotes[2].id}/reject").status_code, 404)
        for path in ("/customers", "/quotes", "/statistics"):
            self.assertEqual(self.post(path).status_code, 403 if path != "/statistics" else 405)
        self.assertEqual(self.client.get("/customers").status_code, 403)
        self.assertEqual(self.client.get("/statistics").status_code, 403)
        self.assertEqual(self.post(f"/quotes/{self.quotes[0].id}/accept").status_code, 303)

    def test_customer_cannot_change_the_customer_link_in_a_post(self):
        self.login("first")
        response = self.post("/requests", customer_id="CUS-SECOND", submission_token="spoofed-request-token")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(len(self.services["store"].snapshot()["delivery_requests"]), 3)
        html = self.client.get("/requests/new?customer_id=CUS-SECOND").get_data(as_text=True)
        self.assertIn('name="customer_id" value="CUS-FIRST"', html)
        self.assertNotIn("Second Customer", html)

    def test_delivery_staff_only_see_current_assignments(self):
        self.login("staff1")
        html = self.client.get("/assigned-deliveries").get_data(as_text=True)
        self.assertIn(self.deliveries[0], html)
        self.assertNotIn(self.deliveries[1], html)
        self.assertEqual(self.client.get("/deliveries/" + self.deliveries[0]).status_code, 200)
        self.assertEqual(self.client.get("/deliveries/" + self.deliveries[1]).status_code, 404)
        self.assertEqual(self.client.get("/requests").status_code, 403)
        self.assertEqual(self.post("/requests").status_code, 403)
        with self.services["store"].transaction() as records:
            records["deliveries"][0]["staff_id"] = "STF-SECOND"
        self.assertEqual(self.client.get("/deliveries/" + self.deliveries[0]).status_code, 404)

    def test_owner_can_read_overview_and_statistics_without_office_permissions(self):
        self.login("owner")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("Business overview", html)
        self.assertNotIn('href="/customers"', html)
        response = self.client.get("/statistics?period=month&reference_date=2030-11-02")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Delivery statistics", response.get_data(as_text=True))
        self.assertEqual(self.post("/requests").status_code, 403)
        self.assertEqual(self.client.get("/customers").status_code, 403)
        self.assertEqual(self.client.get("/statistics?period=bogus").status_code, 400)

    def test_only_assigned_roles_can_be_selected(self):
        self.login("multi")
        self.assertEqual(self.post("/role", role="business_owner").status_code, 403)
        response = self.post("/role", role="office_staff")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.location, "/customers")
        self.assertEqual(self.client.get("/customers").status_code, 200)
        self.assertEqual(self.post("/role", role="customer").location, "/requests")
        self.assertEqual(self.client.get("/customers").status_code, 403)

    def test_refresh_keeps_session_logout_removes_access(self):
        self.login("office")
        self.assertEqual(self.client.get("/customers").status_code, 200)
        self.assertEqual(self.client.get("/customers").status_code, 200)
        response = self.post("/logout")
        self.assertEqual(response.location, "/login")
        self.assertEqual(self.client.get("/customers").status_code, 303)
        self.assertEqual(self.client.get("/logout").status_code, 405)

    def test_disable_or_password_change_invalidates_existing_sessions(self):
        self.login("office")
        with self.services["store"].transaction() as records:
            next(row for row in records["users"] if row["id"] == "USR-office")["active"] = False
        self.assertEqual(self.client.get("/customers").status_code, 303)
        with self.services["store"].transaction() as records:
            next(row for row in records["users"] if row["id"] == "USR-office").update(
                active=True, password_hash=ENCODED
            )
        self.login("office")
        with self.services["store"].transaction() as records:
            next(row for row in records["users"] if row["id"] == "USR-office")["password_hash"] = (
                generate_password_hash("Changed-test-password")
            )
        self.assertEqual(self.client.get("/customers").status_code, 303)

    def test_coordinators_reject_missing_actor_and_other_customer(self):
        with self.assertRaises(ValidationError):
            self.services["quotation"].decide(self.quotes[0].id, True)
        with self.assertRaises(ValidationError):
            self.services["quotation"].decide(self.quotes[0].id, True, actor=self.accounts["second"])

    def test_login_has_csrf_and_cannot_redirect_to_an_external_site(self):
        self.assertEqual(
            self.client.post("/login", data={"email": "office@example.test", "password": PASSWORD}).status_code, 400
        )
        for target in ("//example.test", "/\\example.test", "%2f%2fexample.test", "https://example.test", "/login"):
            response = self.login("office", next_path=target, client=self.app.test_client())
            self.assertEqual(response.location, "/customers")

    def test_login_throttles_repeated_failures(self):
        for _ in range(8):
            self.assertEqual(self.login("office", "wrong").status_code, 400)
        self.assertEqual(self.login("office", "wrong").status_code, 429)

    def test_local_password_setup_activates_only_the_selected_account(self):
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["set-account-password", "--email", "disabled@example.test"],
                               input="A-new-test-password-123\nA-new-test-password-123\n")
        self.assertEqual(result.exit_code, 0, result.output)
        row = next(row for row in self.services["store"].snapshot()["users"] if row["id"] == "USR-disabled")
        self.assertTrue(row["active"])
        self.assertNotEqual(row["password_hash"], "A-new-test-password-123")
        self.assertEqual(self.login("disabled", "A-new-test-password-123").status_code, 303)

    def test_readable_password_is_limited_to_fictional_demo_accounts(self):
        with self.services["store"].transaction() as records:
            records["users"].append(
                {
                    "id": "USR-DEMO-READABLE",
                    "name": "Readable Demo",
                    "email": "readable@example.test",
                    "roles": ["office_staff"],
                    "active": True,
                    "password": "DeliveryDemo123!",
                }
            )
            records["users"].append({"id": "USR-ORDINARY", "name": "Ordinary Account", "email": "ordinary@example.test",
                                     "roles": ["office_staff"], "active": True, "password": "DeliveryDemo123!"})
        self.assertEqual(self.login("ordinary", "DeliveryDemo123!").status_code, 400)
        self.assertEqual(self.login("readable", "wrong").status_code, 400)
        self.assertEqual(self.login("readable", "DeliveryDemo123!").location, "/customers")
        self.assertEqual(self.client.get("/customers").status_code, 200)
        self.assertEqual(self.client.get("/customers").status_code, 200)
        with self.services["store"].transaction() as records:
            next(row for row in records["users"] if row["id"] == "USR-DEMO-READABLE")[
                "password"
            ] = "ChangedDemoPassword!"
        self.assertEqual(self.client.get("/customers").status_code, 303)

    def test_demo_login_hint_and_conversion_to_hash(self):
        with self.services["store"].transaction() as records:
            records["users"].append(
                {
                    "id": "USR-DEMO-READABLE",
                    "name": "Readable Demo",
                    "email": "readable@example.test",
                    "roles": ["office_staff"],
                    "active": True,
                    "password": "DeliveryDemo123!",
                }
            )
        html = self.client.get("/login").get_data(as_text=True)
        self.assertIn("Local demo login", html)
        self.assertIn("DeliveryDemo123!", html)
        result = self.app.test_cli_runner().invoke(args=["set-account-password", "--email", "readable@example.test"],
                                                   input="New-secret-password-123\nNew-secret-password-123\n")
        self.assertEqual(result.exit_code, 0, result.output)
        row = next(row for row in self.services["store"].snapshot()["users"] if row["id"] == "USR-DEMO-READABLE")
        self.assertNotIn("password", row)
        self.assertTrue(row["password_hash"])
        self.assertEqual(self.login("readable", "DeliveryDemo123!").status_code, 400)
        self.assertEqual(self.login("readable", "New-secret-password-123").status_code, 303)


if __name__ == "__main__":
    unittest.main()
