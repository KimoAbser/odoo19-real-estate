from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    re_reservation_count = fields.Integer(
        compute="_compute_re_counts",
        groups="re_base.group_re_salesperson,re_base.group_re_accountant,re_base.group_re_engineer",
    )
    re_contract_count = fields.Integer(
        compute="_compute_re_counts",
        groups="re_base.group_re_salesperson,re_base.group_re_accountant,re_base.group_re_engineer",
    )

    @api.depends_context("uid")
    def _compute_re_counts(self):
        for partner in self:
            domain = [("partner_id", "=", partner.id)]
            partner.re_reservation_count = self.env["re.reservation"].search_count(domain)
            partner.re_contract_count = self.env["re.contract"].search_count(domain)

    def action_view_re_reservations(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_sale.action_re_reservation")
        action["domain"] = [("partner_id", "=", self.id)]
        action["context"] = {"default_partner_id": self.id}
        return action

    def action_view_re_contracts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_sale.action_re_contract")
        action["domain"] = [("partner_id", "=", self.id)]
        return action
