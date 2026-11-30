import base64
import io

import openpyxl

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.re_finance.tests.common import ReFinanceCommon


@tagged("post_install", "-at_install")
class TestReports(ReFinanceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param(
            "report.url", "http://127.0.0.1:8069"
        )

    def _html(self, report, record):
        content, _type = self.env["ir.actions.report"]._render_qweb_html(report, record.ids)
        return content.decode()

    def test_contract_report_is_bilingual(self):
        contract = self._active_contract()
        html = self._html("re_report.action_report_contract", contract)
        self.assertIn("عقد بيع", html)
        self.assertIn("Payment Schedule", html)
        self.assertIn("data:image/png;base64,", html)

    def test_draft_contract_prints_a_schedule_preview(self):
        contract = self._draft_contract()
        schedule = contract.sudo()._re_report_schedule()
        self.assertEqual(sum(line["amount"] for line in schedule), contract.price_total)
        self.assertIn("DRAFT", self._html("re_report.action_report_contract", contract))

    def test_reservation_and_statement_reports(self):
        contract = self._active_contract()
        self.assertIn(
            "استمارة حجز",
            self._html("re_report.action_report_reservation", contract.reservation_id),
        )
        statement = self._html("re_report.action_report_statement", self.partner)
        self.assertIn(contract.name, statement)

    def _workbook(self, report_type):
        wizard = self.env["re.excel.report"].with_user(self.accountant).create({
            "report_type": report_type, "project_ids": [(6, 0, self.project.ids)],
        })
        action = wizard.action_generate()
        self.assertIn("download=true", action["url"])
        return openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.file_data)))

    def test_excel_overdue_aging(self):
        contract = self._active_contract(months_ago=7)
        sheet = self._workbook("overdue").worksheets[0]
        rows = [row for row in sheet.iter_rows(min_row=5, values_only=True)]
        self.assertEqual(rows[0][0], contract.name)
        self.assertAlmostEqual(rows[0][-1], contract.amount_overdue, places=2)
        self.assertAlmostEqual(rows[-1][-1], contract.amount_overdue, places=2)

    def test_excel_unit_status(self):
        self._active_contract()
        units_sheet = self._workbook("units").worksheets[1]
        codes = [row[0] for row in units_sheet.iter_rows(min_row=5, values_only=True)]
        self.assertEqual(sorted(codes), sorted(self.units.mapped("code")))

    def test_dashboard_matches_the_data(self):
        contract = self._active_contract(months_ago=7)
        self._pay(self._lines(contract)[0])
        data = self.env["re.dashboard"].with_user(self.manager).get_data(self.project.id)
        lines = self._lines(contract)
        due = lines.filtered(lambda line: line.due_date <= self.today)
        self.assertEqual(data["units"]["total"], 4)
        self.assertEqual(data["units"]["sold"], 1)
        self.assertEqual(data["sold_percent"], 25.0)
        self.assertEqual(data["sales_value"], contract.price_total)
        self.assertAlmostEqual(data["due_amount"], sum(due.mapped("amount")), places=2)
        self.assertAlmostEqual(data["collected_total"], 10000.0, places=2)
        self.assertAlmostEqual(data["overdue_amount"], contract.amount_overdue, places=2)
        self.assertEqual(data["project_rows"][0]["id"], self.project.id)

    def test_dashboard_is_restricted(self):
        with self.assertRaises(AccessError):
            self.env["re.dashboard"].with_user(self.sales).get_data()
