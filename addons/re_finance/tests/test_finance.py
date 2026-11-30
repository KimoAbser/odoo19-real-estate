from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ReFinanceCommon


@tagged("post_install", "-at_install")
class TestInstallments(ReFinanceCommon):

    def test_activation_creates_a_complete_schedule(self):
        contract = self._active_contract()
        lines = self._lines(contract)
        self.assertEqual(sum(lines.mapped("amount")), contract.price_total)
        self.assertEqual(len(lines), 7)
        self.assertEqual(
            lines.filtered(lambda line: line.installment_type == "reservation").amount, 10000.0
        )
        self.assertEqual(
            lines.filtered(lambda line: line.installment_type == "down").amount, 90000.0
        )

    def test_payment_status_follows_the_invoice(self):
        line = self._lines(self._active_contract())[0]
        self.assertEqual(line.payment_state, "pending")
        line.with_user(self.accountant).action_create_invoice()
        self.assertEqual(line.payment_state, "invoiced")
        self.assertEqual(line.move_id.amount_total, line.amount)
        self._pay(line, amount=4000.0)
        self.assertEqual(line.payment_state, "partial")
        self.assertEqual(line.amount_residual, 6000.0)
        self._pay(line)
        self.assertEqual(line.payment_state, "paid")
        self.assertEqual(line.amount_paid, 10000.0)

    def test_installment_cannot_be_invoiced_twice(self):
        line = self._lines(self._active_contract())[0].with_user(self.accountant)
        line.action_create_invoice()
        with self.assertRaises(UserError):
            line.action_create_invoice()

    def test_salesperson_cannot_invoice(self):
        line = self._lines(self._active_contract())[0]
        with self.assertRaises(AccessError):
            line.with_user(self.sales).action_create_invoice()

    def test_cron_invoices_due_installments_only(self):
        contract = self._active_contract()
        self.env["re.installment"]._cron_invoice_due()
        lines = self._lines(contract)
        due = lines.filtered(lambda line: line.due_date <= self.today)
        self.assertTrue(all(due.mapped("move_id")))
        self.assertFalse((lines - due).move_id)

    def test_overdue_detection(self):
        contract = self._active_contract(months_ago=7)
        late = self.env["re.installment"].search(
            [("contract_id", "=", contract.id), ("is_overdue", "=", True)]
        )
        self.assertEqual(len(late), 4)
        self.assertEqual(contract.overdue_count, 4)
        not_late = self.env["re.installment"].search(
            [("contract_id", "=", contract.id), ("is_overdue", "=", False)]
        )
        self.assertEqual(late | not_late, self._lines(contract))
        self.env["re.installment"]._cron_notify_overdue()
        self.assertTrue(all(late.mapped("overdue_notified")))
        self.assertTrue(contract.sudo().activity_ids)

    def test_reminder_is_sent_once(self):
        contract = self._active_contract()
        self.env["re.installment"]._cron_send_reminders()
        lines = self._lines(contract)
        self.assertTrue(lines[0].reminder_sent)
        self.assertFalse(lines[-1].reminder_sent)

    def test_reschedule_keeps_the_total(self):
        contract = self._active_contract()
        wizard = self.env["re.reschedule"].with_user(self.accountant).create({
            "contract_id": contract.id, "installment_count": 6, "interval_months": 2,
        })
        wizard.action_apply()
        lines = self._lines(contract)
        regular = lines.filtered(lambda line: line.installment_type == "installment")
        self.assertEqual(len(regular), 6)
        self.assertAlmostEqual(sum(lines.mapped("amount")), contract.price_total, places=2)


@tagged("post_install", "-at_install")
class TestHandover(ReFinanceCommon):

    def _handover(self, contract):
        return self.env["re.handover"].with_user(self.engineer).create(
            {"contract_id": contract.id}
        )

    def test_overdue_blocks_the_handover(self):
        handover = self._handover(self._active_contract(months_ago=7))
        with self.assertRaises(UserError):
            handover.action_schedule()

    def test_checklist_must_be_complete(self):
        handover = self._handover(self._active_contract())
        handover.action_schedule()
        with self.assertRaises(UserError):
            handover.action_done()

    def test_delivery_then_closing(self):
        contract = self._active_contract(months_ago=7)
        for line in self._lines(contract).filtered(lambda line: line.due_date < self.today):
            self._pay(line)
        handover = self._handover(contract)
        handover.action_schedule()
        handover.checklist_ids.write({"done": True})
        handover.action_done()
        self.assertEqual(contract.state, "delivered")
        self.assertEqual(self.unit.state, "delivered")
        for line in self._lines(contract).filtered(lambda line: line.payment_state != "paid"):
            self._pay(line)
        self.env["re.contract"]._cron_close_contracts()
        self.assertEqual(contract.state, "closed")


@tagged("post_install", "-at_install")
class TestCancellation(ReFinanceCommon):

    def test_settlement_reverses_invoices_and_keeps_the_penalty(self):
        contract = self._active_contract(months_ago=4)
        lines = self._lines(contract)
        # Reservation fee + down payment are paid, one installment is only invoiced.
        self._pay(lines[0])
        self._pay(lines[1])
        lines[2].with_user(self.accountant).action_create_invoice()
        invoices = lines.move_id

        request = self.env["re.cancellation"].with_user(self.sales).create(
            {"contract_id": contract.id, "reason_id": self.reason.id}
        )
        with self.assertRaises(AccessError):
            request.action_approve()
        request.with_user(self.manager).action_approve()
        request.with_user(self.accountant).action_settle()

        self.assertEqual(request.state, "done")
        self.assertEqual(request.amount_paid, 100000.0)
        self.assertEqual(request.penalty_amount, 10000.0)
        self.assertEqual(request.refund_amount, 90000.0)
        self.assertEqual(contract.state, "cancelled")
        self.assertEqual(self.unit.state, "available")
        self.assertEqual(set(lines.mapped("payment_state")), {"cancelled"})
        credit_notes = self.env["account.move"].search(
            [("reversed_entry_id", "in", invoices.ids)]
        )
        self.assertEqual(len(credit_notes), len(invoices))
        self.assertEqual(set(credit_notes.mapped("state")), {"posted"})
        self.assertIn(request.penalty_move_id.payment_state, ("paid", "in_payment"))
        # What remains as customer credit is exactly the amount to refund.
        open_lines = self.env["account.move.line"].search([
            ("partner_id", "=", self.partner.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
        ])
        self.assertAlmostEqual(sum(open_lines.mapped("amount_residual")), -90000.0, places=2)

    def test_salesperson_cannot_change_the_penalty(self):
        contract = self._active_contract()
        with self.assertRaises(AccessError):
            self.env["re.cancellation"].with_user(self.sales).create({
                "contract_id": contract.id,
                "reason_id": self.reason.id,
                "penalty_percent": 0.0,
            })

    def test_pending_request_stops_invoicing(self):
        contract = self._active_contract()
        self.env["re.cancellation"].with_user(self.sales).create(
            {"contract_id": contract.id, "reason_id": self.reason.id}
        )
        self.env["re.installment"]._cron_invoice_due()
        self.assertFalse(self._lines(contract).move_id)
