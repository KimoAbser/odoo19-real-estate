from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDemoData(TransactionCase):

    def test_demo_covers_every_scenario(self):
        contracts = self.env["re.contract"].search([])
        for state in ("draft", "waiting", "active", "delivered", "closed", "cancelled"):
            self.assertIn(state, contracts.mapped("state"), "No %s contract" % state)
        reservations = self.env["re.reservation"].search([])
        for state in ("draft", "submitted", "approved", "converted", "rejected", "expired"):
            self.assertIn(state, reservations.mapped("state"), "No %s reservation" % state)
        installments = self.env["re.installment"]
        self.assertTrue(installments.search_count([("is_overdue", "=", True)]))
        self.assertTrue(installments.search_count([("payment_state", "=", "paid")]))
        self.assertTrue(installments.search_count([("payment_state", "=", "partial")]))

    def test_running_it_twice_changes_nothing(self):
        before = self.env["re.contract"].search_count([])
        self.env["re.demo.generator"].generate()
        self.assertEqual(self.env["re.contract"].search_count([]), before)
