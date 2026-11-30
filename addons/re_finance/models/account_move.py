from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    re_contract_id = fields.Many2one(
        "re.contract", string="Property Contract", copy=False, readonly=True,
        index="btree_not_null",
    )

    def action_view_re_contract(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "re.contract",
            "res_id": self.re_contract_id.id,
            "view_mode": "form",
        }
