from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ReBuilding(models.Model):
    _name = "re.building"
    _description = "Real Estate Building"
    _order = "project_id, name, id"
    _check_company_auto = True

    name = fields.Char(required=True)
    code = fields.Char(required=True)
    project_id = fields.Many2one(
        "re.project", required=True, ondelete="restrict", index=True, check_company=True
    )
    company_id = fields.Many2one(
        related="project_id.company_id", store=True, index=True
    )
    floor_count = fields.Integer(string="Floors", default=1)
    unit_ids = fields.One2many("re.unit", "building_id", string="Units")
    unit_count = fields.Integer(string="Units Count", compute="_compute_unit_count")

    _code_project_uniq = models.Constraint(
        "unique(project_id, code)", "The building code must be unique per project."
    )

    @api.depends("unit_ids")
    def _compute_unit_count(self):
        for building in self:
            building.unit_count = len(building.unit_ids)

    @api.depends("name", "project_id.name")
    def _compute_display_name(self):
        for building in self:
            parts = [building.project_id.name, building.name]
            building.display_name = " / ".join(p for p in parts if p)

    @api.constrains("floor_count")
    def _check_floor_count(self):
        for building in self:
            if building.floor_count < 0:
                raise ValidationError(_("The number of floors cannot be negative."))

    def action_generate_units(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Generate Units"),
            "res_model": "re.unit.generate",
            "view_mode": "form",
            "target": "new",
            "context": {"default_building_id": self.id},
        }
