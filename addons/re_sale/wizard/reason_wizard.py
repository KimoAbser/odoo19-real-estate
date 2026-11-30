from odoo import _, fields, models
from odoo.exceptions import UserError

# Only these (model, operation) pairs can be triggered by the wizard. Each
# target method checks the user's role itself.
ACTIONS = {
    ("re.reservation", "reject"): "_do_reject",
    ("re.reservation", "cancel"): "_do_cancel",
    ("re.contract", "reject"): "_do_reject_discount",
    ("re.contract", "cancel"): "_do_cancel",
}


class ReReasonWizard(models.TransientModel):
    _name = "re.reason.wizard"
    _description = "Rejection / Cancellation Reason"

    res_model = fields.Char(required=True, readonly=True)
    res_id = fields.Integer(required=True, readonly=True)
    operation = fields.Selection(
        [("reject", "Reject"), ("cancel", "Cancel")], required=True, readonly=True
    )
    reason_id = fields.Many2one("re.cancel.reason", string="Reason", required=True)
    note = fields.Text(string="Details")

    def action_confirm(self):
        self.ensure_one()
        method = ACTIONS.get((self.res_model, self.operation))
        if not method:
            raise UserError(_("This operation is not supported."))
        record = self.env[self.res_model].browse(self.res_id).exists()
        if not record:
            raise UserError(_("The document no longer exists."))
        record.check_access("read")
        getattr(record, method)(self.reason_id, self.note)
        return {"type": "ir.actions.act_window_close"}
