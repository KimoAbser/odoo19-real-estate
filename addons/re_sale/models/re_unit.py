from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ReUnit(models.Model):
    _inherit = "re.unit"

    reservation_ids = fields.One2many("re.reservation", "unit_id", string="Reservations")
    contract_ids = fields.One2many("re.contract", "unit_id", string="Contracts")
    reservation_count = fields.Integer(compute="_compute_sale_counts")
    contract_count = fields.Integer(compute="_compute_sale_counts")

    @api.depends_context("uid")
    @api.depends("reservation_ids", "contract_ids")
    def _compute_sale_counts(self):
        # search_count applies the record rules of the current user.
        for unit in self:
            domain = [("unit_id", "=", unit.id)]
            unit.reservation_count = self.env["re.reservation"].search_count(domain)
            unit.contract_count = self.env["re.contract"].search_count(domain)

    def action_reserve(self):
        self.ensure_one()
        if self.state != "available":
            raise UserError(_("Unit %s is not available.", self.code))
        return {
            "type": "ir.actions.act_window",
            "name": _("New Reservation"),
            "res_model": "re.reservation",
            "view_mode": "form",
            "context": {"default_unit_id": self.id},
        }

    def action_view_reservations(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_sale.action_re_reservation")
        action["domain"] = [("unit_id", "=", self.id)]
        action["context"] = {"default_unit_id": self.id}
        return action

    def action_view_contracts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_sale.action_re_contract")
        action["domain"] = [("unit_id", "=", self.id)]
        return action
