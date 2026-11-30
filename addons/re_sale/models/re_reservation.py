from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

ACTIVE_STATES = ("submitted", "approved", "converted")
SALES = "re_base.group_re_salesperson"
MANAGER = "re_base.group_re_sales_manager"


class ReReservation(models.Model):
    _name = "re.reservation"
    _description = "Unit Reservation"
    _inherit = ["re.access.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"
    _check_company_auto = True
    _re_workflow_fields = (
        "state", "expiry_date", "approver_id", "approval_date",
        "reason_id", "reason_note", "fee_refund_due",
    )

    name = fields.Char(default="New", copy=False, readonly=True, index=True)
    partner_id = fields.Many2one(
        "res.partner", string="Customer", required=True, tracking=True, index=True
    )
    unit_id = fields.Many2one(
        "re.unit", required=True, ondelete="restrict", tracking=True,
        index=True, check_company=True,
    )
    project_id = fields.Many2one(related="unit_id.project_id", store=True)
    company_id = fields.Many2one(related="unit_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    unit_price = fields.Monetary(related="unit_id.price", string="Unit Price")
    user_id = fields.Many2one(
        "res.users", string="Salesperson", required=True, tracking=True,
        default=lambda self: self.env.user,
    )
    date = fields.Date(required=True, default=fields.Date.context_today)
    fee = fields.Monetary(
        string="Reservation Fee", tracking=True,
        default=lambda self: self.env.company.re_default_reservation_fee,
    )
    expiry_date = fields.Date(copy=False, readonly=True, tracking=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Waiting Approval"),
            ("approved", "Approved"),
            ("converted", "Converted to Contract"),
            ("rejected", "Rejected"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        string="Status", default="draft", required=True, readonly=True,
        copy=False, index=True, tracking=True,
    )
    approver_id = fields.Many2one("res.users", string="Approved By", copy=False, readonly=True)
    approval_date = fields.Datetime(copy=False, readonly=True)
    reason_id = fields.Many2one("re.cancel.reason", string="Reason", copy=False, readonly=True)
    reason_note = fields.Text(string="Reason Details", copy=False, readonly=True)
    fee_refund_due = fields.Boolean(
        string="Fee to Refund", copy=False, readonly=True, tracking=True,
        help="Set when an approved reservation ends without an active contract.",
    )
    contract_ids = fields.One2many("re.contract", "reservation_id", string="Contracts")
    contract_count = fields.Integer(compute="_compute_contract_count")

    # Database level guarantee: two concurrent users cannot hold the same unit.
    _one_active_per_unit = models.UniqueIndex(
        "(unit_id) WHERE state IN ('submitted', 'approved', 'converted')",
        "This unit already has an active reservation.",
    )
    _fee_positive = models.Constraint(
        "CHECK(fee >= 0)", "The reservation fee cannot be negative."
    )

    @api.depends("contract_ids")
    def _compute_contract_count(self):
        for reservation in self:
            reservation.contract_count = len(reservation.contract_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("re.reservation") or "New"
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if {"partner_id", "unit_id", "fee", "date"} & set(vals):
                if any(r.state != "draft" for r in self):
                    raise UserError(_("Only draft reservations can be modified."))
            if "user_id" in vals:
                self._re_require(MANAGER)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(r.state != "draft" for r in self):
            raise UserError(_("Only draft reservations can be deleted."))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _check_state(self, *states):
        if any(r.state not in states for r in self):
            raise UserError(_("This operation is not allowed in the current status."))

    def _check_owner_or_manager(self):
        self._re_require(SALES)
        if not self._re_has_role(MANAGER):
            if any(r.user_id != self.env.user for r in self):
                raise AccessError(_("You can only work on your own documents."))

    def _check_unit_free(self):
        for reservation in self:
            if reservation.unit_id.state != "available":
                raise UserError(_("Unit %s is not available.", reservation.unit_id.code))
            other = self.sudo().search_count([
                ("unit_id", "=", reservation.unit_id.id),
                ("state", "in", ACTIVE_STATES),
                ("id", "!=", reservation.id),
            ])
            if other:
                raise UserError(_(
                    "Unit %s already has an active reservation.", reservation.unit_id.code
                ))

    def action_submit(self):
        self._check_owner_or_manager()
        self._check_state("draft")
        for reservation in self:
            reservation._check_unit_free()
            # Flush at once so the unique index is checked for each reservation.
            reservation.sudo().write({"state": "submitted"})
            reservation.sudo().flush_recordset(["state"])
            reservation._re_schedule_approval(MANAGER, _("Reservation waiting for approval"))
        return True

    def action_approve(self):
        self._re_require(MANAGER)
        self._check_state("submitted")
        today = fields.Date.context_today(self)
        for reservation in self:
            if reservation.unit_id.state != "available":
                raise UserError(_("Unit %s is not available.", reservation.unit_id.code))
            days = reservation.company_id.sudo().re_reservation_days
            reservation.sudo().write({
                "state": "approved",
                "approver_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
                "expiry_date": today + timedelta(days=days),
            })
            reservation.unit_id._re_set_state("reserved")
            reservation.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        return True

    def action_reject(self):
        self._re_require(MANAGER)
        self._check_state("submitted")
        return self._open_reason_wizard("reject")

    def action_cancel(self):
        self._check_owner_or_manager()
        self._check_state("draft", "submitted", "approved")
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

    def _do_reject(self, reason, note=None):
        self._re_require(MANAGER)
        self._check_state("submitted")
        self._close("rejected", reason, note)

    def _do_cancel(self, reason, note=None):
        self._check_owner_or_manager()
        self._check_state("draft", "submitted", "approved")
        self._close("cancelled", reason, note)

    def _close(self, state, reason=None, note=None):
        """End a reservation and free its unit. Callers check permissions."""
        for reservation in self:
            was_approved = reservation.state in ("approved", "converted")
            reservation.sudo().write({
                "state": state,
                "reason_id": reason.id if reason else False,
                "reason_note": note,
                "fee_refund_due": was_approved and reservation.fee > 0,
            })
            if was_approved and reservation.unit_id.state in ("reserved", "sold"):
                reservation.unit_id._re_set_state("available")
            reservation.sudo().activity_unlink(["mail.mail_activity_data_todo"])

    def action_create_contract(self):
        self.ensure_one()
        self._check_owner_or_manager()
        self._check_state("approved")
        if self.expiry_date and self.expiry_date < fields.Date.context_today(self):
            raise UserError(_("This reservation has expired."))
        contract = self.env["re.contract"].sudo().create({
            "reservation_id": self.id,
            "user_id": self.user_id.id,
            "list_price": self.unit_id.price,
        })
        self.sudo().write({"state": "converted"})
        return {
            "type": "ir.actions.act_window",
            "res_model": "re.contract",
            "res_id": contract.id,
            "view_mode": "form",
        }

    def action_view_contracts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("re_sale.action_re_contract")
        action["domain"] = [("reservation_id", "=", self.id)]
        return action

    def _re_schedule_approval(self, group_xmlid, summary):
        for reservation in self:
            self._re_schedule_activity_on(reservation, group_xmlid, summary)

    @api.model
    def _re_schedule_activity_on(self, record, group_xmlid, summary):
        """Create a to-do for one user of ``group_xmlid`` able to approve ``record``."""
        group = self.env.ref(group_xmlid).sudo()
        root = self.env.ref("base.user_root")

        def eligible(user):
            return user != root and not user.share and record.company_id in user.company_ids

        candidates = group.user_ids.filtered(eligible) or group.all_user_ids.filtered(eligible)
        if candidates:
            record.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=candidates.sorted("id")[-1].id,
                summary=summary,
            )

    @api.model
    def _cron_expire_reservations(self):
        today = fields.Date.context_today(self)
        expired = self.search([("state", "=", "approved"), ("expiry_date", "<", today)])
        expired._close("expired")
        for reservation in expired:
            reservation.message_post(body=_("The reservation expired and the unit is available again."))
        return True
