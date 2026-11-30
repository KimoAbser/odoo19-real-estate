from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

SALES = "re_base.group_re_salesperson"
MANAGER = "re_base.group_re_sales_manager"
GENERAL = "re_base.group_re_general_manager"


class ReContract(models.Model):
    _name = "re.contract"
    _description = "Sale Contract"
    _inherit = ["re.access.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"
    _check_company_auto = True
    _re_workflow_fields = (
        "state", "reservation_id", "list_price", "approver_id", "approval_date",
        "reason_id", "reason_note",
    )

    name = fields.Char(default="New", copy=False, readonly=True, index=True)
    reservation_id = fields.Many2one(
        "re.reservation", required=True, readonly=True, ondelete="restrict", copy=False
    )
    partner_id = fields.Many2one(
        related="reservation_id.partner_id", string="Customer", store=True, index=True
    )
    unit_id = fields.Many2one(related="reservation_id.unit_id", store=True, index=True)
    project_id = fields.Many2one(related="reservation_id.project_id", store=True, index=True)
    company_id = fields.Many2one(related="reservation_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    user_id = fields.Many2one(
        "res.users", string="Salesperson", required=True, tracking=True,
        default=lambda self: self.env.user,
    )
    date = fields.Date(string="Contract Date", required=True, default=fields.Date.context_today)
    list_price = fields.Monetary(readonly=True)
    discount = fields.Float(string="Discount (%)", tracking=True, digits=(5, 2))
    discount_amount = fields.Monetary(compute="_compute_price", store=True)
    price_total = fields.Monetary(
        string="Contract Price", compute="_compute_price", store=True, tracking=True
    )
    plan_id = fields.Many2one(
        "re.payment.plan", string="Payment Plan", tracking=True, check_company=True
    )
    approval_level = fields.Selection(
        [("none", "No Approval"), ("manager", "Sales Manager"), ("general", "General Manager")],
        string="Required Approval", compute="_compute_approval_level",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("waiting", "Waiting Approval"),
            ("active", "Active"),
            ("cancelled", "Cancelled"),
        ],
        string="Status", default="draft", required=True, readonly=True,
        copy=False, index=True, tracking=True,
    )
    approver_id = fields.Many2one("res.users", string="Approved By", copy=False, readonly=True)
    approval_date = fields.Datetime(copy=False, readonly=True)
    reason_id = fields.Many2one("re.cancel.reason", string="Reason", copy=False, readonly=True)
    reason_note = fields.Text(string="Reason Details", copy=False, readonly=True)

    _one_open_per_reservation = models.UniqueIndex(
        "(reservation_id) WHERE state != 'cancelled'",
        "This reservation already has a contract.",
    )
    _discount_range = models.Constraint(
        "CHECK(discount >= 0 AND discount < 100)",
        "The discount must be between 0 and 100.",
    )

    @api.depends("list_price", "discount")
    def _compute_price(self):
        for contract in self:
            currency = contract.currency_id or self.env.company.currency_id
            amount = currency.round(contract.list_price * contract.discount / 100.0)
            contract.discount_amount = amount
            contract.price_total = contract.list_price - amount

    @api.depends("discount", "company_id")
    def _compute_approval_level(self):
        for contract in self:
            company = (contract.company_id or self.env.company).sudo()
            discount = round(contract.discount, 2)
            if discount > company.re_discount_gm_limit:
                contract.approval_level = "general"
            elif discount > company.re_discount_manager_limit:
                contract.approval_level = "manager"
            else:
                contract.approval_level = "none"

    @api.constrains("price_total")
    def _check_price_total(self):
        for contract in self:
            if contract.price_total <= 0:
                raise ValidationError(_("The contract price must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_("Contracts are created from an approved reservation."))
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("re.contract") or "New"
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if {"discount", "plan_id", "date"} & set(vals):
                if any(c.state != "draft" for c in self):
                    raise UserError(_("Only draft contracts can be modified."))
            if "user_id" in vals:
                self._re_require(MANAGER)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unused(self):
        if any(c.state not in ("draft", "cancelled") for c in self):
            raise UserError(_("Only draft or cancelled contracts can be deleted."))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _check_state(self, *states):
        if any(c.state not in states for c in self):
            raise UserError(_("This operation is not allowed in the current status."))

    def _check_owner_or_manager(self):
        self._re_require(SALES)
        if not self._re_has_role(MANAGER):
            if any(c.user_id != self.env.user for c in self):
                raise AccessError(_("You can only work on your own documents."))

    def _check_ready(self):
        """Hook: conditions required before a contract leaves the draft status."""
        for contract in self:
            if not contract.plan_id:
                raise UserError(_("Select a payment plan first."))
            if contract.price_total <= 0:
                raise UserError(_("The contract price must be greater than zero."))

    def action_submit(self):
        self._check_owner_or_manager()
        self._check_state("draft")
        self._check_ready()
        for contract in self:
            if contract.approval_level == "none":
                contract._activate()
                continue
            contract.sudo().write({"state": "waiting", "reason_id": False, "reason_note": False})
            group = GENERAL if contract.approval_level == "general" else MANAGER
            contract.reservation_id._re_schedule_activity_on(
                contract, group, _("Contract discount waiting for approval")
            )
        return True

    def _check_approver(self):
        for contract in self:
            if contract.approval_level == "general":
                contract._re_require(GENERAL)
            else:
                contract._re_require(MANAGER)

    def action_approve(self):
        self._re_require(MANAGER)
        self._check_state("waiting")
        self._check_approver()
        self._check_ready()
        for contract in self:
            contract.sudo().write({
                "approver_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
            })
            contract._activate()
        return True

    def _activate(self):
        """Activate the contract and mark the unit sold. Callers check permissions."""
        for contract in self:
            if contract.unit_id.state != "reserved":
                raise UserError(_("Unit %s is not reserved for this contract.", contract.unit_id.code))
            contract.sudo().write({"state": "active"})
            contract.unit_id._re_set_state("sold")
            contract.sudo().activity_feedback(["mail.mail_activity_data_todo"])

    def action_reject_discount(self):
        self._re_require(MANAGER)
        self._check_state("waiting")
        self._check_approver()
        return self._open_reason_wizard("reject")

    def action_cancel(self):
        self._check_owner_or_manager()
        self._check_state("draft", "waiting")
        return self._open_reason_wizard("cancel")

    def _open_reason_wizard(self, operation):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Reason"),
            "res_model": "re.reason.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_operation": operation,
            },
        }

    def _do_reject_discount(self, reason, note=None):
        self._re_require(MANAGER)
        self._check_state("waiting")
        self._check_approver()
        self.sudo().write({"state": "draft", "reason_id": reason.id, "reason_note": note})
        self.sudo().activity_unlink(["mail.mail_activity_data_todo"])
        for contract in self:
            contract.sudo().message_post(
                body=_("Discount rejected by %(user)s: %(reason)s",
                       user=self.env.user.name, reason=reason.name)
            )

    def _do_cancel(self, reason, note=None):
        """Direct cancellation, only before the contract becomes active."""
        self._check_owner_or_manager()
        self._check_state("draft", "waiting")
        self.sudo().write({"state": "cancelled", "reason_id": reason.id, "reason_note": note})
        self.sudo().activity_unlink(["mail.mail_activity_data_todo"])
        for contract in self:
            contract.reservation_id._close("cancelled", reason, note)

    def action_view_reservation(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "re.reservation",
            "res_id": self.reservation_id.id,
            "view_mode": "form",
        }
