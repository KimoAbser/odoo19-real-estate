"""Fill a demonstration database by running the real business workflows.

Everything here is fictional. Install this module on demo databases only: it
renames the main company, may change its currency and creates users with a
known password.
"""
import logging
from itertools import cycle

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models

_logger = logging.getLogger(__name__)

PARAM = "re_demo.generated"
PASSWORD = "demo"

USERS = [
    ("sales", "sales@demo", "Mona Adel", "re_base.group_re_salesperson"),
    ("sales2", "sales2@demo", "Youssef Sami", "re_base.group_re_salesperson"),
    ("manager", "manager@demo", "Hany Fouad", "re_base.group_re_sales_manager"),
    ("accountant", "accountant@demo", "Salma Nabil", "re_base.group_re_accountant"),
    ("engineer", "engineer@demo", "Tarek Mounir", "re_base.group_re_engineer"),
    ("gm", "gm@demo", "Layla Shawky", "re_base.group_re_general_manager"),
]

CUSTOMERS = [
    "Ahmed Abdelrahman",
    "Mahmoud Elsayed",
    "Nourhan Magdy",
    "Khaled Ibrahim",
    "Dina Fathy",
    "Amr Hosny",
    "Reham Salah",
    "Mostafa Kamel",
    "Eman Roshdy",
    "Sherif Wagdy",
    "Yasmin Farouk",
    "Hossam Ali",
    "Marwa Gamal",
    "Walid Ezzat",
    "Heba Samir",
    "Islam Maher",
    "Sara Atef",
    "Tamer Lotfy",
    "Naglaa Hamdy",
    "Bassem Raafat",
    "Alaa Shaker",
    "Ramy Nasr",
    "Amal Zaki",
    "Karim Helal",
]


class ReDemoGenerator(models.AbstractModel):
    _name = "re.demo.generator"
    _description = "Real Estate Demo Data Generator"

    @api.model
    def generate(self):
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param(PARAM):
            return True
        env = self.env(context=dict(self.env.context, mail_activity_quick_update=True))
        demo = self.with_env(env)
        today = fields.Date.context_today(self)

        company = demo._setup_company()
        users = demo._create_users()
        plans = demo._create_plans()
        units = demo._create_projects()
        customers = cycle(demo._create_customers())
        _logger.info("Real estate demo: master data created")

        def new_reservation(unit, seller="sales", months=0, days=0):
            date = today - relativedelta(months=months, days=days)
            reservation = demo._as("re.reservation", users[seller]).create({
                "partner_id": next(customers).id,
                "unit_id": unit.id,
                "user_id": users[seller].id,
                "date": date,
            })
            return reservation

        def approved(unit, **kwargs):
            reservation = new_reservation(unit, **kwargs)
            reservation.action_submit()
            reservation.with_user(users["manager"]).sudo().action_approve()
            return reservation

        def new_contract(unit, plan, discount=0.0, **kwargs):
            reservation = approved(unit, **kwargs)
            action = reservation.action_create_contract()
            contract = demo._as("re.contract", reservation.user_id).browse(action["res_id"])
            contract.write({
                "plan_id": plans[plan].id,
                "discount": discount,
                "date": reservation.date,
                "expected_delivery_date": today + relativedelta(months=18),
            })
            return contract

        def activate(contract):
            contract.action_submit()
            if contract.state == "waiting":
                approver = "gm" if contract.approval_level == "general" else "manager"
                contract.with_user(users[approver]).sudo().action_approve()
            return contract

        # (project unit index, plan, discount, months ago, payment behaviour, seller)
        specs = [
            ("NH", 0, "long", 0, 14, "good", "sales"),
            ("NH", 1, "long", 4, 12, "good", "sales2"),
            ("NH", 2, "monthly", 0, 9, "late", "sales"),
            ("NH", 5, "long", 8, 8, "good", "sales"),
            ("NH", 9, "monthly", 3, 6, "partial", "sales2"),
            ("NH", 14, "long", 0, 4, "good", "sales"),
            ("PV", 0, "long", 12, 11, "late", "sales2"),
            ("PV", 3, "monthly", 0, 7, "good", "sales"),
            ("PV", 6, "long", 5, 3, "good", "sales2"),
            ("PV", 8, "short", 0, 2, "good", "sales"),
            ("DT", 0, "monthly", 2, 5, "late", "sales"),
            ("DT", 2, "long", 0, 1, "good", "sales2"),
        ]
        active = []
        for project, index, plan, discount, months, behaviour, seller in specs:
            contract = activate(new_contract(
                units[project][index], plan, discount, months=months, days=3, seller=seller
            ))
            active.append((contract, behaviour))

        delivered_closed = activate(new_contract(units["PV"][10], "cash", months=10, seller="sales"))
        delivered_open = activate(new_contract(units["NH"][16], "short", months=8, seller="sales2"))
        to_cancel = activate(new_contract(units["NH"][18], "long", months=8, seller="sales"))
        active += [(delivered_closed, "good"), (delivered_open, "good"), (to_cancel, "good")]
        _logger.info("Real estate demo: contracts activated")

        demo._collect(company, users["accountant"], active, today)
        _logger.info("Real estate demo: invoices and payments created")

        # Handovers: two delivered units and one scheduled.
        for contract in (delivered_closed, delivered_open):
            handover = demo._handover(contract, users["engineer"], today)
            handover.checklist_ids.write({"done": True})
            handover.action_schedule()
            handover.action_done()
        upcoming = demo._handover(active[0][0], users["engineer"], today + relativedelta(days=5))
        upcoming.checklist_ids[:3].write({"done": True})
        upcoming.action_schedule()

        # Cancellations: one settled and one waiting for approval.
        reason = self.env.ref("re_sale.reason_customer_request")
        request = demo._as("re.cancellation", users["sales"]).create({
            "contract_id": to_cancel.id, "reason_id": reason.id,
        })
        request.with_user(users["manager"]).sudo().action_approve()
        request.with_user(users["accountant"]).sudo().action_settle()
        demo._as("re.cancellation", users["sales2"]).create({
            "contract_id": active[6][0].id,
            "reason_id": self.env.ref("re_sale.reason_payment_default").id,
        })

        # Documents waiting for someone.
        new_contract(units["NH"][20], "long", 8.0, seller="sales").action_submit()
        new_contract(units["PV"][12], "monthly", 12.0, seller="sales2").action_submit()
        new_contract(units["DT"][4], "short", seller="sales")
        new_reservation(units["NH"][22], seller="sales")
        new_reservation(units["NH"][23], seller="sales2").action_submit()
        new_reservation(units["PV"][14], seller="sales").action_submit()
        approved(units["PV"][15], days=1, seller="sales2")
        expiring = approved(units["NH"][24], days=6, seller="sales")
        expiring.write({"expiry_date": today + relativedelta(days=1)})
        rejected = new_reservation(units["DT"][6], seller="sales")
        rejected.action_submit()
        rejected.with_user(users["manager"]).sudo()._do_reject(
            self.env.ref("re_sale.reason_incomplete_documents")
        )
        stale = approved(units["DT"][8], days=12, seller="sales2")
        stale.write({"expiry_date": today - relativedelta(days=2)})

        env["re.reservation"]._cron_expire_reservations()
        env["re.installment"]._cron_notify_overdue()
        params.set_param(PARAM, "1")
        _logger.info("Real estate demo data is ready")
        return True

    @api.model
    def _as(self, model, user):
        """Model acting as ``user`` (for authorship) with full access."""
        return self.env[model].with_user(user).sudo()

    @api.model
    def _setup_company(self):
        company = self.env.company
        if not company.chart_template:
            self.env["account.chart.template"].try_loading(
                "generic_coa", company, install_demo=False
            )
        values = {
            "name": "Nile Development (Demo)",
            "re_default_reservation_fee": 20000.0,
        }
        has_entries = self.env["account.move.line"].sudo().search_count(
            [("company_id", "=", company.id)], limit=1
        )
        if not has_entries:
            values["currency_id"] = self.env.ref("base.EGP").id
        company.sudo().write(values)
        return company

    @api.model
    def _create_users(self):
        lang = self.env.lang
        users = {}
        for key, login, name, group in USERS:
            user = self.env["res.users"].with_context(no_reset_password=True).create({
                "name": name,
                "login": login,
                "email": "%s@example.com" % key,
                "password": PASSWORD,
                "lang": lang or "en_US",
                "group_ids": [Command.link(self.env.ref(group).id)],
            })
            users[key] = user
        return users

    @api.model
    def _create_plans(self):
        Plan = self.env["re.payment.plan"]
        data = {
            "long": ("10% down, quarterly over 6 years", 10, 24, 3, 10),
            "monthly": ("15% down, monthly over 4 years", 15, 48, 1, 10),
            "short": ("40% down, 4 installments", 40, 4, 3, 10),
            "cash": ("Cash", 100, 0, 1, 0),
        }
        return {
            key: Plan.create({
                "name": name,
                "down_percent": down,
                "installment_count": count,
                "interval_months": interval,
                "delivery_percent": delivery,
            })
            for key, (name, down, count, interval, delivery) in data.items()
        }

    @api.model
    def _create_projects(self):
        projects = [
            ("NH", "Nile Towers", "Maadi", [("A", "Building A"), ("B", "Building B")],
             "apartment", 125.0, 2400000.0, 60000.0),
            ("PV", "Palm View", "Sheikh Zayed", [("A", "Block 1"), ("B", "Block 2")],
             "apartment", 160.0, 3500000.0, 90000.0),
            ("DT", "Downtown Mall", "New Cairo", [("M", "Mall")],
             "shop", 65.0, 3000000.0, 150000.0),
        ]
        units = {}
        for code, name, city, buildings, unit_type, area, price, step in projects:
            project = self.env["re.project"].create({
                "name": name, "code": code, "city": city, "status": "selling",
            })
            for building_code, building_name in buildings:
                building = self.env["re.building"].create({
                    "name": building_name, "code": building_code, "project_id": project.id,
                })
                self.env["re.unit.generate"].create({
                    "building_id": building.id,
                    "floor_from": 1,
                    "floor_to": 6 if unit_type == "apartment" else 3,
                    "units_per_floor": 4,
                    "unit_type": unit_type,
                    "bedrooms": 3 if unit_type == "apartment" else 0,
                    "area": area,
                    "base_price": price,
                    "floor_increment": step,
                }).action_generate()
            units[code] = self.env["re.unit"].search(
                [("project_id", "=", project.id)], order="code"
            )
        return units

    @api.model
    def _create_customers(self):
        return self.env["res.partner"].create([{
            "name": name,
            "email": "customer%02d@example.com" % number,
            "phone": "+20 100 000 00%02d" % number,
        } for number, name in enumerate(CUSTOMERS, start=1)])

    @api.model
    def _handover(self, contract, engineer, date):
        return self._as("re.handover", engineer).create({
            "contract_id": contract.id, "date": date, "engineer_id": engineer.id,
        })

    @api.model
    def _collect(self, company, accountant, contracts, today):
        """Invoice every due installment and pay it according to the customer's habit."""
        bank = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )
        plan = []
        for contract, behaviour in contracts:
            due = contract.sudo().installment_ids.filtered(
                lambda line: line.due_date <= today
            ).sorted(lambda line: (line.due_date, line.sequence))
            for position, line in enumerate(due):
                remaining = len(due) - position
                amount = line.amount
                if behaviour == "late" and remaining <= 2:
                    amount = 0.0
                elif behaviour == "partial" and remaining == 1:
                    amount = company.currency_id.round(line.amount / 2)
                plan.append((line.due_date, line.id, amount))

        # Oldest first, so that invoice numbers follow the dates.
        for due_date, line_id, amount in sorted(plan):
            line = self._as("re.installment", accountant).browse(line_id)
            move = line._create_invoices(invoice_date=due_date)
            if amount:
                self._as("account.payment.register", accountant).with_context(
                    active_model="account.move", active_ids=move.ids
                ).create({
                    "journal_id": bank.id,
                    "payment_date": due_date,
                    "amount": amount,
                }).action_create_payments()
