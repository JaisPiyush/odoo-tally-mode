from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from ..models.imei import imei_problem, luhn_ok, normalize_imei
from .common import make_imei


@tagged('post_install', '-at_install')
class TestImei(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.categ = cls.env['product.category'].create({'name': 'Samsung', 'imei_tracking': True})
        cls.phone = cls.env['product.product'].create({
            'name': 'Galaxy A56 8/256', 'type': 'consu', 'categ_id': cls.categ.id, 'warranty_months': 12})

    def test_luhn(self):
        self.assertTrue(luhn_ok('490154203237518'))
        self.assertFalse(luhn_ok('490154203237517'))
        self.assertEqual(normalize_imei('49-015420 323751/8'), '490154203237518')
        self.assertIsNone(imei_problem('490154203237518'))
        self.assertTrue(imei_problem('12345'))

    def test_handset_category_turns_on_serials(self):
        tmpl = self.phone.product_tmpl_id
        self.assertTrue(tmpl.is_storable)
        self.assertEqual(tmpl.tracking, 'serial')
        self.assertTrue(tmpl.lot_valuated)

    def test_imei_checks(self):
        Lot = self.env['stock.lot']
        good1, good2 = make_imei('35000000000001'), make_imei('35000000000002')
        lot = Lot.create({'name': good1, 'imei2': good2, 'product_id': self.phone.id})
        self.assertEqual(Lot.find_by_imei(good2), lot)
        self.assertEqual(Lot.search([('display_name', 'ilike', good2)]), lot)
        with self.assertRaises(ValidationError):
            Lot.create({'name': '350000000000010', 'product_id': self.phone.id})  # bad check digit
        with self.assertRaises(ValidationError):
            # IMEI 2 already used as another handset's IMEI 1
            Lot.create({'name': make_imei('35000000000003'), 'imei2': good1, 'product_id': self.phone.id})

    def test_scanner_separators_are_removed(self):
        imei = make_imei('35000000000009')
        lot = self.env['stock.lot'].create({'name': imei[:6] + '-' + imei[6:], 'product_id': self.phone.id})
        self.assertEqual(lot.name, imei)
