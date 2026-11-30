from datetime import date

from odoo.tests import BaseCase, tagged

from ..tools.schedule import build_schedule


@tagged("post_install", "-at_install")
class TestSchedule(BaseCase):

    def _build(self, total, down=10, delivery=10, count=24, interval=3, **kwargs):
        return build_schedule(total, down, delivery, count, interval, date(2026, 1, 31), **kwargs)

    def test_sum_is_exact_and_rounding_goes_to_last_installment(self):
        lines = self._build(1000000.01, count=7)
        self.assertAlmostEqual(sum(line["amount"] for line in lines), 1000000.01, places=2)
        regular = [line["amount"] for line in lines if line["kind"] == "installment"]
        self.assertEqual(len(regular), 7)
        self.assertEqual(len(set(regular[:-1])), 1)

    def test_example_from_the_specification(self):
        lines = self._build(1860000.0)
        self.assertEqual([line["amount"] for line in lines if line["kind"] == "down"], [186000.0])
        self.assertEqual({line["amount"] for line in lines if line["kind"] == "installment"}, {62000.0})
        self.assertEqual(lines[-1]["kind"], "delivery")
        self.assertEqual(lines[-1]["amount"], 186000.0)

    def test_fee_is_deducted_from_down_payment(self):
        lines = self._build(1000000.0, fee=20000.0)
        self.assertEqual(lines[0]["kind"], "reservation")
        self.assertEqual(lines[1]["amount"], 80000.0)
        self.assertAlmostEqual(sum(line["amount"] for line in lines), 1000000.0, places=2)

    def test_month_end_dates(self):
        lines = self._build(1000.0, count=2, interval=1)
        dates = [line["due_date"] for line in lines if line["kind"] == "installment"]
        self.assertEqual(dates, [date(2026, 2, 28), date(2026, 3, 31)])

    def test_cash_plan(self):
        lines = self._build(500.0, down=100, delivery=0, count=0)
        self.assertEqual([(line["kind"], line["amount"]) for line in lines], [("down", 500.0)])

    def test_invalid_inputs(self):
        for kwargs in ({"fee": 200000.0}, {"count": -1}, {"interval": 0}):
            with self.assertRaises(ValueError):
                self._build(1000000.0, **kwargs)
        with self.assertRaises(ValueError):
            self._build(0.0)
