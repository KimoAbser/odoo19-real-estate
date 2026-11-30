from odoo import fields, models


class ReCancelReason(models.Model):
    _name = "re.cancel.reason"
    _description = "Rejection / Cancellation Reason"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
