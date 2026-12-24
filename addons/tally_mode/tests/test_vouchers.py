from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import TallyCommon


@tagged('post_install', '-at_install')
class TestVouchers(TallyCommon):

    def test_purchase_then_sale_with_imeis(self):
        res = self._buy(self.imeis[:2])
        bill = self.env['account.move'].browse(res['move_ids'])
        self.assertEqual(bill.move_type, 'in_invoice')
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(bill.tally_voucher_type, 'purchase')
        self.assertAlmostEqual(bill.amount_untaxed, 54000)
        self.assertEqual(self.phone.with_context(warehouse_id=self.warehouse.id).qty_available, 2)
        lot = self.env['stock.lot'].find_by_imei(self.imeis[0])
        self.assertEqual(lot.product_id, self.phone)

        check = self.Voucher.lookup_imei(self.imeis[1], self.phone.id, self.warehouse.id, 'sale')
        self.assertTrue(check['ok'], check)
        res = self._sell([self.imeis[1]])
        invoice = self.env['account.move'].browse(res['move_ids'])
        self.assertEqual(invoice.move_type, 'out_invoice')
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(self.phone.qty_available, 1)
        sold = self.env['stock.lot'].find_by_imei(self.imeis[1])
        self.assertEqual(sold.sale_partner_id, self.retailer)
        self.assertTrue(sold.in_warranty)
        # the unit that was sold can't be sold again
        self.assertFalse(self.Voucher.lookup_imei(self.imeis[1], self.phone.id, self.warehouse.id, 'sale')['ok'])
        with self.assertRaises(UserError):
            self._sell([self.imeis[1]])

        enquiry = self.Report.imei_enquiry(self.imeis[1])
        self.assertTrue(enquiry['found'])
        self.assertEqual(enquiry['sold_to'], self.retailer.name)
        self.assertEqual(len(enquiry['history']), 2)

    def test_purchase_rejects_bad_or_repeat_imei(self):
        with self.assertRaises(ValidationError):
            self._buy(['350000000000010'])
        self._buy(self.imeis[2:3])
        with self.assertRaises((UserError, ValidationError)):
            self._buy(self.imeis[2:3])
        with self.assertRaises(UserError):
            self.Voucher.post_voucher({
                'type': 'purchase', 'partner_id': self.distributor.id, 'warehouse_id': self.warehouse.id,
                'items': [{'product_id': self.phone.id, 'qty': 2, 'rate': 1, 'imeis': self.imeis[3:4]}]})

    def test_receipt_against_bill_and_on_account(self):
        self._buy(self.imeis[:2])
        invoice = self.env['account.move'].browse(self._sell(self.imeis[:2])['move_ids'])
        receivable = invoice.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
        bills = self.Voucher.open_bills(self.retailer.id, receivable.account_id.id)
        self.assertEqual(len(bills), 1)
        res = self.Voucher.post_voucher({
            'type': 'receipt', 'account_id': self.cash.id, 'date': str(self.today),
            'lines': [{'partner_id': self.retailer.id, 'account_id': receivable.account_id.id,
                       'amount': 70000, 'bills': [
                           {'type': 'agst', 'line_id': bills[0]['line_id'], 'amount': invoice.amount_total},
                           {'type': 'on_account', 'amount': 70000 - invoice.amount_total},
                       ]}],
        })
        receipt = self.env['account.move'].browse(res['move_ids'])
        self.assertEqual(receipt.journal_id.tally_voucher_type, 'receipt')
        self.assertEqual(invoice.payment_state, 'paid')
        cash_line = receipt.line_ids.filtered(lambda l: l.account_id == self.cash)
        self.assertAlmostEqual(cash_line.debit, 70000)
        # the excess stays open on account
        self.assertEqual(len(self.Voucher.open_bills(self.retailer.id, receivable.account_id.id)), 1)

    def test_payment_contra_journal(self):
        expense = self.company_data['default_account_expense']
        res = self.Voucher.post_voucher({
            'type': 'payment', 'account_id': self.cash.id,
            'lines': [{'account_id': expense.id, 'amount': 1500, 'name': 'Shop electricity'}]})
        move = self.env['account.move'].browse(res['move_ids'])
        self.assertEqual(move.tally_voucher_type, 'payment')
        self.assertAlmostEqual(move.line_ids.filtered(lambda l: l.account_id == self.cash).credit, 1500)

        bank = self.company_data['default_journal_bank'].default_account_id
        res = self.Voucher.post_voucher({
            'type': 'contra', 'account_id': self.cash.id,
            'lines': [{'account_id': bank.id, 'amount': 5000}]})
        self.assertEqual(self.env['account.move'].browse(res['move_ids']).state, 'posted')
        with self.assertRaises(UserError):
            self.Voucher.post_voucher({'type': 'contra', 'account_id': self.cash.id,
                                       'lines': [{'account_id': expense.id, 'amount': 5}]})
        with self.assertRaises(UserError):
            self.Voucher.post_voucher({'type': 'journal', 'lines': [
                {'account_id': expense.id, 'amount': 10, 'dr_cr': 'dr'},
                {'account_id': bank.id, 'amount': 9, 'dr_cr': 'cr'}]})

    def test_credit_note_with_imei_and_scheme_credit_note(self):
        self._buy(self.imeis[:1])
        self._sell(self.imeis[:1])
        self.assertFalse(self.Voucher.lookup_imei(self.imeis[0], self.phone.id, self.warehouse.id, 'sale')['ok'])
        self.assertTrue(self.Voucher.lookup_imei(self.imeis[0], self.phone.id, None, 'credit_note')['ok'])
        res = self.Voucher.post_voucher({
            'type': 'credit_note', 'partner_id': self.retailer.id, 'warehouse_id': self.warehouse.id,
            'items': [{'product_id': self.phone.id, 'qty': 1, 'rate': 30000, 'imeis': self.imeis[:1]}]})
        refund = self.env['account.move'].browse(res['move_ids'])
        self.assertEqual(refund.move_type, 'out_refund')
        self.assertEqual(refund.state, 'posted')
        self.assertEqual(self.phone.qty_available, 1)
        # scheme credit note received from the distributor, on ledgers only
        income = self.company_data['default_account_revenue']
        res = self.Voucher.post_voucher({
            'type': 'credit_note', 'party_side': 'supplier', 'partner_id': self.distributor.id,
            'ledgers': [{'account_id': income.id, 'amount': 500, 'name': 'Sell-out scheme Dec'}]})
        self.assertEqual(self.env['account.move'].browse(res['move_ids']).move_type, 'in_refund')

    def test_reports(self):
        self._buy(self.imeis[:2])
        self._sell(self.imeis[:1])
        tb = self.Report.tree()
        self.assertAlmostEqual(tb['total']['debit'], tb['total']['credit'], places=2)
        debtors = self.Report.tree('grp:sundry_debtors')
        self.assertTrue(debtors['rows'])
        account_node = debtors['rows'][0]['node']
        parties = self.Report.tree(account_node)
        self.assertIn(self.retailer.name, [r['label'] for r in parties['rows']])
        ledger = self.Report.ledger(parties['rows'][0]['account_id'], self.retailer.id)
        self.assertEqual(len(ledger['rows']), 1)
        day = self.Report.day_book()
        self.assertEqual(len(day['rows']), 2)
        bs = self.Report.balance_sheet()
        self.assertAlmostEqual(sum(r['amount'] for r in bs['liabilities']), bs['total'], places=2)
        stock = self.Report.stock_summary()
        self.assertEqual([r['qty'] for r in stock['rows'] if r.get('product_id') == self.phone.id], [1])
        item = self.Report.stock_item(self.phone.id)
        self.assertEqual(item['rows'][0]['imei'], self.imeis[1])
        self.assertTrue(self.Report.outstanding('receivable')['rows'])

    def test_excel_export(self):
        from ..models.xlsx_export import build_report_xlsx
        self._buy(self.imeis[:1])
        for report, params in [('tree', {}), ('day_book', {}), ('balance_sheet', {}), ('profit_loss', {}),
                               ('stock_summary', {}), ('outstanding', {'kind': 'payable'})]:
            content, filename = build_report_xlsx(self.env, report, params)
            self.assertTrue(content.startswith(b'PK'), report)
            self.assertTrue(filename.endswith('.xlsx'))
