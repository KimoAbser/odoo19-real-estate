from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .res_company import PENALTY_BASIS

SALES = "re_base.group_re_salesperson"
MANAGER = "re_base.group_re_sales_manager"
ACCOUNTANT = "re_base.group_re_accountant"


class ReCancellation(models.Model):
    _name = "re.cancellation"
    _description = "Contract Cancellation"
    _inherit = ["re.access.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"
    _re_workflow_fields = (
        "state", "approver_id", "settlement_date", "settled_paid", "settled_penalty",
        "penalty_move_id", "rejection_note",
    )

    name = fields.Char(default="New", copy=False, readonly=True)
    contract_id = fields.Many2one(
        "re.contract", required=True, ondelete="restrict", index=True,
        domain=[("state", "=", "active")],
    )
    partner_id = fields.Many2one(related="contract_id.partner_id", store=True)
    unit_id = fields.Many2one(related="contract_id.unit_id", store=True)
    company_id = fields.Many2one(related="contract_id.company_id", store=True, index=True)
    contract_user_id = fields.Many2one(
        related="contract_id.user_id", string="Salesperson", store=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(string="Request Date", required=True, default=fields.Date.context_today)
    reason_id = fields.Many2one("re.cancel.reason", string="Reason", required=True, tracking=True)
    note = fields.Text(string="Details")
    penalty_percent = fields.Float(
        string="Penalty (%)", tracking=True,
        default=lambda self: self.env.company.re_penalty_percent,
    )
    penalty_basis = fields.Selection(
        PENALTY_BASIS, string="Penalty On", required=True, tracking=True,
        default=lambda self: self.env.company.re_penalty_basis,
    )
    settled_paid = fields.Monetary(readonly=True, copy=False)
    settled_penalty = fields.Monetary(readonly=True, copy=False)
    amount_paid = fields.Monetary(compute="_compute_amounts", compute_sudo=True)
    penalty_amount = fields.Monetary(compute="_compute_amounts", compute_sudo=True)
    refund_amount = fields.Monetary(
        string="Amount to Refund", compute="_compute_amounts", compute_sudo=True
    )
    state = fields.Selection(
        [
            ("requested", "Requested"),
            ("approved", "Approved"),
            ("done", "Settled"),
            ("rejected", "Rejected"),
        ],
        string="Status", default="requested", required=True, readonly=True, copy=False,
        tracking=True,
    )
    approver_id = fields.Many2one("res.users", string="Approved By", readonly=True, copy=False)
    settlement_date = fields.Date(readonly=True, copy=False)
    rejection_note = fields.Text(string="Rejection Reason", readonly=True, copy=False)
    penalty_move_id = fields.Many2one(
        "account.move", string="Penalty Invoice", readonly=True, copy=False
    )

    _one_open_per_contract = models.UniqueIndex(
        "(contract_id) WHERE state != 'rejected'",
        "This contract already has a cancellation request.",
    )
    _penalty_range = models.Constraint(
        "CHECK(penalty_percent >= 0 AND penalty_percent <= 100)",
        "The penalty must be between 0 and 100%.",
    )

    @api.depends(
        "state", "penalty_percent", "penalty_basis", "settled_paid", "settled_penalty",
        "contract_id.price_total", "contract_id.installment_ids.amount_paid",
    )
    def _compute_amounts(self):
        for request in self:
            if request.state == "done":
                paid, penalty = request.settled_paid, request.settled_penalty
            else:
                contract = request.contract_id
                paid = sum(contract.installment_ids.mapped("amount_paid"))
                base = paid if request.penalty_basis == "paid" else contract.price_total
                currency = request.currency_id or self.env.company.currency_id
                # The penalty never exceeds what the customer has paid.
                penalty = min(currency.round(base * request.penalty_percent / 100.0), paid)
            request.amount_paid = paid
            request.penalty_amount = penalty
            request.refund_amount = paid - penalty

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            self._re_require(SALES, ACCOUNTANT)
        for vals in vals_list:
            contract = self.env["re.contract"].browse(vals.get("contract_id"))
            contract.check_access("read")
            if contract.sudo().state != "active":
                raise UserError(_("Only an active contract can be cancelled through a request."))
            if not self._re_has_role(MANAGER):
                company = contract.sudo().company_id
                wanted = (
                    vals.get("penalty_percent", company.re_penalty_percent),
                    vals.get("penalty_basis", company.re_penalty_basis),
                )
                if wanted != (company.re_penalty_percent, company.re_penalty_basis):
                    raise AccessError(_("Only a sales manager can change the penalty."))
                vals.update(penalty_percent=wanted[0], penalty_basis=wanted[1])
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("re.cancellation") or "New"
        requests = super().create(vals_list)
        for request in requests:
            self.env["re.reservation"]._re_schedule_activity_on(
                request, MANAGER, _("Cancellation request waiting for approval")
            )
        return requests

    def write(self, vals):
        if not self.env.su:
            if "contract_id" in vals:
                raise UserError(_("The contract of a request cannot be changed."))
            if set(vals) & {"penalty_percent", "penalty_basis"}:
                self._re_require(MANAGER)
            if set(vals) & {"penalty_percent", "penalty_basis", "reason_id", "date", "note"}:
                if any(r.state != "requested" for r in self):
                    raise UserError(_("Only pending requests can be modified."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_requested(self):
        if any(r.state != "requested" for r in self):
            raise UserError(_("Only pending requests can be deleted."))

    def _check_state(self, *states):
        if any(r.state not in states for r in self):
            raise UserError(_("This operation is not allowed in the current status."))

    def action_approve(self):
        self._re_require(MANAGER)
        self._check_state("requested")
        for request in self:
            request.sudo().write({"state": "approved", "approver_id": self.env.user.id})
            request.sudo().activity_feedback(["mail.mail_activity_data_todo"])
            self.env["re.reservation"]._re_schedule_activity_on(
                request, ACCOUNTANT, _("Cancellation waiting for accounting settlement")
            )
        return True

    def action_reject(self):
        self._re_require(MANAGER)
        self._check_state("requested", "approved")
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Reject Cancellation"),
            "res_model": "re.cancellation.reject",
            "view_mode": "form",
            "target": "new",
            "context": {"default_cancellation_id": self.id},
        }

    def _do_reject(self, note):
        self._re_require(MANAGER)
        self._check_state("requested", "approved")
        self.sudo().write({"state": "rejected", "rejection_note": note})
        self.sudo().activity_unlink(["mail.mail_activity_data_todo"])

    def action_settle(self):
        self._re_require(ACCOUNTANT)
        self._check_state("approved")
        for request in self:
            request.sudo()._settle()
        return True

    def _settle(self):
        """Reverse the invoices, bill the penalty and release the unit (sudo)."""
        self.ensure_one()
        contract = self.contract_id
        if contract.state != "active":
            raise UserError(_("The contract is not active."))
        paid, penalty = self.amount_paid, self.penalty_amount
        today = fields.Date.context_today(self)
        lines = contract.installment_ids.filtered(lambda line: not line.cancelled)

        moves = lines.move_id.filtered(
            lambda m: m.state != "cancel" and m.payment_state != "reversed"
        )
        moves.filtered(lambda m: m.state == "draft").button_cancel()
        posted = moves.filtered(lambda m: m.state == "posted")
        receivable = posted.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        # Money already received: free it from the invoices before they are reversed.
        payment_lines = receivable.matched_credit_ids.credit_move_id
        if posted:
            posted._reverse_moves(
                [{
                    "date": today,
                    "invoice_date": today,
                    "re_contract_id": contract.id,
                    "ref": _("Cancellation %(request)s of %(invoice)s",
                             request=self.name, invoice=move.name),
                } for move in posted],
                cancel=True,
            )

        penalty_move = self.env["account.move"]
        if not self.currency_id.is_zero(penalty):
            product = self.env.ref("re_finance.product_penalty")
            penalty_move = penalty_move.with_company(self.company_id).create({
                "move_type": "out_invoice",
                "company_id": self.company_id.id,
                "partner_id": self.partner_id.id,
                "currency_id": self.currency_id.id,
                "invoice_date": today,
                "invoice_payment_term_id": False,
                "invoice_date_due": today,
                "invoice_origin": contract.name,
                "re_contract_id": contract.id,
                "invoice_line_ids": [Command.create({
                    "product_id": product.id,
                    "name": _("Cancellation penalty - %s", contract.name),
                    "quantity": 1.0,
                    "price_unit": penalty,
                    "tax_ids": [Command.clear()],
                })],
            })
            penalty_move.action_post()
            # Settle the penalty from the money the customer already paid.
            for line in penalty_move.line_ids.filtered(
                lambda line: line.account_id.account_type == "asset_receivable"
            ):
                credits = payment_lines.filtered(
                    lambda line: not line.reconciled and line.account_id == line.account_id
                )
                if credits:
                    (line + credits).reconcile()

        lines.write({"cancelled": True})
        self.write({
            "state": "done",
            "settlement_date": today,
            "settled_paid": paid,
            "settled_penalty": penalty,
            "penalty_move_id": penalty_move.id,
        })
        contract._mark_cancelled(self.reason_id, self.note)
        self.activity_feedback(["mail.mail_activity_data_todo"])
        self.message_post(body=_(
            "Settlement done. Amount to refund to the customer: %(amount)s %(currency)s",
            amount="{:,.2f}".format(paid - penalty), currency=self.currency_id.name,
        ))


class ReCancellationReject(models.TransientModel):
    _name = "re.cancellation.reject"
    _description = "Reject a Cancellation Request"

    cancellation_id = fields.Many2one("re.cancellation", required=True, readonly=True)
    note = fields.Text(string="Rejection Reason", required=True)

    def action_confirm(self):
        self.ensure_one()
        self.cancellation_id.check_access("read")
        self.cancellation_id._do_reject(self.note)
        return {"type": "ir.actions.act_window_close"}
