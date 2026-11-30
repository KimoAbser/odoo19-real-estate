from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _re_statement_data(self):
        """Contracts of the customer visible to the current user, with totals."""
        self.ensure_one()
        contracts = self.env["re.contract"].search(
            [
                ("partner_id", "=", self.id),
                ("state", "in", ["active", "delivered", "closed"]),
                ("company_id", "=", self.env.company.id),
            ],
            order="date, id",
        )
        lines = contracts.installment_ids.filtered(lambda line: not line.cancelled)
        return {
            "contracts": contracts,
            "total": sum(lines.mapped("amount")),
            "paid": sum(lines.mapped("amount_paid")),
            "residual": sum(lines.mapped("amount_residual")),
            "overdue": sum(lines.filtered("is_overdue").mapped("amount_residual")),
        }
