from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.schedule import build_schedule

ACCOUNTANT = "re_base.group_re_accountant"


class ReContract(models.Model):
    _inherit = "re.contract"

    state = fields.Selection(
        selection_add=[("delivered", "Delivered"), ("closed", "Closed"), ("cancelled",)],
        ondelete={"delivered": "set default", "closed": "set default"},
    )
    expected_delivery_date = fields.Date(tracking=True)
    delivery_date = fields.Date(readonly=True, copy=False)
    installment_ids = fields.One2many("re.installment", "contract_id", string="Installments")
    cancellation_ids = fields.One2many("re.cancellation", "contract_id", string="Cancellations")
    handover_ids = fields.One2many("re.handover", "contract_id", string="Handovers")
    amount_paid = fields.Monetary(
        string="Paid", compute="_compute_collection", compute_sudo=True
    )
    amount_residual = fields.Monetary(
        string="Remaining", compute="_compute_collection", compute_sudo=True
    )
    amount_overdue = fields.Monetary(
        string="Overdue", compute="_compute_collection", compute_sudo=True
    )
    overdue_count = fields.Integer(compute="_compute_collection", compute_sudo=True)
    paid_percent = fields.Float(
        string="Collected (%)", compute="_compute_collection", compute_sudo=True
    )
    invoice_count = fields.Integer(compute="_compute_invoice_count", compute_sudo=True)

    def write(self, vals):
        if not self.env.su:
            if "delivery_date" in vals:
                raise UserError(_("Workflow fields cannot be changed manually."))
            if "expected_delivery_date" in vals and any(c.state != "draft" for c in self):
                raise UserError(_("Only draft contracts can be modified."))
        return super().write(vals)

    @api.depends(
        "installment_ids.amount_paid", "installment_ids.amount_residual",
        "installment_ids.due_date", "installment_ids.payment_state",
    )
    def _compute_collection(self):
        for contract in self:
            lines = contract.installment_ids.filtered(lambda line: not line.cancelled)
            late = lines.filtered("is_overdue")
            contract.amount_paid = sum(lines.mapped("amount_paid"))
            contract.amount_residual = sum(lines.mapped("amount_residual"))
            contract.amount_overdue = sum(late.mapped("amount_residual"))
            contract.overdue_count = len(late)
            total = sum(lines.mapped("amount"))
            contract.paid_percent = 100.0 * contract.amount_paid / total if total else 0.0

    @api.depends("installment_ids.move_id")
    def _compute_invoice_count(self):
        for contract in self:
            contract.invoice_count = self.env["account.move"].sudo().search_count(
                [("re_contract_id", "=", contract.id)]
            )

    # ------------------------------------------------------------------
    # Schedule
    # ------------------------------------------------------------------
    def _prepare_installment_values(self):
        self.ensure_one()
        company = self.company_id.sudo()
        plan = self.plan_id
        fee = self.reservation_id.fee if company.re_fee_deducted else 0.0
        try:
            schedule = build_schedule(
                self.price_total,
                plan.down_percent,
                plan.delivery_percent,
                plan.installment_count,
                plan.interval_months,
                self.date,
                delivery_date=self.expected_delivery_date,
                fee=fee,
                round_amount=self.currency_id.round,
            )
        except ValueError as error:
            if str(error) == "fee":
                raise UserError(_(
                    "The reservation fee is higher than the down payment of this plan."
                )) from error
            raise UserError(_(
                "The contract price cannot be split with this payment plan."
            )) from error
        return [{
            "contract_id": self.id,
            "sequence": sequence,
            "installment_type": line["kind"],
            "number": line["number"],
            "due_date": line["due_date"],
            "amount": line["amount"],
        } for sequence, line in enumerate(schedule, start=1)]

    def _check_ready(self):
        super()._check_ready()
        for contract in self:
            contract._prepare_installment_values()

    def _activate(self):
        super()._activate()
        for contract in self:
            self.env["re.installment"].sudo().create(contract._prepare_installment_values())

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def _mark_delivered(self, date):
        """Called by the handover once every condition has been checked."""
        for contract in self:
            contract.sudo().write({"state": "delivered", "delivery_date": date})
            contract.unit_id._re_set_state("delivered")
            contract.sudo()._try_close()

    def _mark_cancelled(self, reason, note=None):
        """Called by the cancellation settlement."""
        for contract in self:
            contract.sudo().write({
                "state": "cancelled", "reason_id": reason.id, "reason_note": note,
            })
            reservation = contract.reservation_id
            reservation._close("cancelled", reason, note)
            # The fee is part of the paid amount settled by the cancellation.
            reservation.sudo().write({"fee_refund_due": False})
            contract.sudo().handover_ids.filtered(
                lambda h: h.state in ("draft", "scheduled")
            ).write({"state": "cancelled"})

    def _is_fully_paid(self):
        self.ensure_one()
        lines = self.sudo().installment_ids.filtered(lambda line: not line.cancelled)
        return bool(lines) and all(line.payment_state == "paid" for line in lines)

    def _try_close(self):
        done = self.filtered(lambda c: c.state == "delivered" and c._is_fully_paid())
        done.sudo().write({"state": "closed"})
        return done

    def action_close(self):
        self._re_require(ACCOUNTANT)
        for contract in self:
            if contract.state != "delivered" or not contract._is_fully_paid():
                raise UserError(_("Only a delivered and fully paid contract can be closed."))
        self._try_close()
        return True

    @api.model
    def _cron_close_contracts(self):
        self.search([("state", "=", "delivered")])._try_close()
        return True

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def action_invoice_due(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        due = self.installment_ids.filtered(
            lambda line: not line.cancelled and not line.move_id and line.due_date <= today
        )
        if not due:
            raise UserError(_("There is no due installment left to invoice."))
        return due.action_create_invoice()

    def _action_new_child(self, model, name):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": "form",
            "context": {"default_contract_id": self.id},
        }

    def action_request_cancellation(self):
        return self._action_new_child("re.cancellation", _("Cancellation Request"))

    def action_plan_handover(self):
        return self._action_new_child("re.handover", _("Handover"))

    def action_reschedule(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Reschedule Installments"),
            "res_model": "re.reschedule",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def action_view_invoices(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Invoices"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("re_contract_id", "=", self.id)],
            "context": {"create": False},
        }
