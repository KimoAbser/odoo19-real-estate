from odoo.addons.re_base.tests.common import ReCommon


class ReSaleCommon(ReCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.write({
            "re_reservation_days": 7,
            "re_discount_manager_limit": 5.0,
            "re_discount_gm_limit": 10.0,
            "re_default_reservation_fee": 0.0,
        })
        cls.partner = cls.env["res.partner"].create(
            {"name": "Test Customer", "email": "customer@example.com"}
        )
        cls.plan = cls.env["re.payment.plan"].create({
            "name": "Test Plan",
            "down_percent": 10.0,
            "installment_count": 4,
            "interval_months": 3,
            "delivery_percent": 10.0,
        })
        cls.reason = cls.env.ref("re_sale.reason_customer_request")

    def _reservation(self, unit=None, user=None, **values):
        user = user or self.sales
        return self.env["re.reservation"].with_user(user).create(dict({
            "partner_id": self.partner.id,
            "unit_id": (unit or self.unit).id,
        }, **values))

    def _approved_reservation(self, unit=None, **values):
        reservation = self._reservation(unit, **values)
        reservation.action_submit()
        reservation.with_user(self.manager).action_approve()
        return reservation

    def _draft_contract(self, unit=None, discount=0.0, date=None, fee=0.0):
        reservation = self._approved_reservation(unit, fee=fee)
        action = reservation.action_create_contract()
        contract = self.env["re.contract"].with_user(self.sales).browse(action["res_id"])
        values = {"plan_id": self.plan.id, "discount": discount}
        if date:
            values["date"] = date
        contract.write(values)
        return contract
