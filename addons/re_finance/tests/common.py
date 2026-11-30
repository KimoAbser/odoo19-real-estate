from dateutil.relativedelta import relativedelta

from odoo import fields

from odoo.addons.re_sale.tests.common import ReSaleCommon


class ReFinanceCommon(ReSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.company.chart_template:
            cls.env["account.chart.template"].try_loading(
                "generic_coa", cls.company, install_demo=False
            )
        cls.company.write({
            "re_fee_deducted": True,
            "re_penalty_percent": 10.0,
            "re_penalty_basis": "paid",
            "re_reminder_days": 7,
        })
        cls.today = fields.Date.today()

    def _active_contract(self, unit=None, months_ago=0, fee=10000.0):
        date = self.today - relativedelta(months=months_ago)
        contract = self._draft_contract(unit, date=date, fee=fee)
        contract.action_submit()
        return contract

    def _lines(self, contract):
        return contract.sudo().installment_ids.sorted(lambda line: (line.due_date, line.sequence))

    def _pay(self, line, amount=None):
        line = line.with_user(self.accountant)
        if not line.move_id:
            line.action_create_invoice()
        values = {} if amount is None else {"amount": amount}
        self.env["account.payment.register"].with_user(self.accountant).with_context(
            active_model="account.move", active_ids=line.move_id.ids
        ).create(values).action_create_payments()
