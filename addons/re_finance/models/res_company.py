from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

PENALTY_BASIS = [("paid", "Amount Paid"), ("price", "Contract Price")]


class ResCompany(models.Model):
    _inherit = "res.company"

    re_fee_deducted = fields.Boolean(
        string="Deduct Reservation Fee from Down Payment", default=True
    )
    re_reminder_days = fields.Integer(string="Reminder Before Due Date (days)", default=7)
    re_penalty_percent = fields.Float(string="Cancellation Penalty (%)", default=10.0)
    re_penalty_basis = fields.Selection(
        PENALTY_BASIS, string="Penalty Calculated On", default="paid", required=True
    )

    @api.constrains("re_reminder_days", "re_penalty_percent")
    def _check_re_finance_settings(self):
        for company in self:
            if company.re_reminder_days < 0:
                raise ValidationError(_("The reminder delay cannot be negative."))
            if not 0 <= company.re_penalty_percent <= 100:
                raise ValidationError(_("The penalty must be between 0 and 100%."))
