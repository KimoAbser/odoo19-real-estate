from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..models.re_unit import UNIT_TYPES

MAX_UNITS = 1000


class ReUnitGenerate(models.TransientModel):
    _name = "re.unit.generate"
    _description = "Bulk Unit Generation"

    building_id = fields.Many2one("re.building", required=True)
    currency_id = fields.Many2one(related="building_id.company_id.currency_id")
    floor_from = fields.Integer(string="From Floor", default=1, required=True)
    floor_to = fields.Integer(string="To Floor", default=5, required=True)
    units_per_floor = fields.Integer(default=4, required=True)
    unit_type = fields.Selection(UNIT_TYPES, default="apartment", required=True)
    bedrooms = fields.Integer(default=3)
    area = fields.Float(string="Area (m²)", default=120.0, required=True)
    base_price = fields.Monetary(string="Price on First Generated Floor", required=True)
    floor_increment = fields.Monetary(string="Price Increase per Floor")
    unit_count = fields.Integer(string="Units to Create", compute="_compute_unit_count")

    @api.depends("floor_from", "floor_to", "units_per_floor")
    def _compute_unit_count(self):
        for wizard in self:
            floors = max(wizard.floor_to - wizard.floor_from + 1, 0)
            wizard.unit_count = floors * max(wizard.units_per_floor, 0)

    @api.constrains("floor_from", "floor_to", "units_per_floor", "area", "base_price")
    def _check_values(self):
        for wizard in self:
            if wizard.floor_to < wizard.floor_from:
                raise ValidationError(_("The last floor must not be lower than the first floor."))
            if wizard.units_per_floor <= 0 or wizard.units_per_floor > 99:
                raise ValidationError(_("Units per floor must be between 1 and 99."))
            if wizard.area <= 0 or wizard.base_price < 0:
                raise ValidationError(_("The area and the price must be positive."))

    def _prepare_unit_values(self):
        self.ensure_one()
        building = self.building_id
        values = []
        for floor in range(self.floor_from, self.floor_to + 1):
            price = self.base_price + (floor - self.floor_from) * self.floor_increment
            for number in range(1, self.units_per_floor + 1):
                code = "%s-%s-%s%02d" % (
                    building.project_id.code, building.code, floor, number
                )
                values.append({
                    "code": code,
                    "building_id": building.id,
                    "floor": floor,
                    "unit_type": self.unit_type,
                    "bedrooms": self.bedrooms,
                    "area": self.area,
                    "price": price,
                })
        return values

    def action_generate(self):
        self.ensure_one()
        if self.unit_count > MAX_UNITS:
            raise UserError(_("You cannot create more than %s units at once.", MAX_UNITS))
        values = self._prepare_unit_values()
        existing = self.env["re.unit"].search([
            ("company_id", "=", self.building_id.company_id.id),
            ("code", "in", [v["code"] for v in values]),
        ])
        if existing:
            raise UserError(_(
                "These unit codes already exist: %s",
                ", ".join(existing[:10].mapped("code")),
            ))
        self.env["re.unit"].create(values)
        if self.floor_to > self.building_id.floor_count:
            self.building_id.floor_count = self.floor_to
        action = self.env["ir.actions.act_window"]._for_xml_id("re_base.action_re_unit")
        action["domain"] = [("building_id", "=", self.building_id.id)]
        return action
