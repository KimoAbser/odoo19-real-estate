from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ReReschedule(models.TransientModel):
    _name = "re.reschedule"
    _inherit = ["re.access.mixin"]
    _description = "Reschedule Installments"

    contract_id = fields.Many2one("re.contract", required=True, readonly=True)
    currency_id = fields.Many2one(related="contract_id.currency_id")
    amount = fields.Monetary(string="Amount to Reschedule", compute="_compute_amount")
    installment_count = fields.Integer(string="Number of Installments", default=12, required=True)
    interval_months = fields.Integer(string="Months Between Installments", default=3, required=True)
    first_date = fields.Date(
        string="First Due Date", required=True,
        default=lambda self: fields.Date.context_today(self) + relativedelta(months=1),
    )

    def _lines_to_replace(self):
        self.ensure_one()
        return self.contract_id.installment_ids.filtered(
            lambda line: line.installment_type == "installment" and not line.cancelled and not line.move_id
        )

    @api.depends("contract_id")
    def _compute_amount(self):
        for wizard in self:
            wizard.amount = sum(wizard._lines_to_replace().mapped("amount")) \
                if wizard.contract_id else 0.0

    @api.constrains("installment_count", "interval_months")
    def _check_values(self):
        for wizard in self:
            if not 1 <= wizard.installment_count <= 360 or wizard.interval_months < 1:
                raise ValidationError(_("Enter a valid number of installments and interval."))

    def action_apply(self):
        self.ensure_one()
        self._re_require("re_base.group_re_accountant", "re_base.group_re_sales_manager")
        self.contract_id.check_access("read")
        contract = self.contract_id.sudo()
        if contract.state != "active":
            raise UserError(_("Only active contracts can be rescheduled."))
        old = self.sudo()._lines_to_replace()
        if not old:
            raise UserError(_("There is no uninvoiced installment to reschedule."))
        total = sum(old.mapped("amount"))
        currency = contract.currency_id
        count = self.installment_count
        each = currency.round(total / count)
        amounts = [each] * (count - 1) + [currency.round(total - each * (count - 1))]
        if min(amounts) <= 0:
            raise UserError(_("The amount is too small for this number of installments."))
        kept = contract.installment_ids - old
        number = max(kept.filtered(lambda line: line.installment_type == "installment").mapped("number"),
                     default=0)
        sequence = min(old.mapped("sequence"))
        old.unlink()
        self.env["re.installment"].sudo().create([{
            "contract_id": contract.id,
            "sequence": sequence + index,
            "installment_type": "installment",
            "number": number + index + 1,
            "due_date": self.first_date + relativedelta(months=self.interval_months * index),
            "amount": amount,
        } for index, amount in enumerate(amounts)])
        contract.message_post(body=_(
            "Installments rescheduled by %(user)s: %(count)s installment(s) from %(date)s.",
            user=self.env.user.name, count=count,
            date=fields.Date.to_string(self.first_date),
        ))
        return {"type": "ir.actions.act_window_close"}
