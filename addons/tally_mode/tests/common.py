from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.phone_trade.tests.common import make_imei


class TallyCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('tally_mode.group_tally_admin')
        cls.env['account.journal']._tally_setup_journals(cls.env.company)
        cls.today = fields.Date.context_today(cls.env['res.users'])
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.categ = cls.env['product.category'].create({
            'name': 'Handsets', 'imei_tracking': True,
            'property_account_income_categ_id': cls.company_data['default_account_revenue'].id,
            'property_account_expense_categ_id': cls.company_data['default_account_expense'].id,
        })
        cls.phone = cls.env['product.product'].create({
            'name': 'Galaxy A56 8/256', 'type': 'consu', 'categ_id': cls.categ.id,
            'list_price': 30000, 'standard_price': 27000, 'warranty_months': 12,
            'taxes_id': [(6, 0, [])], 'supplier_taxes_id': [(6, 0, [])],
        })
        cls.distributor = cls.env['res.partner'].create({'name': 'Mobile Distributors Pvt Ltd', 'supplier_rank': 1})
        cls.retailer = cls.env['res.partner'].create({'name': 'Sharma Mobiles', 'customer_rank': 1})
        cls.cash = cls.company_data['default_journal_cash'].default_account_id
        cls.imeis = [make_imei('35%012d' % i) for i in range(1, 9)]
        cls.Voucher = cls.env['tally.voucher']
        cls.Report = cls.env['tally.report']

    def _buy(self, imeis, rate=27000):
        return self.Voucher.post_voucher({
            'type': 'purchase', 'date': str(self.today), 'partner_id': self.distributor.id,
            'warehouse_id': self.warehouse.id, 'ref': 'DIST/123',
            'items': [{'product_id': self.phone.id, 'qty': len(imeis), 'rate': rate,
                       'imeis': [{'imei': i} for i in imeis]}],
        })

    def _sell(self, imeis, rate=30000):
        return self.Voucher.post_voucher({
            'type': 'sales', 'date': str(self.today), 'partner_id': self.retailer.id,
            'warehouse_id': self.warehouse.id,
            'items': [{'product_id': self.phone.id, 'qty': len(imeis), 'rate': rate, 'imeis': imeis}],
        })
