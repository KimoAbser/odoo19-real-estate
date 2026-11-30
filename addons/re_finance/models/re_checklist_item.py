from odoo import fields, models


class ReChecklistItem(models.Model):
    _name = "re.checklist.item"
    _description = "Handover Checklist Item"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
