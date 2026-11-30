from odoo import api, fields, models

from ..models.res_company import PENALTY_BASIS


class ReSettings(models.TransientModel):
    _inherit = "re.settings"

    re_fee_deducted = fields.Boolean(string="Deduct Reservation Fee from Down Payment")
    re_reminder_days = fields.Integer(string="Reminder Before Due Date (days)")
    re_penalty_percent = fields.Float(string="Cancellation Penalty (%)")
    re_penalty_basis = fields.Selection(PENALTY_BASIS, string="Penalty Calculated On")

    @api.model
    def _re_setting_fields(self):
        return super()._re_setting_fields() + [
            "re_fee_deducted",
            "re_reminder_days",
            "re_penalty_percent",
            "re_penalty_basis",
        ]
