import logging
from datetime import timedelta

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

_logger = logging.getLogger(__name__)

ACCOUNTANT = "re_base.group_re_accountant"
RUNNING_STATES = ("active", "delivered")


class ReInstallment(models.Model):
    _name = "re.installment"
    _description = "Contract Installment"
    _inherit = ["re.access.mixin"]
    _order = "due_date, sequence, id"

    contract_id = fields.Many2one(
        "re.contract", required=True, ondelete="cascade", index=True, readonly=True
    )
    partner_id = fields.Many2one(
        related="contract_id.partner_id", store=True, index=True
    )
    unit_id = fields.Many2one(related="contract_id.unit_id", store=True)
    project_id = fields.Many2one(related="contract_id.project_id", store=True, index=True)
    company_id = fields.Many2one(related="contract_id.company_id", store=True, index=True)
    contract_user_id = fields.Many2one(
        related="contract_id.user_id", string="Salesperson", store=True, index=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    sequence = fields.Integer(default=10, readonly=True)
    installment_type = fields.Selection(
        [
            ("reservation", "Reservation Fee"),
            ("down", "Down Payment"),
            ("installment", "Installment"),
            ("delivery", "Delivery Payment"),
        ],
        string="Type", required=True, readonly=True,
    )
    number = fields.Integer(readonly=True, aggregator=None)
    label = fields.Char(string="Description", compute="_compute_label")
    due_date = fields.Date(required=True, readonly=True, index=True)
    amount = fields.Monetary(required=True, readonly=True)
    move_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False,
        ondelete="set null", index="btree_not_null",
    )
    cancelled = fields.Boolean(readonly=True, copy=False)
    amount_paid = fields.Monetary(
        string="Paid", compute="_compute_payment", store=True, compute_sudo=True
    )
    amount_residual = fields.Monetary(
        string="Remaining", compute="_compute_payment", store=True, compute_sudo=True
    )
    payment_state = fields.Selection(
        [
            ("pending", "Not Invoiced"),
            ("invoiced", "Invoiced"),
            ("partial", "Partially Paid"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
        ],
        string="Payment Status", compute="_compute_payment", store=True, compute_sudo=True,
    )
    is_overdue = fields.Boolean(
        string="Overdue", compute="_compute_overdue", search="_search_is_overdue",
        compute_sudo=True,
    )
    days_overdue = fields.Integer(
        string="Days Late", compute="_compute_overdue", compute_sudo=True
    )
    reminder_sent = fields.Boolean(readonly=True, copy=False)
    overdue_notified = fields.Boolean(readonly=True, copy=False)

    _amount_positive = models.Constraint(
        "CHECK(amount > 0)", "An installment amount must be positive."
    )

    @api.depends("installment_type", "number")
    @api.depends_context("lang")
    def _compute_label(self):
        types = dict(self._fields["installment_type"]._description_selection(self.env))
        for line in self:
            label = types.get(line.installment_type, "")
            if line.installment_type == "installment":
                label = "%s %s" % (label, line.number)
            line.label = label

    @api.depends("contract_id.name", "installment_type", "number")
    @api.depends_context("lang")
    def _compute_display_name(self):
        for line in self:
            line.display_name = "%s - %s" % (line.contract_id.name, line.label)

    def _has_live_invoice(self):
        self.ensure_one()
        move = self.move_id
        return bool(move) and move.state != "cancel" and move.payment_state != "reversed"

    @api.depends(
        "amount", "cancelled", "move_id", "move_id.state",
        "move_id.amount_residual", "move_id.payment_state",
    )
    def _compute_payment(self):
        for line in self:
            if line.cancelled:
                state, residual, paid = "cancelled", 0.0, 0.0
            else:
                residual = line.amount
                if not line._has_live_invoice():
                    state = "pending"
                elif line.move_id.state == "draft":
                    state = "invoiced"
                elif line.move_id.payment_state in ("paid", "in_payment"):
                    state, residual = "paid", 0.0
                else:
                    residual = line.move_id.amount_residual
                    partly = line.currency_id.compare_amounts(residual, line.amount) < 0
                    state = "partial" if partly else "invoiced"
                paid = line.amount - residual
            line.payment_state = state
            line.amount_residual = residual
            line.amount_paid = paid

    @api.model
    def _overdue_domain(self, today=None):
        today = today or fields.Date.context_today(self)
        return Domain([
            ("cancelled", "=", False),
            ("due_date", "<", today),
            ("payment_state", "not in", ["paid", "cancelled"]),
        ])

    @api.depends("due_date", "payment_state", "cancelled")
    def _compute_overdue(self):
        today = fields.Date.context_today(self)
        for line in self:
            late = bool(
                not line.cancelled
                and line.due_date
                and line.due_date < today
                and line.payment_state not in ("paid", "cancelled")
            )
            line.is_overdue = late
            line.days_overdue = (today - line.due_date).days if late else 0

    def _search_is_overdue(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        domain = self._overdue_domain()
        return domain if operator == "in" else ~domain

    @api.ondelete(at_uninstall=False)
    def _unlink_only_uninvoiced(self):
        if any(line.move_id for line in self):
            raise UserError(_("Invoiced installments cannot be deleted."))

    # ------------------------------------------------------------------
    # Invoicing
    # ------------------------------------------------------------------
    def action_create_invoice(self):
        self._re_require(ACCOUNTANT)
        self.check_access("read")
        for line in self:
            if line.cancelled or line._has_live_invoice():
                raise UserError(_("%s is cancelled or already invoiced.", line.display_name))
            if line.contract_id.state not in RUNNING_STATES:
                raise UserError(_("Only installments of running contracts can be invoiced."))
        self.sudo()._create_invoices()
        return True

    def _create_invoices(self, invoice_date=None):
        """Create and post one customer invoice per installment (sudo)."""
        product = self.env.ref("re_finance.product_installment")
        today = fields.Date.context_today(self)
        moves = self.env["account.move"]
        for line in self:
            company = line.company_id
            contract = line.contract_id
            move = self.env["account.move"].sudo().with_company(company).create({
                "move_type": "out_invoice",
                "company_id": company.id,
                "partner_id": line.partner_id.id,
                "currency_id": company.currency_id.id,
                "invoice_date": invoice_date or today,
                "invoice_payment_term_id": False,
                "invoice_date_due": line.due_date,
                "invoice_origin": contract.name,
                "invoice_user_id": contract.user_id.id,
                "re_contract_id": contract.id,
                "invoice_line_ids": [Command.create({
                    "product_id": product.id,
                    "name": "%s - %s - %s" % (contract.name, line.unit_id.code, line.label),
                    "quantity": 1.0,
                    "price_unit": line.amount,
                    # Version 1 does not compute taxes: the installment is the invoice total.
                    "tax_ids": [Command.clear()],
                })],
            })
            move.action_post()
            line.sudo().write({"move_id": move.id})
            moves += move
        return moves

    def action_register_payment(self):
        self.ensure_one()
        self._re_require(ACCOUNTANT)
        if not self._has_live_invoice() or self.move_id.state != "posted":
            raise UserError(_("Create the invoice before registering a payment."))
        return self.move_id.sudo(False).action_register_payment()

    def action_view_invoice(self):
        self.ensure_one()
        self._re_require(ACCOUNTANT)
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    # ------------------------------------------------------------------
    # Scheduled actions
    # ------------------------------------------------------------------
    @api.model
    def _running_domain(self):
        """Installments of running contracts without a pending cancellation."""
        pending_cancellations = self.env["re.cancellation"].sudo().search([
            ("state", "in", ["requested", "approved"])
        ])
        return Domain([
            ("cancelled", "=", False),
            ("contract_id.state", "in", list(RUNNING_STATES)),
            ("contract_id", "not in", pending_cancellations.contract_id.ids),
        ])

    @api.model
    def _cron_invoice_due(self):
        today = fields.Date.context_today(self)
        due = self.search(
            self._running_domain() & Domain([("due_date", "<=", today), ("move_id", "=", False)])
        )
        for line in due:
            try:
                with self.env.cr.savepoint():
                    line._create_invoices()
            except Exception:
                _logger.exception("Could not invoice installment %s", line.id)
        return True

    @api.model
    def _cron_send_reminders(self):
        template = self.env.ref("re_finance.mail_template_installment_reminder")
        today = fields.Date.context_today(self)
        for company in self.env["res.company"].sudo().search([]):
            limit = today + timedelta(days=company.re_reminder_days)
            lines = self.search(self._running_domain() & Domain([
                ("company_id", "=", company.id),
                ("due_date", ">=", today),
                ("due_date", "<=", limit),
                ("payment_state", "not in", ["paid", "cancelled"]),
                ("reminder_sent", "=", False),
                ("partner_id.email", "!=", False),
            ]))
            for line in lines:
                template.send_mail(line.id)
                line.sudo().write({"reminder_sent": True})
        return True

    @api.model
    def _cron_notify_overdue(self):
        lines = self.search(
            self._running_domain() & self._overdue_domain()
            & Domain("overdue_notified", "=", False)
        )
        Reservation = self.env["re.reservation"]
        for contract in lines.contract_id:
            late = lines.filtered(lambda line: line.contract_id == contract)
            Reservation._re_schedule_activity_on(
                contract, ACCOUNTANT,
                _("%s overdue installment(s) to follow up", len(late)),
            )
            late.sudo().write({"overdue_notified": True})
        return True
