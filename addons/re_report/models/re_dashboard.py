from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

SOLD_CONTRACTS = ["active", "delivered", "closed"]
EXPIRY_WINDOW_DAYS = 3
MONTHS = 6


class ReDashboard(models.AbstractModel):
    _name = "re.dashboard"
    _description = "Real Estate Dashboard"

    @api.model
    def _check_dashboard_access(self):
        user = self.env.user
        if not (
            self.env.su
            or user.has_group("re_base.group_re_sales_manager")
            or user.has_group("re_base.group_re_accountant")
        ):
            raise AccessError(_("You are not allowed to see the real estate dashboard."))

    @api.model
    def get_data(self, project_id=False):
        """All the dashboard figures for the current company."""
        self._check_dashboard_access()
        company = self.env.company
        today = fields.Date.context_today(self)
        base = Domain("company_id", "=", company.id)
        scope = base & Domain("project_id", "=", project_id) if project_id else base

        Unit = self.env["re.unit"]
        Contract = self.env["re.contract"]
        Installment = self.env["re.installment"]
        Reservation = self.env["re.reservation"]

        states = dict.fromkeys(["available", "reserved", "sold", "delivered"], 0)
        for state, count in Unit._read_group(scope, ["state"], ["__count"]):
            states[state] = count
        total_units = sum(states.values())
        sold_units = states["sold"] + states["delivered"]

        sold_domain = scope & Domain("state", "in", SOLD_CONTRACTS)
        [(sales_value, contract_count)] = Contract._read_group(
            sold_domain, [], ["price_total:sum", "__count"]
        )

        live = scope & Domain("cancelled", "=", False)
        [(collected_total,)] = Installment._read_group(live, [], ["amount_paid:sum"])
        [(due_amount, due_residual)] = Installment._read_group(
            live & Domain("due_date", "<=", today), [],
            ["amount:sum", "amount_residual:sum"],
        )
        due_amount = due_amount or 0.0
        collected_due = due_amount - (due_residual or 0.0)

        overdue_domain = scope & Installment._overdue_domain(today)
        [(overdue_amount, overdue_count)] = Installment._read_group(
            overdue_domain, [], ["amount_residual:sum", "__count"]
        )

        expiring_domain = scope & Domain([
            ("state", "=", "approved"),
            ("expiry_date", "<=", today + timedelta(days=EXPIRY_WINDOW_DAYS)),
        ])
        expiring = [{
            "id": r.id,
            "name": r.name,
            "customer": r.partner_id.display_name,
            "unit": r.unit_id.code,
            "expiry_date": fields.Date.to_string(r.expiry_date),
        } for r in Reservation.search(expiring_domain, order="expiry_date, id", limit=10)]

        return {
            "currency_id": company.currency_id.id,
            "today": fields.Date.to_string(today),
            "projects": [
                {"id": p.id, "name": p.name}
                for p in self.env["re.project"].search(base, order="name")
            ],
            "units": dict(states, total=total_units),
            "sold_percent": 100.0 * sold_units / total_units if total_units else 0.0,
            "sales_value": sales_value or 0.0,
            "contract_count": contract_count,
            "collected_total": collected_total or 0.0,
            "due_amount": due_amount,
            "collected_due": collected_due,
            "collection_rate": 100.0 * collected_due / due_amount if due_amount else 0.0,
            "overdue_amount": overdue_amount or 0.0,
            "overdue_count": overdue_count,
            "pending_reservations": Reservation.search_count(
                scope & Domain("state", "=", "submitted")
            ),
            "pending_contracts": Contract.search_count(scope & Domain("state", "=", "waiting")),
            "expiring": expiring,
            "monthly": self._monthly_collection(live, today),
            "project_rows": self._project_rows(scope, project_id, today),
        }

    @api.model
    def _monthly_collection(self, domain, today):
        """Due versus collected amounts per due month, oldest first."""
        first = today.replace(day=1)
        rows = []
        for offset in range(MONTHS - 1, -1, -1):
            start = first - relativedelta(months=offset)
            end = min(start + relativedelta(months=1, days=-1), today)
            [(amount, residual)] = self.env["re.installment"]._read_group(
                domain & Domain([("due_date", ">=", start), ("due_date", "<=", end)]),
                [], ["amount:sum", "amount_residual:sum"],
            )
            amount = amount or 0.0
            rows.append({
                "month": start.strftime("%Y-%m"),
                "due": amount,
                "collected": amount - (residual or 0.0),
            })
        return rows

    @api.model
    def _project_rows(self, scope, project_id, today):
        projects = self.env["re.project"].search(
            [("id", "=", project_id)] if project_id
            else [("company_id", "=", self.env.company.id)],
            order="name",
        )
        Installment = self.env["re.installment"]
        collected = dict(Installment._read_group(
            scope & Domain("cancelled", "=", False), ["project_id"], ["amount_paid:sum"]
        ))
        overdue = dict(Installment._read_group(
            scope & Installment._overdue_domain(today), ["project_id"], ["amount_residual:sum"]
        ))
        return [{
            "id": project.id,
            "name": project.name,
            "units": project.unit_count,
            "available": project.available_count,
            "sold": project.sold_count,
            "sold_percent": project.sold_percent,
            "collected": collected.get(project, 0.0),
            "overdue": overdue.get(project, 0.0),
        } for project in projects]
