from odoo import api, fields, models


class ReSettings(models.TransientModel):
    """Business settings, editable by the real estate general manager.

    Odoo's standard settings screen is reserved to system administrators, so
    this small screen reads and writes the company fields declared by each
    module (see ``_re_setting_fields``).
    """

    _name = "re.settings"
    _inherit = ["re.access.mixin"]
    _description = "Real Estate Settings"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, default=lambda self: self.env.company
    )

    @api.model
    def _re_setting_fields(self):
        """Names shared by this wizard and ``res.company``. Extended by modules."""
        return []

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env.company.sudo()
        for name in self._re_setting_fields():
            if name in fields_list:
                values[name] = company[name]
        return values

    def action_save(self):
        self.ensure_one()
        self._re_require("re_base.group_re_general_manager")
        names = self._re_setting_fields()
        if names:
            self.env.company.sudo().write({name: self[name] for name in names})
        return {"type": "ir.actions.act_window_close"}
