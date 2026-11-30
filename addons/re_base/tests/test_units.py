from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ReCommon


@tagged("post_install", "-at_install")
class TestUnits(ReCommon):

    def _wizard(self, building, **values):
        return self.env["re.unit.generate"].with_user(self.gm).create(dict({
            "building_id": building.id,
            "floor_from": 1,
            "floor_to": 5,
            "units_per_floor": 4,
            "area": 120.0,
            "base_price": 500000.0,
            "floor_increment": 10000.0,
        }, **values))

    def test_bulk_generation(self):
        building = self.env["re.building"].create(
            {"name": "B2", "code": "B2", "project_id": self.project.id}
        )
        self._wizard(building).action_generate()
        self.assertEqual(len(building.unit_ids), 20)
        self.assertEqual(building.floor_count, 5)
        top = building.unit_ids.filtered(lambda u: u.code == "TST-B2-504")
        self.assertEqual(top.price, 540000.0)

    def test_bulk_generation_refuses_duplicates(self):
        building = self.env["re.building"].create(
            {"name": "B3", "code": "B3", "project_id": self.project.id}
        )
        self._wizard(building).action_generate()
        with self.assertRaises(UserError):
            self._wizard(building).action_generate()

    def test_salesperson_cannot_edit_units(self):
        with self.assertRaises(AccessError):
            self.unit.with_user(self.sales).write({"price": 1.0})

    def test_status_cannot_be_changed_manually(self):
        with self.assertRaises(AccessError):
            self.unit.with_user(self.gm).write({"state": "sold"})

    def test_only_available_units_can_be_deleted(self):
        self.unit._re_set_state("reserved")
        with self.assertRaises(UserError):
            self.unit.unlink()

    def test_project_counters(self):
        self.units[1]._re_set_state("sold")
        self.assertEqual(self.project.unit_count, 4)
        self.assertEqual(self.project.available_count, 3)
        self.assertEqual(self.project.sold_percent, 25.0)

    def test_settings_reserved_to_general_manager(self):
        with self.assertRaises(AccessError):
            self.env["re.settings"].with_user(self.manager).create({})
