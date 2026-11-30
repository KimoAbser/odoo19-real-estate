from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RePaymentPlan(models.Model):
    _name = "re.payment.plan"
    _description = "Payment Plan"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    down_percent = fields.Float(string="Down Payment (%)", default=10.0)
    installment_count = fields.Integer(string="Number of Installments", default=12)
    interval_months = fields.Integer(string="Months Between Installments", default=3)
    delivery_percent = fields.Float(string="Delivery Payment (%)", default=10.0)
    installment_percent = fields.Float(
        string="Paid in Installments (%)", compute="_compute_installment_percent"
    )
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.depends("down_percent", "delivery_percent")
    def _compute_installment_percent(self):
        for plan in self:
            plan.installment_percent = 100.0 - plan.down_percent - plan.delivery_percent

    @api.constrains(
        "down_percent", "delivery_percent", "installment_count", "interval_months"
    )
    def _check_values(self):
        for plan in self:
            if plan.down_percent < 0 or plan.delivery_percent < 0:
                raise ValidationError(_("Percentages cannot be negative."))
            total = round(plan.down_percent + plan.delivery_percent, 4)
            if total > 100:
                raise ValidationError(_("Down payment and delivery payment cannot exceed 100%."))
            if plan.installment_count < 0:
                raise ValidationError(_("The number of installments cannot be negative."))
            if total < 100 and plan.installment_count < 1:
                raise ValidationError(_("Add at least one installment for the remaining amount."))
            if total == 100 and plan.installment_count:
                raise ValidationError(_("Nothing is left to split: set the number of installments to zero."))
            if plan.installment_count and plan.interval_months < 1:
                raise ValidationError(_("The interval must be at least one month."))
