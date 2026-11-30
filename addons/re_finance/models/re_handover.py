from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

ENGINEER = "re_base.group_re_engineer"


class ReHandover(models.Model):
    _name = "re.handover"
    _description = "Unit Handover"
    _inherit = ["re.access.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"
    _re_workflow_fields = ("state", "done_date")

    name = fields.Char(default="New", copy=False, readonly=True)
    contract_id = fields.Many2one(
        "re.contract", required=True, ondelete="restrict", index=True,
        domain=[("state", "=", "active")],
    )
    partner_id = fields.Many2one(related="contract_id.partner_id", store=True)
    unit_id = fields.Many2one(related="contract_id.unit_id", store=True)
    company_id = fields.Many2one(related="contract_id.company_id", store=True, index=True)
    date = fields.Date(
        string="Scheduled Date", required=True, default=fields.Date.context_today, tracking=True
    )
    done_date = fields.Date(string="Handover Date", readonly=True, copy=False)
    engineer_id = fields.Many2one(
        "res.users", string="Engineer", required=True, tracking=True,
        default=lambda self: self.env.user,
    )
    checklist_ids = fields.One2many("re.handover.line", "handover_id", string="Checklist")
    progress = fields.Float(compute="_compute_progress")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("scheduled", "Scheduled"),
            ("done", "Delivered"),
            ("cancelled", "Cancelled"),
        ],
        string="Status", default="draft", required=True, readonly=True, copy=False, tracking=True,
    )
    note = fields.Text()

    _one_open_per_contract = models.UniqueIndex(
        "(contract_id) WHERE state != 'cancelled'",
        "This contract already has a handover.",
    )

    @api.depends("checklist_ids.done")
    def _compute_progress(self):
        for handover in self:
            total = len(handover.checklist_ids)
            done = len(handover.checklist_ids.filtered("done"))
            handover.progress = 100.0 * done / total if total else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        items = self.env["re.checklist.item"].search([])
        for vals in vals_list:
            contract = self.env["re.contract"].browse(vals.get("contract_id"))
            if contract.sudo().state != "active":
                raise UserError(_("A handover can only be planned for an active contract."))
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("re.handover") or "New"
            if not vals.get("checklist_ids"):
                vals["checklist_ids"] = [
                    Command.create({"name": item.name, "sequence": item.sequence})
                    for item in items
                ]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if any(h.state in ("done", "cancelled") for h in self):
                if set(vals) & {"contract_id", "date", "engineer_id", "checklist_ids"}:
                    raise UserError(_("A closed handover cannot be modified."))
            if "contract_id" in vals:
                raise UserError(_("The contract of a handover cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_not_done(self):
        if any(h.state == "done" for h in self):
            raise UserError(_("A completed handover cannot be deleted."))

    def _check_contract_ready(self):
        for handover in self:
            contract = handover.contract_id.sudo()
            if contract.state != "active":
                raise UserError(_("The contract is not active."))
            if contract.cancellation_ids.filtered(lambda c: c.state in ("requested", "approved")):
                raise UserError(_("A cancellation request is pending on this contract."))
            if contract.overdue_count:
                raise UserError(_(
                    "Handover is blocked: contract %(contract)s has %(count)s overdue installment(s).",
                    contract=contract.name, count=contract.overdue_count,
                ))

    def action_schedule(self):
        self._re_require(ENGINEER)
        if any(h.state != "draft" for h in self):
            raise UserError(_("This operation is not allowed in the current status."))
        self._check_contract_ready()
        self.sudo().write({"state": "scheduled"})
        return True

    def action_done(self):
        self._re_require(ENGINEER)
        if any(h.state != "scheduled" for h in self):
            raise UserError(_("Schedule the handover first."))
        self._check_contract_ready()
        for handover in self:
            if not handover.checklist_ids or not all(handover.checklist_ids.mapped("done")):
                raise UserError(_("Complete every checklist item before delivering the unit."))
        for handover in self:
            today = fields.Date.context_today(self)
            handover.sudo().write({"state": "done", "done_date": today})
            handover.contract_id._mark_delivered(today)
        return True

    def action_cancel(self):
        self._re_require(ENGINEER)
        if any(h.state not in ("draft", "scheduled") for h in self):
            raise UserError(_("This operation is not allowed in the current status."))
        self.sudo().write({"state": "cancelled"})
        return True


class ReHandoverLine(models.Model):
    _name = "re.handover.line"
    _description = "Handover Checklist Line"
    _order = "sequence, id"

    handover_id = fields.Many2one("re.handover", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Item", required=True)
    done = fields.Boolean()
    note = fields.Char(string="Remarks")

    def _check_open(self, handovers):
        if not self.env.su and any(h.state in ("done", "cancelled") for h in handovers):
            raise UserError(_("A closed handover cannot be modified."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_open(lines.handover_id)
        return lines

    def write(self, vals):
        self._check_open(self.handover_id)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_open_only(self):
        self._check_open(self.handover_id)
