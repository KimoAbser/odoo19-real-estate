import base64
import io

import xlsxwriter

from odoo import _, fields, models
from odoo.fields import Domain

BUCKETS = ((1, 30), (31, 60), (61, 90), (91, None))


class ReExcelReport(models.TransientModel):
    _name = "re.excel.report"
    _inherit = ["re.access.mixin"]
    _description = "Real Estate Excel Reports"

    report_type = fields.Selection(
        [("overdue", "Overdue Aging"), ("units", "Unit Status")],
        string="Report", required=True, default="overdue",
    )
    project_ids = fields.Many2many("re.project", string="Projects")
    file_data = fields.Binary(string="File", readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    def _scope(self):
        domain = Domain("company_id", "=", self.env.company.id)
        if self.project_ids:
            domain &= Domain("project_id", "in", self.project_ids.ids)
        return domain

    def action_generate(self):
        self.ensure_one()
        self._re_require("re_base.group_re_accountant", "re_base.group_re_sales_manager")
        output = io.BytesIO()
        # Never let a text starting with "=" be interpreted as a formula.
        workbook = xlsxwriter.Workbook(
            output, {"in_memory": True, "strings_to_formulas": False}
        )
        styles = {
            "title": workbook.add_format({"bold": True, "font_size": 14}),
            "header": workbook.add_format(
                {"bold": True, "bg_color": "#215778", "font_color": "#FFFFFF", "border": 1}
            ),
            "text": workbook.add_format({"border": 1}),
            "money": workbook.add_format({"border": 1, "num_format": "#,##0.00"}),
            "total": workbook.add_format(
                {"bold": True, "border": 1, "num_format": "#,##0.00", "bg_color": "#EEEEEE"}
            ),
        }
        if self.report_type == "overdue":
            self._write_overdue(workbook, styles)
            name = "overdue_aging"
        else:
            self._write_units(workbook, styles)
            name = "unit_status"
        workbook.close()
        self.write({
            "file_data": base64.b64encode(output.getvalue()),
            "file_name": "%s_%s.xlsx" % (name, fields.Date.context_today(self)),
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content?model=%s&id=%d&field=file_data"
                   "&filename_field=file_name&download=true" % (self._name, self.id),
            "target": "self",
        }

    def _add_sheet(self, workbook, styles, name, headers):
        sheet = workbook.add_worksheet(name[:31])
        if (self.env.lang or "").startswith("ar"):
            sheet.right_to_left()
        sheet.set_column(0, len(headers) - 1, 18)
        sheet.write(0, 0, "%s - %s" % (name, self.env.company.name), styles["title"])
        sheet.write(1, 0, fields.Date.to_string(fields.Date.context_today(self)))
        for column, header in enumerate(headers):
            sheet.write(3, column, header, styles["header"])
        sheet.freeze_panes(4, 0)
        return sheet

    def _overdue_rows(self):
        """One row per contract: customer, unit, amounts per age bucket."""
        Installment = self.env["re.installment"]
        lines = Installment.search(self._scope() & Installment._overdue_domain())
        rows = {}
        for line in lines:
            row = rows.setdefault(line.contract_id, [0.0] * len(BUCKETS))
            for index, (low, high) in enumerate(BUCKETS):
                if line.days_overdue >= low and (high is None or line.days_overdue <= high):
                    row[index] += line.amount_residual
                    break
        return sorted(rows.items(), key=lambda item: -sum(item[1]))

    def _write_overdue(self, workbook, styles):
        headers = [
            _("Contract"), _("Customer"), _("Phone"), _("Project"), _("Unit"),
            _("1-30 days"), _("31-60 days"), _("61-90 days"), _("Over 90 days"), _("Total"),
        ]
        sheet = self._add_sheet(workbook, styles, _("Overdue Aging"), headers)
        totals = [0.0] * (len(BUCKETS) + 1)
        row_number = 4
        for contract, amounts in self._overdue_rows():
            texts = [
                contract.name, contract.partner_id.name, contract.partner_id.phone or "",
                contract.project_id.name, contract.unit_id.code,
            ]
            for column, value in enumerate(texts):
                sheet.write_string(row_number, column, value or "", styles["text"])
            values = amounts + [sum(amounts)]
            for offset, value in enumerate(values):
                sheet.write_number(row_number, len(texts) + offset, value, styles["money"])
                totals[offset] += value
            row_number += 1
        sheet.write(row_number, 0, _("Total"), styles["total"])
        for column in range(1, 5):
            sheet.write_blank(row_number, column, None, styles["total"])
        for offset, value in enumerate(totals):
            sheet.write_number(row_number, 5 + offset, value, styles["total"])

    def _write_units(self, workbook, styles):
        units = self.env["re.unit"].search(self._scope())
        state_labels = dict(self.env["re.unit"]._fields["state"]._description_selection(self.env))
        type_labels = dict(
            self.env["re.unit"]._fields["unit_type"]._description_selection(self.env)
        )

        headers = [_("Project"), _("Status"), _("Units"), _("Area (m²)"), _("Value")]
        summary = self._add_sheet(workbook, styles, _("Summary"), headers)
        row_number = 4
        for project in units.project_id.sorted("name"):
            for state, label in state_labels.items():
                subset = units.filtered(lambda u: u.project_id == project and u.state == state)
                if not subset:
                    continue
                summary.write_string(row_number, 0, project.name, styles["text"])
                summary.write_string(row_number, 1, label, styles["text"])
                summary.write_number(row_number, 2, len(subset), styles["text"])
                summary.write_number(row_number, 3, sum(subset.mapped("area")), styles["money"])
                summary.write_number(row_number, 4, sum(subset.mapped("price")), styles["money"])
                row_number += 1

        contracts = self.env["re.contract"].search(
            self._scope() & Domain("state", "in", ["active", "delivered", "closed"])
        )
        owners = {c.unit_id.id: c for c in contracts}
        headers = [
            _("Unit"), _("Project"), _("Building"), _("Floor"), _("Type"), _("Area (m²)"),
            _("List Price"), _("Status"), _("Customer"), _("Contract Price"),
        ]
        sheet = self._add_sheet(workbook, styles, _("Units"), headers)
        for row_number, unit in enumerate(units, start=4):
            contract = owners.get(unit.id)
            sheet.write_string(row_number, 0, unit.code, styles["text"])
            sheet.write_string(row_number, 1, unit.project_id.name, styles["text"])
            sheet.write_string(row_number, 2, unit.building_id.name, styles["text"])
            sheet.write_number(row_number, 3, unit.floor, styles["text"])
            sheet.write_string(row_number, 4, type_labels.get(unit.unit_type, ""), styles["text"])
            sheet.write_number(row_number, 5, unit.area, styles["money"])
            sheet.write_number(row_number, 6, unit.price, styles["money"])
            sheet.write_string(row_number, 7, state_labels.get(unit.state, ""), styles["text"])
            sheet.write_string(
                row_number, 8, contract.partner_id.name if contract else "", styles["text"]
            )
            if contract:
                sheet.write_number(row_number, 9, contract.price_total, styles["money"])
            else:
                sheet.write_blank(row_number, 9, None, styles["money"])
        sheet.autofilter(3, 0, 3 + len(units), len(headers) - 1)
