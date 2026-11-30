from odoo import _, api, models
from odoo.exceptions import AccessError


class ReAccessMixin(models.AbstractModel):
    """Server side protection for workflow driven documents.

    Hiding a button is not a security measure: methods can be called through
    RPC. Every workflow method checks the role with ``_re_require`` and the
    workflow fields listed in ``_re_workflow_fields`` can only be written by
    those methods (which write with ``sudo``).
    """

    _name = "re.access.mixin"
    _description = "Real Estate Access Helpers"

    # Fields that only the workflow methods may set.
    _re_workflow_fields = ()

    def _re_has_role(self, *groups):
        """True if the current user has at least one of the given groups."""
        if self.env.su:
            return True
        return any(self.env.user.has_group(group) for group in groups)

    def _re_require(self, *groups):
        if not self._re_has_role(*groups):
            raise AccessError(_("You are not allowed to perform this operation."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            defaults = self.default_get(list(self._re_workflow_fields))
            for vals in vals_list:
                for name in self._re_workflow_fields:
                    if name in vals and vals[name] not in (False, defaults.get(name)):
                        raise AccessError(_("Workflow fields cannot be set manually."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and set(vals) & set(self._re_workflow_fields):
            raise AccessError(_("Workflow fields cannot be changed manually."))
        return super().write(vals)
