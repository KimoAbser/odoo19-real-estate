from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

UNIT_TYPES = [
    ("apartment", "Apartment"),
    ("duplex", "Duplex"),
    ("villa", "Villa"),
    ("shop", "Shop"),
    ("office", "Office"),
]


class ReUnit(models.Model):
    _name = "re.unit"
    _description = "Real Estate Unit"
    _inherit = ["re.access.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "project_id, building_id, floor, code, id"
    _rec_name = "code"
    _check_company_auto = True
    _re_workflow_fields = ("state",)

    code = fields.Char(required=True, copy=False, tracking=True)
    building_id = fields.Many2one(
        "re.building", required=True, ondelete="restrict", index=True, check_company=True
    )
    project_id = fields.Many2one(
        related="building_id.project_id", store=True, index=True
    )
    company_id = fields.Many2one(
        related="building_id.company_id", store=True, index=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    floor = fields.Integer(aggregator=None)
    unit_type = fields.Selection(
        UNIT_TYPES, string="Type", default="apartment", required=True
    )
    bedrooms = fields.Integer(aggregator=None)
    area = fields.Float(string="Area (m²)", digits=(12, 2), tracking=True)
    price = fields.Monetary(tracking=True)
    price_per_meter = fields.Monetary(
        string="Price / m²", compute="_compute_price_per_meter", store=True, aggregator="avg"
    )
    state = fields.Selection(
        [
            ("available", "Available"),
            ("reserved", "Reserved"),
            ("sold", "Sold"),
            ("delivered", "Delivered"),
        ],
        string="Status",
        default="available",
        required=True,
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
        group_expand=True,
    )
    note = fields.Text()

    _code_company_uniq = models.Constraint(
        "unique(company_id, code)", "The unit code must be unique per company."
    )
    _price_positive = models.Constraint(
        "CHECK(price >= 0)", "The unit price cannot be negative."
    )

    @api.depends("price", "area")
    def _compute_price_per_meter(self):
        for unit in self:
            unit.price_per_meter = unit.price / unit.area if unit.area else 0.0

    @api.constrains("area")
    def _check_area(self):
        for unit in self:
            if unit.area <= 0:
                raise ValidationError(_("The unit area must be greater than zero."))

    def _re_set_state(self, state):
        """Workflow helper: only called by business methods."""
        self.sudo().write({"state": state})

    @api.ondelete(at_uninstall=False)
    def _unlink_only_available(self):
        if any(unit.state != "available" for unit in self):
            raise UserError(_("Only available units can be deleted."))
