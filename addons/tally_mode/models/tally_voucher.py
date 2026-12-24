"""Tally voucher engine.

Every Tally-mode screen posts one JSON payload to ``tally.voucher.post_voucher``.
The engine turns it into ordinary Odoo records in one transaction, so a voucher
either saves whole or not at all:

* Sales / Purchase with items  -> sale.order / purchase.order, confirmed, the
  delivery or receipt validated with the exact IMEIs, and the invoice or bill
  created from the order and posted.
* Credit / Debit Note with items -> a return transfer with the IMEIs and a
  customer / vendor credit note.
* Credit / Debit Note without items (schemes, rate differences) -> a credit
  note on ledgers only.
* Receipt / Payment / Contra / Journal -> a journal entry in that voucher
  type's journal; party lines are split per bill and reconciled against the
  bills chosen in the bill-wise popup (Tally's Agst Ref / New Ref / Advance /
  On Account).

Nothing here stores data outside Odoo's own models.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero

from .voucher_types import VOUCHER_TYPES

ITEM_TYPES = ('sales', 'purchase', 'credit_note', 'debit_note')
ENTRY_TYPES = ('receipt', 'payment', 'contra', 'journal')


def _ledger_key(account=None, partner=None):
    if partner:
        return 'p:%s:%s' % (partner.id, account.id)
    return 'a:%s' % account.id


class TallyVoucher(models.AbstractModel):
    _name = 'tally.voucher'
    _description = 'Tally voucher engine'

    # ------------------------------------------------------------------
    # Screen set-up
    # ------------------------------------------------------------------
    @api.model
    def get_session_info(self):
        company = self.env.company
        warehouses = self.env['stock.warehouse'].search_read(
            [('company_id', '=', company.id)], ['name', 'code'])
        return {
            'company': company.name,
            'currency_symbol': company.currency_id.symbol,
            'today': fields.Date.to_string(fields.Date.context_today(self)),
            'fy_start': fields.Date.to_string(company.compute_fiscalyear_dates(
                fields.Date.context_today(self))['date_from']),
            'is_admin': self.env.user.has_group('tally_mode.group_tally_admin'),
            'voucher_types': [{'key': k, 'label': lbl, 'hotkey': hk} for k, lbl, hk in VOUCHER_TYPES],
            'warehouses': warehouses,
            'cash_bank_accounts': self._cash_bank_accounts(),
        }

    def _cash_bank_accounts(self):
        accounts = self.env['account.account'].search([
            ('account_type', '=', 'asset_cash'), ('company_ids', 'in', self.env.company.id)])
        return [{'key': _ledger_key(a), 'name': a.name, 'account_id': a.id} for a in accounts]

    # ------------------------------------------------------------------
    # Lists of values (Tally's pick lists)
    # ------------------------------------------------------------------
    @api.model
    def search_ledgers(self, query='', kind=None, limit=40):
        """Ledgers as Tally shows them: accounts, plus every party as its own ledger.

        kind: None (all), 'cash_bank', 'party', 'sales', 'purchase', 'non_cash'.
        """
        query = (query or '').strip()
        company = self.env.company
        results = []
        if kind != 'party':
            domain = [('company_ids', 'in', company.id), ('account_type', '!=', 'off_balance')]
            if kind == 'cash_bank':
                domain.append(('account_type', '=', 'asset_cash'))
            elif kind == 'non_cash':
                domain.append(('account_type', '!=', 'asset_cash'))
            elif kind == 'sales':
                domain.append(('account_type', 'in', ('income', 'income_other')))
            elif kind == 'purchase':
                domain.append(('account_type', 'in', ('expense', 'expense_direct_cost', 'expense_other')))
            # Parties are shown as their own ledgers; hide the control accounts from pick lists.
            domain.append(('account_type', 'not in', ('asset_receivable', 'liability_payable')))
            if query:
                domain += ['|', ('name', 'ilike', query), ('code', '=ilike', query + '%')]
            for acc in self.env['account.account'].search(domain, limit=limit, order='code'):
                results.append({'key': _ledger_key(acc), 'name': acc.name, 'code': acc.code,
                                'group': dict(acc._fields['account_type']._description_selection(self.env)).get(acc.account_type),
                                'account_id': acc.id, 'partner_id': False})
        if kind in (None, 'party', 'non_cash'):
            pdomain = [('parent_id', '=', False), ('company_id', 'in', (False, company.id))]
            if query:
                pdomain += ['|', '|', ('name', 'ilike', query), ('phone', 'ilike', query), ('vat', 'ilike', query)]
            partners = self.env['res.partner'].search(pdomain, limit=limit, order='name')
            for partner in partners:
                partner = partner.with_company(company)
                rows = []
                if partner.supplier_rank > 0:
                    rows.append((partner.property_account_payable_id, _('Sundry Creditors')))
                if partner.customer_rank > 0 or not rows:
                    rows.insert(0, (partner.property_account_receivable_id, _('Sundry Debtors')))
                for account, group in rows:
                    if not account:
                        continue
                    results.append({'key': _ledger_key(account, partner), 'name': partner.name,
                                    'code': '', 'group': group,
                                    'account_id': account.id, 'partner_id': partner.id})
        return results[: limit * 2]

    @api.model
    def search_items(self, query='', limit=40):
        query = (query or '').strip()
        domain = [('sale_ok', '=', True)] if self.env.context.get('tally_sale') else []
        Product = self.env['product.product']
        products = Product.browse()
        lot = self.env['stock.lot']
        if query:
            products = Product.search(domain + [('barcode', '=', query)], limit=1)
            if not products and query.isdigit() and len(query) >= 14:
                lot = self.env['stock.lot'].find_by_imei(query)
                products = lot.product_id
            if not products:
                products = Product.search(domain + ['|', ('name', 'ilike', query), ('default_code', '=ilike', query + '%')],
                                          limit=limit)
        else:
            products = Product.search(domain, limit=limit)
        return [{
            'id': p.id, 'name': p.display_name, 'uom': p.uom_id.name,
            'tracking': p.tracking or 'none', 'is_handset': bool(p.categ_id.imei_tracking),
            'sale_price': p.lst_price, 'cost': p.standard_price,
            'qty_available': p.qty_available,
            'imei': lot.name if lot else False,
        } for p in products]

    @api.model
    def lookup_imei(self, imei, product_id=None, warehouse_id=None, purpose='sale'):
        """Check one scanned IMEI for a voucher line.

        purpose 'sale' / 'debit_note': the unit must be in stock (in the godown if given).
        purpose 'credit_note': the unit must be with a customer.
        purpose 'purchase': the IMEI must be new.
        """
        from odoo.addons.phone_trade.models.imei import imei_problem, normalize_imei
        digits = normalize_imei(imei or '')
        lot = self.env['stock.lot'].find_by_imei(digits)
        if purpose == 'purchase':
            problem = imei_problem(digits) if (not product_id or self.env['product.product'].browse(product_id).categ_id.imei_tracking) else None
            if lot:
                return {'ok': False, 'message': _('IMEI %s is already on %s.', digits, lot.product_id.display_name)}
            if problem:
                return {'ok': False, 'message': _('IMEI %s %s.', digits, problem)}
            return {'ok': True, 'imei': digits}
        if not lot:
            return {'ok': False, 'message': _('No handset with IMEI %s.', digits)}
        if product_id and lot.product_id.id != product_id:
            return {'ok': False, 'message': _('IMEI %s is a %s.', digits, lot.product_id.display_name)}
        quants = lot.quant_ids.filtered(lambda q: q.quantity > 0)
        if purpose in ('sale', 'debit_note'):
            internal = quants.filtered(lambda q: q.location_id.usage == 'internal')
            if warehouse_id:
                wh = self.env['stock.warehouse'].browse(warehouse_id)
                internal = internal.filtered(lambda q: q.location_id._child_of(wh.view_location_id))
            if not internal:
                return {'ok': False, 'message': _('IMEI %s is not in stock here.', digits)}
        elif purpose == 'credit_note':
            if not quants.filtered(lambda q: q.location_id.usage == 'customer'):
                return {'ok': False, 'message': _('IMEI %s is not with a customer.', digits)}
        return {'ok': True, 'imei': lot.name, 'lot_id': lot.id, 'product_id': lot.product_id.id,
                'product': lot.product_id.display_name}

    @api.model
    def open_bills(self, partner_id, account_id):
        """Open bills of a party, for the bill-wise allocation popup."""
        lines = self.env['account.move.line'].search([
            ('partner_id', '=', partner_id),
            ('account_id', '=', account_id),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
            ('amount_residual', '!=', 0),
        ], order='date_maturity, date, id')
        return [{
            'line_id': line.id,
            'name': line.move_id.name,
            'ref': line.move_id.ref or '',
            'date': fields.Date.to_string(line.date),
            'due': fields.Date.to_string(line.date_maturity or line.date),
            'amount': abs(line.amount_residual),
            'dr_cr': 'dr' if line.amount_residual > 0 else 'cr',
        } for line in lines]

    # ------------------------------------------------------------------
    # Posting
    # ------------------------------------------------------------------
    @api.model
    def post_voucher(self, payload):
        vtype = payload.get('type')
        if vtype in ITEM_TYPES:
            has_items = bool(payload.get('items'))
            if has_items:
                moves = getattr(self, '_post_%s_items' % vtype)(payload)
            elif vtype in ('credit_note', 'debit_note', 'sales', 'purchase'):
                moves = self._post_ledger_invoice(payload)
        elif vtype in ENTRY_TYPES:
            moves = self._post_entry(payload)
        else:
            raise UserError(_('Unknown voucher type %s.', vtype))
        return {
            'move_ids': moves.ids,
            'names': moves.mapped('name'),
            'message': _('%(type)s %(names)s saved.', type=dict(
                (k, lbl) for k, lbl, _hk in VOUCHER_TYPES)[vtype], names=', '.join(moves.mapped('name'))),
        }

    # -- helpers -------------------------------------------------------
    def _date(self, payload):
        return fields.Date.to_date(payload.get('date')) or fields.Date.context_today(self)

    def _partner(self, payload):
        partner = self.env['res.partner'].browse(payload.get('partner_id') or 0).exists()
        if not partner:
            raise UserError(_('Choose the party.'))
        return partner

    def _warehouse(self, payload):
        wh = self.env['stock.warehouse'].browse(payload.get('warehouse_id') or 0).exists()
        if not wh:
            wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        if not wh:
            raise UserError(_('Create a godown (warehouse) first.'))
        return wh

    def _check_items(self, items):
        if not items:
            raise UserError(_('Add at least one item.'))
        Product = self.env['product.product']
        for item in items:
            product = Product.browse(item.get('product_id') or 0).exists()
            if not product:
                raise UserError(_('An item line has no item.'))
            qty = float(item.get('qty') or 0)
            if qty <= 0:
                raise UserError(_('Quantity of %s must be more than zero.', product.display_name))
            if product.tracking == 'serial':
                imeis = item.get('imeis') or []
                if len(imeis) != int(qty) or qty != int(qty):
                    raise UserError(_('%(product)s needs %(qty)s IMEI(s); %(n)s given.',
                                      product=product.display_name, qty=qty, n=len(imeis)))
                numbers = [self._imei_parts(i)[0] for i in imeis]
                if len(set(numbers)) != len(numbers):
                    raise UserError(_('The same IMEI is entered twice for %s.', product.display_name))
            item['_product'] = product
            item['_qty'] = qty
        return items

    @staticmethod
    def _imei_parts(entry):
        from odoo.addons.phone_trade.models.imei import normalize_imei
        if isinstance(entry, dict):
            return normalize_imei(entry.get('imei') or ''), normalize_imei(entry.get('imei2') or '') or False
        return normalize_imei(entry or ''), False

    def _taxes(self, item, product, kind):
        if 'tax_ids' in item and item['tax_ids'] is not None:
            return [(6, 0, item['tax_ids'])]
        return None  # let Odoo compute from the product

    def _fill_picking(self, picking, items, outgoing):
        """Put the exact IMEIs (or quantities) on a transfer and validate it."""
        Lot = self.env['stock.lot']
        by_product = {}
        for item in items:
            by_product.setdefault(item['_product'].id, []).append(item)
        for move in picking.move_ids:
            product_items = by_product.get(move.product_id.id, [])
            if move.product_id.tracking in ('serial', 'lot'):
                move.move_line_ids.unlink()
                vals_list = []
                for item in product_items:
                    for entry in item.get('imeis') or []:
                        imei, imei2 = self._imei_parts(entry)
                        lot = Lot.search([('product_id', '=', move.product_id.id), ('name', '=', imei)], limit=1)
                        if outgoing:
                            if not lot:
                                lot = Lot.find_by_imei(imei, move.product_id.id)
                            if not lot:
                                raise UserError(_('No %(product)s with IMEI %(imei)s.',
                                                  product=move.product_id.display_name, imei=imei))
                            quant = lot.quant_ids.filtered(
                                lambda q: q.quantity > 0 and q.location_id._child_of(move.location_id))[:1]
                            if not quant:
                                raise UserError(_('IMEI %(imei)s is not in %(loc)s.',
                                                  imei=lot.name, loc=move.location_id.display_name))
                            src = quant.location_id
                        else:
                            if not lot:
                                lot = Lot.create({'name': imei, 'imei2': imei2,
                                                  'product_id': move.product_id.id,
                                                  'company_id': picking.company_id.id})
                            elif imei2 and not lot.imei2:
                                lot.imei2 = imei2
                            src = move.location_id
                        vals_list.append({
                            'move_id': move.id, 'picking_id': picking.id,
                            'product_id': move.product_id.id, 'lot_id': lot.id,
                            'quantity': 1 if move.product_id.tracking == 'serial' else item['_qty'],
                            'location_id': src.id, 'location_dest_id': move.location_dest_id.id,
                            'uom_id': move.product_id.uom_id.id,
                        })
                self.env['stock.move.line'].create(vals_list)
            else:
                move.quantity = move.product_uom_qty
            move.picked = True
        res = picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=picking.ids,
                                   skip_sms=True, skip_expired=True).button_validate()
        if picking.state != 'done':
            raise UserError(_('Could not complete %(picking)s (%(res)s).', picking=picking.name, res=res))
        return picking

    def _apply_narration(self, moves, payload):
        vals = {}
        if payload.get('narration'):
            vals['narration'] = payload['narration']
        if vals:
            moves.write(vals)

    # -- sales and purchase with items -------------------------------
    def _post_sales_items(self, payload):
        partner = self._partner(payload)
        wh = self._warehouse(payload)
        items = self._check_items(payload.get('items'))
        date = self._date(payload)
        lines = []
        for item in items:
            vals = {'product_id': item['_product'].id, 'product_uom_qty': item['_qty']}
            if item.get('rate') not in (None, ''):
                vals['price_unit'] = float(item['rate'])
            if item.get('discount'):
                vals['discount'] = float(item['discount'])
            taxes = self._taxes(item, item['_product'], 'sale')
            if taxes is not None:
                vals['tax_ids'] = taxes
            lines.append((0, 0, vals))
        order = self.env['sale.order'].create({
            'partner_id': partner.id, 'warehouse_id': wh.id,
            'date_order': fields.Datetime.to_datetime(date),
            'client_order_ref': payload.get('ref') or False,
            'order_line': lines,
        })
        order.action_confirm()
        for picking in order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
            self._fill_picking(picking, items, outgoing=True)
        invoices = order._create_invoices()
        invoices.write({'invoice_date': date, 'date': date})
        self._apply_narration(invoices, payload)
        invoices.action_post()
        return invoices

    def _post_purchase_items(self, payload):
        partner = self._partner(payload)
        wh = self._warehouse(payload)
        items = self._check_items(payload.get('items'))
        date = self._date(payload)
        lines = []
        for item in items:
            vals = {'product_id': item['_product'].id, 'product_qty': item['_qty']}
            if item.get('rate') not in (None, ''):
                vals['price_unit'] = float(item['rate'])
            if item.get('discount'):
                vals['discount'] = float(item['discount'])
            taxes = self._taxes(item, item['_product'], 'purchase')
            if taxes is not None:
                vals['tax_ids'] = taxes
            lines.append((0, 0, vals))
        order = self.env['purchase.order'].create({
            'partner_id': partner.id, 'picking_type_id': wh.in_type_id.id,
            'date_order': fields.Datetime.to_datetime(date),
            'partner_ref': payload.get('ref') or False,
            'order_line': lines,
        })
        order.button_confirm()
        for picking in order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
            self._fill_picking(picking, items, outgoing=False)
        order.action_create_invoice()
        bills = order.invoice_ids.filtered(lambda m: m.state == 'draft')
        bills.write({'invoice_date': date, 'date': date, 'ref': payload.get('ref') or order.name})
        self._apply_narration(bills, payload)
        bills.action_post()
        return bills

    # -- returns with items -----------------------------------------
    def _post_return_items(self, payload, customer):
        partner = self._partner(payload)
        wh = self._warehouse(payload)
        items = self._check_items(payload.get('items'))
        date = self._date(payload)
        if customer:
            picking_type = wh.in_type_id
            src = self.env.ref('stock.stock_location_customers')
            dest = wh.lot_stock_id
            move_type, tax_scope = 'out_refund', 'sale'
        else:
            picking_type = wh.out_type_id
            src = wh.lot_stock_id
            dest = self.env.ref('stock.stock_location_suppliers')
            move_type, tax_scope = 'in_refund', 'purchase'
        picking = self.env['stock.picking'].create({
            'partner_id': partner.id, 'picking_type_id': picking_type.id,
            'location_id': src.id, 'location_dest_id': dest.id,
            'origin': payload.get('ref') or _('Return'),
            'move_ids': [(0, 0, {
                'product_id': item['_product'].id, 'product_uom_qty': item['_qty'],
                'uom_id': item['_product'].uom_id.id,
                'location_id': src.id, 'location_dest_id': dest.id,
            }) for item in items],
        })
        picking.action_confirm()
        if customer:
            # Units come back from the customer: they are lots that already exist.
            for item in items:
                for entry in item.get('imeis') or []:
                    imei, _imei2 = self._imei_parts(entry)
                    if not self.env['stock.lot'].search([('product_id', '=', item['_product'].id), ('name', '=', imei)]):
                        lot = self.env['stock.lot'].find_by_imei(imei, item['_product'].id)
                        if not lot:
                            raise UserError(_('No %(product)s with IMEI %(imei)s was sold.',
                                              product=item['_product'].display_name, imei=imei))
        self._fill_picking(picking, items, outgoing=customer is False)
        refund_lines = []
        for item in items:
            vals = {'product_id': item['_product'].id, 'quantity': item['_qty']}
            if item.get('rate') not in (None, ''):
                vals['price_unit'] = float(item['rate'])
            if item.get('discount'):
                vals['discount'] = float(item['discount'])
            taxes = self._taxes(item, item['_product'], tax_scope)
            if taxes is not None:
                vals['tax_ids'] = taxes
            refund_lines.append((0, 0, vals))
        refund = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id,
            'invoice_date': date, 'date': date,
            'journal_id': self.env['account.journal']._tally_journal('credit_note' if customer else 'debit_note').id,
            'ref': payload.get('ref') or picking.name,
            'narration': payload.get('narration') or False,
            'invoice_line_ids': refund_lines,
            'tally_voucher_type': 'credit_note' if customer else 'debit_note',
        })
        refund.action_post()
        return refund

    def _post_credit_note_items(self, payload):
        return self._post_return_items(payload, customer=True)

    def _post_debit_note_items(self, payload):
        return self._post_return_items(payload, customer=False)

    # -- invoices on ledgers only (schemes, price drops, services) ---
    def _post_ledger_invoice(self, payload):
        vtype = payload['type']
        move_type = {'sales': 'out_invoice', 'purchase': 'in_invoice',
                     'credit_note': 'out_refund', 'debit_note': 'in_refund'}[vtype]
        partner = self._partner(payload)
        if payload.get('party_side') == 'supplier' and vtype == 'credit_note':
            move_type = 'in_refund'  # a credit note received from a brand or distributor
        lines = []
        for line in payload.get('ledgers') or []:
            amount = float(line.get('amount') or 0)
            if float_is_zero(amount, precision_digits=2):
                continue
            account = self.env['account.account'].browse(line.get('account_id') or 0).exists()
            if not account:
                raise UserError(_('A ledger line has no ledger.'))
            vals = {'account_id': account.id, 'name': line.get('name') or account.name,
                    'quantity': 1, 'price_unit': amount, 'tax_ids': [(6, 0, line.get('tax_ids') or [])]}
            lines.append((0, 0, vals))
        if not lines:
            raise UserError(_('Add at least one ledger with an amount.'))
        date = self._date(payload)
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id,
            'invoice_date': date, 'date': date, 'ref': payload.get('ref') or False,
            'narration': payload.get('narration') or False,
            'invoice_line_ids': lines,
            'tally_voucher_type': vtype,
        })
        move.action_post()
        return move

    # -- receipts, payments, contra, journal ------------------------
    def _resolve_ledger(self, line):
        account = self.env['account.account'].browse(line.get('account_id') or 0).exists()
        partner = self.env['res.partner'].browse(line.get('partner_id') or 0).exists()
        if not account and partner:
            account = partner.property_account_receivable_id
        if not account:
            raise UserError(_('A line has no ledger.'))
        return account, partner

    def _post_entry(self, payload):
        vtype = payload['type']
        date = self._date(payload)
        journal = self.env['account.journal']._tally_journal(vtype)
        if not journal:
            raise UserError(_('No journal for %s vouchers.', vtype))
        currency_round = self.env.company.currency_id.round
        move_lines = []
        allocations = []  # (index in move_lines, open line to reconcile with)
        total_dr = total_cr = 0.0

        def add_line(account, partner, amount, side, name, bill_line=None):
            nonlocal total_dr, total_cr
            amount = currency_round(amount)
            if float_is_zero(amount, precision_digits=2):
                return
            vals = {'account_id': account.id, 'partner_id': partner.id if partner else False,
                    'name': name or payload.get('narration') or False,
                    'debit': amount if side == 'dr' else 0.0,
                    'credit': amount if side == 'cr' else 0.0}
            move_lines.append(vals)
            if side == 'dr':
                total_dr += amount
            else:
                total_cr += amount
            if bill_line:
                allocations.append((len(move_lines) - 1, bill_line))

        lines = payload.get('lines') or []
        if not lines:
            raise UserError(_('Add at least one ledger.'))
        # In Tally's single-entry mode the cash/bank ledger is given once at the top.
        default_side = {'receipt': 'cr', 'payment': 'dr', 'contra': 'dr'}.get(vtype)
        for line in lines:
            account, partner = self._resolve_ledger(line)
            side = line.get('dr_cr') or default_side
            if side not in ('dr', 'cr'):
                raise UserError(_('Each journal line must be Dr or Cr.'))
            amount = float(line.get('amount') or 0)
            if amount < 0:
                raise UserError(_('Amounts must be positive; use Dr or Cr instead.'))
            bills = line.get('bills') or []
            if partner and bills:
                allocated = 0.0
                for bill in bills:
                    bamount = float(bill.get('amount') or 0)
                    allocated += bamount
                    bill_line = False
                    name = bill.get('name')
                    if bill.get('type') == 'agst':
                        bill_line = self.env['account.move.line'].browse(bill.get('line_id') or 0).exists()
                        if not bill_line or bill_line.partner_id != partner or bill_line.account_id != account:
                            raise UserError(_('A chosen bill does not belong to %s.', partner.name))
                        name = name or _('Agst Ref %s', bill_line.move_id.name)
                    elif bill.get('type') == 'advance':
                        name = name or _('Advance')
                    elif bill.get('type') == 'on_account':
                        name = name or _('On Account')
                    else:
                        name = name or _('New Ref')
                    add_line(account, partner, bamount, side, name, bill_line)
                if float_compare(allocated, amount, precision_digits=2) != 0:
                    raise UserError(_('Bill-wise amounts for %(party)s add up to %(alloc)s, not %(amount)s.',
                                      party=partner.name, alloc=allocated, amount=amount))
            else:
                add_line(account, partner, amount, side, line.get('name'))

        if vtype in ('receipt', 'payment', 'contra'):
            cash_account = self.env['account.account'].browse(payload.get('account_id') or 0).exists()
            if not cash_account:
                raise UserError(_('Choose the cash or bank account.'))
            if vtype in ('receipt', 'payment') and cash_account.account_type != 'asset_cash':
                raise UserError(_('%s is not a cash or bank ledger.', cash_account.name))
            if vtype == 'contra':
                bad = [ml for ml in move_lines if self.env['account.account'].browse(ml['account_id']).account_type != 'asset_cash']
                if bad or cash_account.account_type != 'asset_cash':
                    raise UserError(_('A contra voucher moves money only between cash and bank ledgers.'))
            diff = currency_round(total_dr - total_cr)
            if diff > 0:
                add_line(cash_account, None, diff, 'cr', payload.get('narration'))
            elif diff < 0:
                add_line(cash_account, None, -diff, 'dr', payload.get('narration'))
        elif float_compare(total_dr, total_cr, precision_digits=2) != 0:
            raise UserError(_('Debit %(dr)s and credit %(cr)s are not equal.', dr=total_dr, cr=total_cr))

        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': date,
            'ref': payload.get('ref') or False, 'narration': payload.get('narration') or False,
            'tally_voucher_type': vtype,
            'line_ids': [(0, 0, vals) for vals in move_lines],
        })
        move.action_post()
        line_records = move.line_ids.sorted('id')
        # line_ids keep creation order; match allocations by position
        if allocations:
            ordered = list(line_records)
            for index, bill_line in allocations:
                (ordered[index] | bill_line).reconcile()
        return move
