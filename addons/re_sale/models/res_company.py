from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    re_reservation_days = fields.Integer(string="Reservation Validity (days)", default=7)
    re_discount_manager_limit = fields.Float(
        string="Discount Without Approval (%)", default=5.0
    )
    re_discount_gm_limit = fields.Float(
        string="Sales Manager Discount Limit (%)", default=10.0
    )
    re_default_reservation_fee = fields.Monetary(string="Default Reservation Fee")

    @api.constrains(
        "re_reservation_days", "re_discount_manager_limit", "re_discount_gm_limit"
    )
    def _check_re_sale_settings(self):
        for company in self:
            if company.re_reservation_days < 1:
                raise ValidationError(_("A reservation must stay valid for at least one day."))
            if not 0 <= company.re_discount_manager_limit <= company.re_discount_gm_limit <= 100:
                raise ValidationError(_(
                    "Discount limits must be between 0 and 100, and the first limit "
                    "cannot exceed the sales manager limit."
                ))
