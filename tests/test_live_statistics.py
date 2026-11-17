"""Statistics integration tests using a temporary data directory."""
import unittest
from datetime import datetime
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from app import create_app
from coordinators.statistics_coordinator import StatisticsCoordinator
from access.user_account import UserAccount
from enums.role import Role


class LiveStatisticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = create_app({"TESTING": True, "DATA_DIR": self.tmp.name,
                               "SECRET_KEY": "statistics-test-secret",
                               "CLOCK": lambda: datetime(2026, 11, 4, 20, tzinfo=ZoneInfo("Australia/Melbourne"))})
        self.store = self.app.extensions["workflow"]["store"]
        self.actor = UserAccount.from_dict({"id": "USR-1", "name": "Office", "email": "office@example.test",
                                            "roles": ["office_staff"], "active": True,
                                            "demo_password": "test"}).in_role(Role.OFFICE)
        with self.store.transaction() as records:
            records["staff"].extend([
                {"id": "STF-1", "name": "Current Staff", "employment_status": "active"},
                {"id": "STF-2", "name": "Inactive Staff", "employment_status": "inactive"},
                {"id": "STF-3", "name": "No Deliveries", "employment_status": "active"},
            ])
            records["deliveries"].extend(
                [
                    {
                        "id": "DEL-1",
                        "created_at": "2026-10-30T23:50:00+00:00",
                        "staff_id": "STF-1",
                        "status": "allocated",
                    },
                    {
                        "id": "DEL-2",
                        "created_at": "2026-11-01T23:35:00+00:00",
                        "staff_id": None,
                        "status": "awaiting_allocation",
                    },
                    {
                        "id": "DEL-3",
                        "created_at": "2026-11-01T23:45:00+00:00",
                        "staff_id": "STF-2",
                        "status": "delivered",
                    },
                ]
            )

    def report(self, **filters):
        return StatisticsCoordinator(self.store, self.app.config["CLOCK"]).report(filters, self.actor)

    def test_all_time_includes_unassigned_and_previous_month(self):
        result = self.report()
        self.assertEqual(result["stats"]["total"], 3)
        self.assertEqual(result["unassigned"], 1)
        self.assertEqual(result["stats"]["completed"], 1)
        self.assertEqual(len(result["staff_options"]), 3)
        self.assertEqual(len(result["per_staff"]), 3)
        self.assertEqual(next(x for x in result["per_staff"] if x["staff_id"] == "STF-3")["assigned"], 0)

    def test_month_and_staff_filters(self):
        result = self.report(period="month", reference_date="2026-11-04")
        self.assertEqual(result["stats"]["total"], 2)
        self.assertEqual(self.report(staff_id="STF-2")["stats"]["completed"], 1)
        self.assertEqual(self.report(staff_id="STF-3")["stats"]["total"], 0)

    def test_new_status_and_new_delivery_show_without_cache(self):
        self.assertEqual(self.report()["stats"]["completed"], 1)
        with self.store.transaction() as records:
            records["deliveries"][0]["status"] = "delivered"
            records["deliveries"].append({"id": "DEL-4", "created_at": "2026-11-04T10:00:00+11:00",
                                          "staff_id": "STF-1", "status": "picked_up"})
        updated = self.report()
        self.assertEqual(updated["stats"]["total"], 4)
        self.assertEqual(updated["stats"]["completed"], 2)
        self.assertEqual(updated["stats"]["in_progress"], 1)


if __name__ == "__main__":
    unittest.main()
