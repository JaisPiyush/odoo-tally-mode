from datetime import datetime, time, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.phone_trade.tests.common import make_imei


@tagged('post_install', '-at_install')
class TestStockDelta(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('stock.group_stock_manager')
        cls.env.user.tz = 'UTC'
        cls.company = cls.env.company
        cls.wh1 = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.wh2 = cls.env['stock.warehouse'].create({'name': 'Godown 2', 'code': 'GD2', 'company_id': cls.company.id})
        cls.supplier = cls.env.ref('stock.stock_location_suppliers')
        cls.customer = cls.env.ref('stock.stock_location_customers')
        cls.inventory_loc = cls.env['stock.location'].search(
            [('usage', '=', 'inventory'), ('company_id', '=', cls.company.id)], limit=1)
        Product = cls.env['product.product']
        cls.charger = Product.create({'name': 'Charger 25W', 'is_storable': True, 'type': 'consu'})
        cls.cable = Product.create({'name': 'USB-C Cable', 'is_storable': True, 'type': 'consu'})
        cls.battery = Product.create({'name': 'Power Bank', 'is_storable': True, 'type': 'consu'})
        cls.earphones = Product.create({'name': 'Earphones', 'is_storable': True, 'type': 'consu'})
        cls.handsets = cls.env['product.category'].create({'name': 'Handsets', 'imei_tracking': True})
        cls.phone = Product.create({'name': 'Galaxy A56 8/256', 'type': 'consu', 'categ_id': cls.handsets.id})
        cls.phone128 = Product.create({'name': 'Galaxy A56 8/128', 'type': 'consu', 'categ_id': cls.handsets.id})
        cls.imeis = [make_imei('35%012d' % i) for i in range(1, 12)]
        cls.today = fields.Date.today()

    # ------------------------------------------------------------------
    def _dt(self, days_ago):
        if days_ago == 0:
            return fields.Datetime.now() - timedelta(minutes=5)
        return datetime.combine(self.today - timedelta(days=days_ago), time(12, 0))

    def _move(self, product, qty, src, dst, days_ago=0, lots=None):
        lines = []
        if lots:
            for lot in lots:
                lines.append((0, 0, {'product_id': product.id, 'quantity': 1, 'lot_id': lot.id,
                                     'location_id': src.id, 'location_dest_id': dst.id}))
        else:
            lines.append((0, 0, {'product_id': product.id, 'quantity': qty,
                                 'location_id': src.id, 'location_dest_id': dst.id}))
        move = self.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': qty, 'uom_id': product.uom_id.id,
            'location_id': src.id, 'location_dest_id': dst.id, 'state': 'confirmed', 'picked': True,
            'move_line_ids': lines,
        })
        move._action_done()
        move.date = self._dt(days_ago)
        return move

    def _lots(self, product, imeis):
        return self.env['stock.lot'].create([{'name': i, 'product_id': product.id} for i in imeis])

    def _report(self, **kw):
        vals = {'date_from': self.today - timedelta(days=3), 'date_to': self.today}
        vals.update(kw)
        return self.env['stock.delta.report'].create(vals)

    def _line(self, report, product, wh=None):
        wh = wh or self.wh1
        return report.line_ids.filtered(lambda l: l.product_id == product and l.warehouse_id == wh)

    def _count(self, items, wh=None):
        """items: {product: actual pieces}"""
        count = self.env['stock.count'].create({'warehouse_id': (wh or self.wh1).id})
        for product, actual in items.items():
            self.env['stock.count.line'].create({'count_id': count.id, 'product_id': product.id,
                                                 'counted_qty': actual})
        count.action_confirm()
        return count

    def _stock(self, product, wh=None, lot=None):
        p = product.with_context(warehouse_id=(wh or self.wh1).id)
        if lot:
            p = p.with_context(lot_id=lot.id)
        return p.qty_available

    def _accessories(self):
        stock1, stock2 = self.wh1.lot_stock_id, self.wh2.lot_stock_id
        self._move(self.charger, 10, self.supplier, stock1, days_ago=10)
        self._move(self.cable, 3, self.supplier, stock1, days_ago=10)
        self._move(self.battery, 6, self.supplier, stock1, days_ago=10)
        self._move(self.charger, 5, self.supplier, stock1, days_ago=2)
        self._move(self.earphones, 4, self.supplier, stock1, days_ago=2)
        self._move(self.charger, 4, stock1, self.customer, days_ago=1)
        self._move(self.battery, 2, stock1, self.customer, days_ago=1)
        self._move(self.charger, 1, self.customer, stock1, days_ago=0)       # sales return
        self._move(self.charger, 2, stock1, stock2, days_ago=0)              # to godown 2

    # ------------------------------------------------------------------
    def test_report_all_movements(self):
        self._accessories()
        report = self._report()
        self.assertEqual(report.line_ids.filtered(lambda l: l.warehouse_id == self.wh1).product_id,
                         self.charger | self.battery | self.earphones, 'only items that moved in the period')
        line = self._line(report, self.charger)
        self.assertEqual((line.opening_qty, line.in_qty, line.out_qty, line.closing_qty), (10, 6, 6, 10))
        self.assertEqual((line.sale_qty, line.purchase_qty, line.other_out_qty), (3, 5, 2))
        self.assertEqual(line.closing_qty, self._stock(self.charger))
        line2 = self._line(report, self.charger, self.wh2)
        self.assertEqual((line2.opening_qty, line2.other_in_qty, line2.closing_qty), (0, 2, 2))

    def test_report_sold_and_purchase_only(self):
        self._accessories()
        sold = self._report(movement='sale', warehouse_ids=[(6, 0, self.wh1.ids)])
        self.assertEqual(sold.line_ids.product_id, self.charger | self.battery)
        self.assertEqual(self._line(sold, self.charger).closing_qty, 10, 'closing stays the true closing')
        self.assertEqual(self._line(sold, self.battery).closing_qty, 4)
        bought = self._report(movement='purchase', warehouse_ids=[(6, 0, self.wh1.ids)])
        self.assertEqual(bought.line_ids.product_id, self.charger | self.earphones)
        self.assertEqual(self._line(bought, self.earphones).closing_qty, 4)
        # a sales return alone counts as sales movement
        self._move(self.cable, 1, self.customer, self.wh1.lot_stock_id, days_ago=0)
        sold.action_compute()
        self.assertIn(self.cable, sold.line_ids.product_id)

    def test_shortage_found_next_day(self):
        self._accessories()
        before = self._stock(self.charger)
        count = self._count({self.charger: 9})
        self.assertEqual(count.state, 'confirmed')
        item = count.pending_ids
        self.assertEqual((item.computer_qty, item.counted_qty, item.difference), (10, 9, -1))
        self.assertEqual(self._stock(self.charger), before, 'a count changes nothing in stock on hand')
        line = self._line(self._report(), self.charger)
        self.assertEqual((line.closing_qty, line.pending_qty, line.adjusted_qty), (10, -1, 9))
        item.resolve_found(note='Was in the display cabinet')
        self.assertEqual(item.state, 'closed')
        self.assertEqual(count.state, 'done')
        line = self._line(self._report(), self.charger)
        self.assertEqual((line.pending_qty, line.adjusted_qty), (0, 10))
        self.assertEqual(self._stock(self.charger), before)
        with self.assertRaises(UserError):
            item.resolve_found()

    def test_partial_found_then_written_off(self):
        self._accessories()
        item = self._count({self.charger: 7}).pending_ids
        self.assertEqual(item.difference, -3)
        item.resolve_found(1)
        self.assertEqual((item.state, item.open_qty), ('open', -2))
        clerk = new_test_user(self.env, 'clerk', groups='stock.group_stock_user')
        with self.assertRaises(AccessError):
            item.with_user(clerk).resolve_write_off()
        item.company_id.stock_delta_loss_account_id = self.env['account.account'].search(
            [('account_type', '=', 'expense'), ('company_ids', 'in', self.company.id)], limit=1)
        res = item.resolve_write_off(note='Lost, 10 days')
        self.assertEqual(item.state, 'closed')
        self.assertTrue(res.move_ids.is_scrap)
        self.assertEqual(res.move_ids.location_dest_id, self.company.stock_delta_writeoff_location_id)
        self.assertEqual(self.company.stock_delta_writeoff_location_id.valuation_account_id,
                         self.company.stock_delta_loss_account_id)
        self.assertEqual(self._stock(self.charger), 8)
        line = self._line(self._report(), self.charger)
        self.assertEqual((line.closing_qty, line.pending_qty, line.adjusted_qty), (8, 0, 8))
        self.assertEqual(item.resolution_ids.mapped('kind'), ['write_off', 'found'])

    def test_excess_accepted_or_explained(self):
        self._accessories()
        item = self._count({self.battery: 6}).pending_ids
        self.assertEqual(item.difference, 2)
        with self.assertRaises(UserError):
            item.resolve_write_off()
        item.resolve_accept(1, note='Long-standing excess')
        self.assertEqual(self._stock(self.battery), 5)
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.wh1.in_type_id.id, 'location_id': self.supplier.id,
            'location_dest_id': self.wh1.lot_stock_id.id})
        with self.assertRaises(UserError):
            item.resolve_explained()
        item.resolve_explained(picking=receipt)
        self.assertEqual(item.state, 'closed')
        self.assertEqual(item.resolution_ids.filtered(lambda r: r.kind == 'explained').picking_id, receipt)

    def _phones(self, imeis, wh=None, days_ago=2, product=None):
        product = product or self.phone
        lots = self._lots(product, imeis)
        for lot in lots:
            self._move(product, 1, self.supplier, (wh or self.wh1).lot_stock_id, days_ago=days_ago, lots=lot)
        return lots

    def _quant_lots(self, product, wh):
        return self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('quantity', '>', 0),
            ('location_id', 'child_of', wh.view_location_id.id)]).lot_id

    def test_phones_counted_in_pieces_and_written_off(self):
        a = self._phones(self.imeis[:1], days_ago=5)
        b, c = self._phones(self.imeis[1:3], days_ago=2)
        count = self._count({self.phone: 2})
        item = count.pending_ids
        self.assertEqual((item.computer_qty, item.counted_qty, item.difference), (3, 2, -1))
        self.assertTrue(item.is_serial)
        self.assertEqual(self._stock(self.phone), 3, 'counting changes nothing')
        res = item.resolve_write_off()
        self.assertEqual(res.lot_ids, a, 'without a pick, the handset received longest ago goes')
        self.assertEqual(self._quant_lots(self.phone, self.wh1), b | c)
        item2 = self._count({self.phone: 1}).pending_ids
        with self.assertRaises(UserError):
            item2.resolve_write_off(lots=b | c)
        res = item2.resolve_write_off(lots=c)
        self.assertEqual(res.lot_ids, c)
        self.assertEqual(self._quant_lots(self.phone, self.wh1), b)

    def test_phone_excess_accepted_with_imeis(self):
        self._phones(self.imeis[:1])
        elsewhere = self._phones(self.imeis[1:2], wh=self.wh2)
        item = self._count({self.phone: 3}).pending_ids
        self.assertEqual(item.difference, 2)
        with self.assertRaises(UserError):
            item.resolve_accept(serials=self.imeis[2])
        with self.assertRaises(UserError):
            item.resolve_accept(serials='%s\n%s' % (self.imeis[2], elsewhere.name))
        self.assertEqual(self._stock(self.phone), 1, 'a refused accept moves nothing')
        res = item.resolve_accept(serials='%s, %s' % (self.imeis[2], self.imeis[3]))
        self.assertEqual(set(res.lot_ids.mapped('name')), set(self.imeis[2:4]))
        self.assertEqual(self._stock(self.phone), 3)
        self.assertEqual(item.state, 'closed')

    def test_variant_swap(self):
        a = self._phones(self.imeis[4:5])
        b = self._phones(self.imeis[5:6], product=self.phone128)
        # the 128GB was billed and delivered; the 256GB actually left the shop
        self._move(self.phone128, 1, self.wh1.lot_stock_id, self.customer, days_ago=1, lots=b)
        count = self._count({self.phone: 0, self.phone128: 1})
        missing = count.pending_ids.filtered(lambda p: p.kind == 'shortage')
        extra = count.pending_ids.filtered(lambda p: p.kind == 'excess')
        self.assertEqual((missing.product_id, extra.product_id), (self.phone, self.phone128))
        delivery = self.env['stock.picking'].create({
            'picking_type_id': self.wh1.out_type_id.id, 'location_id': self.wh1.lot_stock_id.id,
            'location_dest_id': self.customer.id})
        missing.resolve_swap(extra, picking=delivery, note='Sale to be corrected to the 256GB')
        self.assertEqual((missing.state, extra.state), ('closed', 'closed'))
        self.assertFalse(missing.resolution_ids.move_ids, 'with the corrected entry nothing moves')
        # same again, adjusted in stock: the 256GB out, the 128GB in on its IMEI
        count = self._count({self.phone: 0, self.phone128: 1})
        missing = count.pending_ids.filtered(lambda p: p.kind == 'shortage')
        extra = count.pending_ids.filtered(lambda p: p.kind == 'excess')
        with self.assertRaises(UserError):
            missing.resolve_swap(extra)
        res = missing.resolve_swap(extra, serials=b.name)
        self.assertEqual(res.lot_ids, a | b)
        self.assertEqual(self._quant_lots(self.phone128, self.wh1), b)
        self.assertFalse(self._quant_lots(self.phone, self.wh1))

    def test_wrong_godown_transfer(self):
        e, f = self._phones(self.imeis[7:9], wh=self.wh2)
        extra = self._count({self.phone: 1}, wh=self.wh1).pending_ids
        missing = self._count({self.phone: 1}, wh=self.wh2).pending_ids
        self.assertEqual((extra.difference, missing.difference), (1, -1))
        clerk = new_test_user(self.env, 'clerk2', groups='stock.group_stock_user')
        res = missing.with_user(clerk).resolve_transfer(extra.with_user(clerk), lots=f)
        self.assertEqual(res.lot_ids, f)
        self.assertEqual(self._quant_lots(self.phone, self.wh1), f)
        self.assertEqual(self._quant_lots(self.phone, self.wh2), e)
        self.assertEqual((missing.state, extra.state), ('closed', 'closed'))
        # accessories: no IMEIs at all
        self._move(self.charger, 3, self.supplier, self.wh2.lot_stock_id, days_ago=2)
        extra = self._count({self.charger: 2}, wh=self.wh1).pending_ids
        missing = self._count({self.charger: 1}, wh=self.wh2).pending_ids
        extra.resolve_transfer(missing)
        self.assertEqual((self._stock(self.charger, self.wh1), self._stock(self.charger, self.wh2)), (2, 1))

    def test_recount_replaces_open_items(self):
        self._accessories()
        first = self._count({self.charger: 8, self.battery: 4})
        self.assertEqual(sorted(first.pending_ids.mapped('difference')), [-2])
        self.assertEqual(first.line_ids.filtered(lambda l: l.product_id == self.battery).difference, 0)
        second = self._count({self.charger: 9})
        old = first.pending_ids
        self.assertEqual(old.state, 'superseded')
        self.assertEqual(old.resolution_ids.superseded_by_id, second)
        self.assertEqual(second.pending_ids.difference, -1)
        line = self._line(self._report(), self.charger)
        self.assertEqual(line.pending_qty, -1, 'no double counting after a recount')
        third = self._count({self.charger: 10})
        self.assertFalse(third.pending_ids)
        self.assertEqual(second.pending_ids.state, 'superseded')
        self.assertEqual(self._line(self._report(), self.charger).pending_qty, 0)

    def test_unvalidated_transfers_and_hint(self):
        self._accessories()
        delivery = self.env['stock.picking'].create({
            'picking_type_id': self.wh1.out_type_id.id, 'location_id': self.wh1.lot_stock_id.id,
            'location_dest_id': self.customer.id,
            'move_ids': [(0, 0, {'product_id': self.charger.id, 'product_uom_qty': 1,
                                 'location_id': self.wh1.lot_stock_id.id, 'location_dest_id': self.customer.id})],
        })
        delivery.action_confirm()
        count = self.env['stock.count'].create({'warehouse_id': self.wh1.id})
        count._add_products(self.charger | self.cable)
        self.assertEqual(count.line_ids.mapped('difference'), [0, 0], 'prefilled with the computer stock')
        self.assertIn(delivery, count.open_picking_ids)
        count.line_ids.filtered(lambda l: l.product_id == self.charger).counted_qty = 9
        count.action_confirm()
        self.assertIn(delivery.name, count.pending_ids.hint)
        with self.assertRaises(UserError):
            count.line_ids[0].counted_qty = 5
        with self.assertRaises(UserError):
            count.unlink()

    def test_overdue_and_period_end(self):
        self._accessories()
        count = self.env['stock.count'].create({'warehouse_id': self.wh1.id, 'count_date': self._dt(9)})
        self.env['stock.count.line'].create({'count_id': count.id, 'product_id': self.cable.id, 'counted_qty': 2})
        count.action_confirm()
        item = count.pending_ids
        self.assertEqual((item.computer_qty, item.difference), (3, -1))
        self.company.stock_delta_age_days = 7
        self.assertTrue(item.is_overdue)
        self.assertIn(item, self.env['stock.count.pending'].search([('is_overdue', '=', True)]))
        self.company.stock_delta_age_days = 30
        self.assertNotIn(item, self.env['stock.count.pending'].search([('is_overdue', '=', True)]))
        item.resolve_found()
        # a report for a period ending before the resolution still shows it pending
        old = self._report(date_from=self.today - timedelta(days=12), date_to=self.today - timedelta(days=5))
        self.assertEqual(self._line(old, self.cable).pending_qty, -1)
        self.assertEqual(self._line(self._report(), self.cable).pending_qty, 0)

    def test_count_selected_lines_and_excel(self):
        self._accessories()
        report = self._report()
        action = report.line_ids.filtered(lambda l: l.product_id in (self.charger | self.battery)).action_count_selected()
        counts = self.env['stock.count'].browse(action.get('res_id')) or self.env['stock.count'].search(action['domain'])
        self.assertEqual(set(counts.warehouse_id), {self.wh1, self.wh2})
        self.assertEqual(counts.report_id, report)
        result = report.action_export_xlsx()
        attachment = self.env['ir.attachment'].browse(int(result['url'].split('/')[3].split('?')[0]))
        self.assertTrue(attachment.raw.content.startswith(b'PK'))

    def test_resolve_wizard(self):
        lot = self._phones(self.imeis[9:10], wh=self.wh2)
        extra = self._count({self.phone: 1}, wh=self.wh1).pending_ids
        missing = self._count({self.phone: 0}, wh=self.wh2).pending_ids
        wizard = self.env['stock.count.resolve'].with_context(
            default_pending_ids=(extra | missing).ids).create({})
        self.assertEqual(wizard.kind, 'transfer', 'two godowns, same item: a transfer')
        self.assertTrue(wizard.show_lots)
        self.assertEqual(wizard.available_lot_ids, lot)
        wizard.action_apply()
        self.assertEqual(self._quant_lots(self.phone, self.wh1), lot)
        self.assertEqual((missing.state, extra.state), ('closed', 'closed'))
        self._accessories()
        item = self._count({self.charger: 7}).pending_ids
        action = item.action_resolve()
        wizard = self.env['stock.count.resolve'].with_context(action['context']).create({})
        self.assertEqual((wizard.kind, wizard.qty), ('found', 3))
        wizard.qty = 2
        wizard.action_apply()
        self.assertEqual(item.open_qty, -1)
        wizard = self.env['stock.count.resolve'].with_context(default_pending_ids=item.ids).create(
            {'kind': 'write_off'})
        self.assertEqual(wizard.qty, 1)
        wizard.action_apply()
        self.assertEqual(item.state, 'closed')
        self.assertEqual(self._stock(self.charger), 9)

    def test_write_off_posts_to_loss_account(self):
        Account = self.env['account.account']
        loss = Account.create({'name': 'Stock count loss', 'code': 'SCL999', 'account_type': 'expense'})
        valuation = Account.create({'name': 'Stock valuation (test)', 'code': 'STV999', 'account_type': 'asset_current'})
        categ = self.env['product.category'].create({
            'name': 'Valued accessories', 'property_valuation': 'real_time',
            'property_stock_valuation_account_id': valuation.id})
        item_product = self.env['product.product'].create({
            'name': 'Smart Watch', 'is_storable': True, 'type': 'consu', 'categ_id': categ.id,
            'standard_price': 1500})
        self.assertEqual(item_product.valuation, 'real_time')
        self._move(item_product, 4, self.supplier, self.wh1.lot_stock_id, days_ago=2)
        self.company.stock_delta_loss_account_id = loss
        item = self._count({item_product: 3}).pending_ids
        res = item.resolve_write_off()
        entry = res.move_ids.account_move_id
        self.assertTrue(entry, 'the write-off is posted in accounting')
        self.assertEqual(entry.date, fields.Date.context_today(entry))
        loss_line = entry.line_ids.filtered(lambda l: l.account_id == loss)
        self.assertEqual(loss_line.debit, 1500)
