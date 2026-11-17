"""Allocation and staff-management tests; every test uses temporary data only."""
import unittest

import test_request_workflow


class AllocationAndStaffTests(test_request_workflow.WorkflowTests):
    """Reuse the workflow fixture so each test starts from an empty data folder."""

    def register_staff(self, **updates):
        form = {"staff_name": "Ava Test", "staff_phone": "0411 222 333",
                "staff_email": "ava@example.test", "start_date": "2030-11-01", **updates}
        return self.services["workforce"].register_staff(form, actor=self.actor)

    def add_availability(self, staff_id, start="2030-11-03T08:00", end="2030-11-03T18:00"):
        form = {"availability_staff_id": staff_id, "availability_type": "available",
                "period_start": start, "period_end": end, "availability_reason": "Rostered shift"}
        return self.services["workforce"].add_availability(form, actor=self.actor)

    def accepted_delivery(self):
        item, quote = self.create_quote()
        self.services["quotation"].decide(quote.id, True, actor=self.actor)
        return item, next(row for row in self.records()["deliveries"] if row["request_id"] == item.id)

    def allocate(self, request_id, staff_id, pickup="2030-11-03T10:00"):
        return self.post("/allocations", {"request_id": request_id, "staff_id": staff_id,
                                          "scheduled_pickup": pickup}, page="/allocation")

    def test_staff_pages_render_and_validate(self):
        self.assertEqual(self.client.get("/staff").status_code, 200)
        self.assertEqual(self.client.get("/allocation").status_code, 200)
        response = self.post("/staff", {"staff_name": "", "staff_phone": "12", "staff_email": "bad"}, page="/staff")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Enter a valid email address.", response.get_data(as_text=True))
        self.assertEqual(self.records()["staff"], [])

    def test_register_edit_and_remove_availability(self):
        member = self.register_staff()
        response = self.post("/staff/" + member.id, {"staff_name": "Ava Tester", "staff_phone": "0411 222 333",
                                                     "staff_email": "ava@example.test", "start_date": "2030-11-01"},
                             page="/staff")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.records()["staff"][0]["name"], "Ava Tester")
        period = self.add_availability(member.id)
        page = self.client.get("/staff").get_data(as_text=True)
        self.assertIn(f"/staff/{member.id}/availability/{period.id}/remove", page)
        response = self.post(f"/staff/{member.id}/availability/{period.id}/remove", {}, page="/staff")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.records()["staff"][0]["availability_periods"], [])

    def test_invalid_availability_is_rejected(self):
        member = self.register_staff()
        response = self.post("/staff/availability", {"availability_form": "1", "availability_staff_id": member.id,
                                                     "availability_type": "available",
                                                     "period_start": "2030-11-03T18:00",
                                                     "period_end": "2030-11-03T08:00"}, page="/staff")
        self.assertEqual(response.status_code, 400)
        self.assertIn("The end must be after the start.", response.get_data(as_text=True))

    def test_allocation_validation_allocation_and_reallocation(self):
        item, delivery = self.accepted_delivery()
        first, second = self.register_staff(), self.register_staff(staff_name="Ben Test", staff_phone="0422 333 444",
                                                                   staff_email="ben@example.test")
        self.add_availability(first.id)
        self.add_availability(second.id)
        blank = self.allocate(item.id, "", pickup="")
        self.assertEqual(blank.status_code, 400)
        self.assertIn("Select a delivery staff member.", blank.get_data(as_text=True))
        self.assertEqual(self.allocate(item.id, first.id).status_code, 303)
        saved = next(row for row in self.records()["deliveries"] if row["id"] == delivery["id"])
        self.assertEqual((saved["status"], saved["staff_id"]), ("allocated", first.id))
        self.assertEqual(self.allocate(item.id, second.id).status_code, 303)
        records = self.records()
        self.assertEqual(
            next(row for row in records["deliveries"] if row["id"] == delivery["id"])["staff_id"], second.id
        )
        self.assertEqual(sorted(row["status"] for row in records["allocations"]), ["active", "replaced"])

    def test_unavailable_staff_cannot_be_allocated(self):
        item, _ = self.accepted_delivery()
        member = self.register_staff()
        self.add_availability(member.id, start="2030-11-04T08:00", end="2030-11-04T18:00")
        response = self.allocate(item.id, member.id)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.records()["allocations"], [])

    def test_staff_with_active_delivery_cannot_be_deactivated(self):
        item, _ = self.accepted_delivery()
        member = self.register_staff()
        self.add_availability(member.id)
        self.allocate(item.id, member.id)
        response = self.post(f"/staff/{member.id}/deactivate", {}, page="/staff", follow=True)
        self.assertIn("still has unfinished deliveries", response.get_data(as_text=True))
        self.assertEqual(self.records()["staff"][0]["employment_status"], "active")

    def test_delivery_page_ignores_saved_fulfilment_fields(self):
        item, delivery = self.accepted_delivery()
        with self.services["store"].transaction() as records:
            records["deliveries"][0].update(fulfilment_events=[], payment_status="unpaid")
        response = self.client.get("/deliveries/" + delivery["id"])
        self.assertEqual(response.status_code, 200)
        self.assertIn(item.id, response.get_data(as_text=True))


def load_tests(loader, tests, pattern):
    """Run only the tests defined here, not the inherited workflow tests."""
    names = [name for name in loader.getTestCaseNames(AllocationAndStaffTests) if name in vars(AllocationAndStaffTests)]
    return unittest.TestSuite(AllocationAndStaffTests(name) for name in names)


if __name__ == "__main__":
    unittest.main()
