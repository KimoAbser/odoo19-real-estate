from odoo import api, fields, models


class ReSettings(models.TransientModel):
    _inherit = "re.settings"

    currency_id = fields.Many2one(related="company_id.currency_id")
    re_reservation_days = fields.Integer(string="Reservation Validity (days)")
    re_discount_manager_limit = fields.Float(string="Discount Without Approval (%)")
    re_discount_gm_limit = fields.Float(string="Sales Manager Discount Limit (%)")
    re_default_reservation_fee = fields.Monetary(string="Default Reservation Fee")

    @api.model
    def _re_setting_fields(self):
        return super()._re_setting_fields() + [
            "re_reservation_days",
            "re_discount_manager_limit",
            "re_discount_gm_limit",
            "re_default_reservation_fee",
        ]
