from odoo import _, api, fields, models


class ReProject(models.Model):
    _name = "re.project"
    _description = "Real Estate Project"
    _inherit = ["mail.thread", "mail.activity.mixin", "image.mixin"]
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True, tracking=True)
    code = fields.Char(required=True, tracking=True)
    city = fields.Char()
    state_id = fields.Many2one("res.country.state", string="Governorate")
    status = fields.Selection(
        [("planning", "Planning"), ("selling", "Selling"), ("completed", "Completed")],
        default="planning",
        required=True,
        tracking=True,
    )
    description = fields.Text()
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    building_ids = fields.One2many("re.building", "project_id", string="Buildings")
    unit_ids = fields.One2many("re.unit", "project_id", string="Units")
    building_count = fields.Integer(compute="_compute_counts")
    unit_count = fields.Integer(string="Units Count", compute="_compute_counts")
    available_count = fields.Integer(string="Available", compute="_compute_counts")
    reserved_count = fields.Integer(string="Reserved", compute="_compute_counts")
    sold_count = fields.Integer(string="Sold", compute="_compute_counts")
    sold_percent = fields.Float(string="Sold %", compute="_compute_counts")

    _code_company_uniq = models.Constraint(
        "unique(company_id, code)", "The project code must be unique per company."
    )

    @api.depends("building_ids", "unit_ids.state")
    def _compute_counts(self):
        for project in self:
            states = project.unit_ids.mapped("state")
            total = len(states)
            sold = len([s for s in states if s in ("sold", "delivered")])
            project.building_count = len(project.building_ids)
            project.unit_count = total
            project.available_count = states.count("available")
            project.reserved_count = states.count("reserved")
            project.sold_count = sold
            project.sold_percent = 100.0 * sold / total if total else 0.0

    def action_view_units(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_base.action_re_unit")
        action["domain"] = [("project_id", "=", self.id)]
        action["context"] = {"default_project_id": self.id}
        return action

    def action_view_buildings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Buildings"),
            "res_model": "re.building",
            "view_mode": "list,form",
            "domain": [("project_id", "=", self.id)],
            "context": {"default_project_id": self.id},
        }
