from odoo.tests import TransactionCase, new_test_user


class ReCommon(TransactionCase):
    """Users for every role and a small project with four units."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        def user(login, group):
            return new_test_user(
                cls.env, login=login, groups="base.group_user,%s" % group
            )

        cls.sales = user("t_re_sales", "re_base.group_re_salesperson")
        cls.sales2 = user("t_re_sales2", "re_base.group_re_salesperson")
        cls.manager = user("t_re_manager", "re_base.group_re_sales_manager")
        cls.accountant = user("t_re_accountant", "re_base.group_re_accountant")
        cls.engineer = user("t_re_engineer", "re_base.group_re_engineer")
        cls.gm = user("t_re_gm", "re_base.group_re_general_manager")

        cls.project = cls.env["re.project"].create({"name": "Test Project", "code": "TST"})
        cls.building = cls.env["re.building"].create(
            {"name": "Tower", "code": "T", "project_id": cls.project.id}
        )
        cls.units = cls.env["re.unit"].create([{
            "code": "TST-T-%s" % number,
            "building_id": cls.building.id,
            "floor": 1,
            "area": 100.0,
            "price": 1000000.0,
        } for number in range(1, 5)])
        cls.unit = cls.units[0]
