from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ReSaleCommon


@tagged("post_install", "-at_install")
class TestReservation(ReSaleCommon):

    def test_approval_reserves_the_unit(self):
        reservation = self._approved_reservation()
        self.assertEqual(reservation.state, "approved")
        self.assertEqual(self.unit.state, "reserved")
        self.assertEqual(
            reservation.expiry_date, fields.Date.today() + timedelta(days=7)
        )

    def test_unit_cannot_be_reserved_twice(self):
        self._reservation().action_submit()
        second = self._reservation(user=self.sales2)
        with self.assertRaises(UserError):
            second.action_submit()

    def test_database_blocks_a_second_active_reservation(self):
        self._reservation().action_submit()
        second = self._reservation(user=self.sales2).sudo()
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            second.write({"state": "submitted"})
            second.flush_recordset()

    def test_salesperson_cannot_approve(self):
        reservation = self._reservation()
        reservation.action_submit()
        with self.assertRaises(AccessError):
            reservation.action_approve()

    def test_workflow_fields_are_protected(self):
        reservation = self._reservation()
        with self.assertRaises(AccessError):
            reservation.write({"state": "approved"})
        with self.assertRaises(AccessError):
            self._reservation(self.units[1], state="approved")

    def test_salesperson_sees_only_own_documents(self):
        reservation = self._reservation()
        found = self.env["re.reservation"].with_user(self.sales2).search(
            [("id", "=", reservation.id)]
        )
        self.assertFalse(found)
        with self.assertRaises(AccessError):
            reservation.with_user(self.sales2).action_submit()

    def test_expiry_frees_the_unit(self):
        reservation = self._approved_reservation(fee=5000.0)
        reservation.sudo().expiry_date = fields.Date.today() - timedelta(days=1)
        self.env["re.reservation"]._cron_expire_reservations()
        self.assertEqual(reservation.state, "expired")
        self.assertEqual(self.unit.state, "available")
        self.assertTrue(reservation.fee_refund_due)

    def test_rejection_needs_a_manager_and_keeps_the_unit_free(self):
        reservation = self._reservation()
        reservation.action_submit()
        with self.assertRaises(AccessError):
            reservation._do_reject(self.reason)
        reservation.with_user(self.manager)._do_reject(self.reason, "No documents")
        self.assertEqual(reservation.state, "rejected")
        self.assertEqual(self.unit.state, "available")


@tagged("post_install", "-at_install")
class TestContract(ReSaleCommon):

    def test_small_discount_activates_directly(self):
        contract = self._draft_contract(discount=5.0)
        contract.action_submit()
        self.assertEqual(contract.state, "active")
        self.assertEqual(contract.price_total, 950000.0)
        self.assertEqual(self.unit.state, "sold")

    def test_manager_discount(self):
        contract = self._draft_contract(discount=8.0)
        contract.action_submit()
        self.assertEqual(contract.state, "waiting")
        self.assertEqual(self.unit.state, "reserved")
        with self.assertRaises(AccessError):
            contract.action_approve()
        contract.with_user(self.manager).action_approve()
        self.assertEqual(contract.state, "active")
        self.assertEqual(contract.approver_id, self.manager)

    def test_general_manager_discount(self):
        contract = self._draft_contract(discount=12.0)
        contract.action_submit()
        with self.assertRaises(AccessError):
            contract.with_user(self.manager).action_approve()
        contract.with_user(self.gm).action_approve()
        self.assertEqual(contract.state, "active")

    def test_discount_cannot_change_after_submission(self):
        contract = self._draft_contract(discount=8.0)
        contract.action_submit()
        with self.assertRaises(UserError):
            contract.write({"discount": 50.0})

    def test_rejected_discount_returns_to_draft(self):
        contract = self._draft_contract(discount=8.0)
        contract.action_submit()
        contract.with_user(self.manager)._do_reject_discount(self.reason)
        self.assertEqual(contract.state, "draft")

    def test_cancel_before_activation_frees_the_unit(self):
        contract = self._draft_contract()
        contract._do_cancel(self.reason)
        self.assertEqual(contract.state, "cancelled")
        self.assertEqual(contract.reservation_id.state, "cancelled")
        self.assertEqual(self.unit.state, "available")

    def test_contract_cannot_be_created_directly(self):
        reservation = self._approved_reservation()
        with self.assertRaises(AccessError):
            self.env["re.contract"].with_user(self.gm).create(
                {"reservation_id": reservation.id}
            )

    def test_payment_plan_validation(self):
        with self.assertRaises(ValidationError):
            self.env["re.payment.plan"].create({
                "name": "Broken", "down_percent": 60.0, "delivery_percent": 50.0,
            })
