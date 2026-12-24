"""Tally-style reports with drill-down, built on Odoo's own journal items and stock moves.

Groups follow Tally's primary groups but are derived from Odoo's account types,
so no extra group records are needed. Parties (partners) are shown as their
own ledgers under Sundry Debtors and Sundry Creditors.

Every row carries a ``node`` key; asking ``tree(node)`` returns that row's
children, which is how Enter drills down and Esc steps back in the UI.
"""
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# key: (label, parent key or None, side) side: 'bs_liab', 'bs_asset', 'pl_exp', 'pl_inc'
GROUPS = {
    'capital': ('Capital Account', None, 'bs_liab'),
    'loans': ('Loans (Liability)', None, 'bs_liab'),
    'current_liabilities': ('Current Liabilities', None, 'bs_liab'),
    'sundry_creditors': ('Sundry Creditors', 'current_liabilities', 'bs_liab'),
    'duties_taxes': ('Duties & Taxes', 'current_liabilities', 'bs_liab'),
    'fixed_assets': ('Fixed Assets', None, 'bs_asset'),
    'current_assets': ('Current Assets', None, 'bs_asset'),
    'stock_in_hand': ('Stock-in-Hand', 'current_assets', 'bs_asset'),
    'sundry_debtors': ('Sundry Debtors', 'current_assets', 'bs_asset'),
    'cash_in_hand': ('Cash-in-Hand', 'current_assets', 'bs_asset'),
    'bank_accounts': ('Bank Accounts', 'current_assets', 'bs_asset'),
    'sales': ('Sales Accounts', None, 'pl_inc'),
    'indirect_incomes': ('Indirect Incomes', None, 'pl_inc'),
    'direct_expenses': ('Direct Expenses', None, 'pl_exp'),
    'indirect_expenses': ('Indirect Expenses', None, 'pl_exp'),
    'suspense': ('Suspense A/c', None, 'bs_liab'),
}
GROUP_ORDER = list(GROUPS)

TYPE_TO_GROUP = {
    'equity': 'capital', 'equity_retained': 'capital', 'equity_unaffected': 'capital',
    'liability_non_current': 'loans',
    'liability_current': 'current_liabilities', 'liability_credit_card': 'current_liabilities',
    'liability_payable': 'sundry_creditors',
    'asset_fixed': 'fixed_assets', 'asset_non_current': 'fixed_assets',
    'asset_current': 'current_assets', 'asset_prepayments': 'current_assets',
    'asset_receivable': 'sundry_debtors',
    'income': 'sales', 'income_other': 'indirect_incomes',
    'expense_direct_cost': 'direct_expenses',
    'expense': 'indirect_expenses', 'expense_other': 'indirect_expenses',
    'expense_depreciation': 'indirect_expenses',
    'off_balance': 'suspense',
}
PARTY_GROUPS = ('sundry_debtors', 'sundry_creditors')


class TallyReport(models.AbstractModel):
    _name = 'tally.report'
    _description = 'Tally reports'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _dates(self, date_from, date_to):
        company = self.env.company
        today = fields.Date.context_today(self)
        date_to = fields.Date.to_date(date_to) or today
        date_from = fields.Date.to_date(date_from) or company.compute_fiscalyear_dates(date_to)['date_from']
        if date_from > date_to:
            raise UserError(_('The period starts after it ends.'))
        return date_from, date_to

    def _base_domain(self):
        return [('parent_state', '=', 'posted'), ('company_id', '=', self.env.company.id)]

    def _special_accounts(self):
        """Tax accounts, cash accounts and stock valuation accounts, for the sub-groups."""
        company = self.env.company
        tax_accounts = self.env['account.tax.repartition.line'].sudo().search([
            ('company_id', '=', company.id), ('account_id', '!=', False)]).account_id
        cash_accounts = self.env['account.journal'].sudo().search([
            ('company_id', '=', company.id), ('type', '=', 'cash')]).default_account_id
        stock_accounts = self.env['account.account']
        categ = self.env['product.category'].sudo().with_company(company).search([])
        if 'property_stock_valuation_account_id' in categ._fields:
            stock_accounts = categ.mapped('property_stock_valuation_account_id')
        return set(tax_accounts.ids), set(cash_accounts.ids), set(stock_accounts.ids)

    def _group_of(self, account, special):
        tax_ids, cash_ids, stock_ids = special
        if account.id in tax_ids:
            return 'duties_taxes'
        if account.account_type == 'asset_cash':
            return 'cash_in_hand' if account.id in cash_ids else 'bank_accounts'
        if account.id in stock_ids:
            return 'stock_in_hand'
        return TYPE_TO_GROUP.get(account.account_type, 'suspense')

    def _balances(self, date_from, date_to, extra_domain=None, by_partner=False):
        """{key: [opening, debit, credit]} where key is account id or (account id, partner id).

        Opening counts all earlier entries for balance-sheet accounts and only this
        financial year's for income and expense accounts, as Tally does.
        """
        MoveLine = self.env['account.move.line'].sudo()
        groupby = ['account_id', 'partner_id'] if by_partner else ['account_id']
        base = self._base_domain() + (extra_domain or [])
        result = defaultdict(lambda: [0.0, 0.0, 0.0])
        fy_start = self.env.company.compute_fiscalyear_dates(date_from)['date_from']

        def key_of(row):
            if by_partner:
                return (row[0].id, row[1].id)
            return row[0].id

        for row in MoveLine._read_group(base + [('date', '<', date_from)], groupby, ['balance:sum']):
            account = row[0]
            if not account.include_initial_balance:
                continue
            result[key_of(row)][0] += row[-1]
        if fy_start < date_from:
            for row in MoveLine._read_group(base + [('date', '>=', fy_start), ('date', '<', date_from),
                                                    ('account_id.include_initial_balance', '=', False)],
                                            groupby, ['balance:sum']):
                result[key_of(row)][0] += row[-1]
        for row in MoveLine._read_group(base + [('date', '>=', date_from), ('date', '<=', date_to)],
                                        groupby, ['debit:sum', 'credit:sum']):
            vals = result[key_of(row)]
            vals[1] += row[-2]
            vals[2] += row[-1]
        return result

    def _visible_accounts(self, ids):
        return self.env['account.account'].search([('id', 'in', list(ids))])

    def _visible_partners(self, ids):
        return self.env['res.partner'].with_context(active_test=False).search([('id', 'in', [i for i in ids if i])])

    @staticmethod
    def _row(node, label, vals, kind, **extra):
        opening, debit, credit = vals
        row = {'node': node, 'label': label, 'kind': kind,
               'opening': opening, 'debit': debit, 'credit': credit,
               'closing': opening + debit - credit}
        row.update(extra)
        return row

    @staticmethod
    def _sum(rows):
        total = [0.0, 0.0, 0.0]
        for r in rows:
            total[0] += r['opening']
            total[1] += r['debit']
            total[2] += r['credit']
        return total

    # ------------------------------------------------------------------
    # Group tree (Trial Balance, Group Summary, drill-down)
    # ------------------------------------------------------------------
    @api.model
    def tree(self, node=None, date_from=None, date_to=None):
        date_from, date_to = self._dates(date_from, date_to)
        balances = self._balances(date_from, date_to)
        accounts = self._visible_accounts(balances.keys()) | self.env['account.account'].search(
            [('company_ids', 'in', self.env.company.id)])
        special = self._special_accounts()
        group_accounts = defaultdict(lambda: self.env['account.account'])
        for account in accounts:
            group_accounts[self._group_of(account, special)] |= account

        def account_vals(account):
            # a parent account includes its children's balances
            total = [0.0, 0.0, 0.0]
            for acc in accounts.filtered(lambda a: account.id in a.parent_path.split('/')[:-1] or a == account) \
                    if account.parent_path else account:
                for i, v in enumerate(balances.get(acc.id, (0.0, 0.0, 0.0))):
                    total[i] += v
            return total

        def group_rows(gkey):
            rows = []
            for sub in [k for k in GROUP_ORDER if GROUPS[k][1] == gkey]:
                sub_rows = group_rows(sub)
                vals = self._sum(sub_rows)
                rows.append(self._row('grp:%s' % sub, self.env._(GROUPS[sub][0]), vals, 'group'))
            members = group_accounts.get(gkey, self.env['account.account'])
            for account in members.filtered(lambda a: not a.parent_id or a.parent_id not in members):
                has_children = bool(accounts.filtered(lambda a: a.parent_id == account))
                drill = 'parties' if gkey in PARTY_GROUPS else ('accounts' if has_children else 'ledger')
                rows.append(self._row('acc:%s' % account.id, account.name, account_vals(account), 'account',
                                      code=account.code, account_id=account.id, drill=drill))
            return rows

        title = _('Trial Balance')
        if not node:
            rows = []
            for gkey in GROUP_ORDER:
                if GROUPS[gkey][1]:
                    continue
                children = group_rows(gkey)
                vals = self._sum(children)
                rows.append(self._row('grp:%s' % gkey, self.env._(GROUPS[gkey][0]), vals, 'group'))
        elif node.startswith('grp:'):
            gkey = node[4:]
            if gkey not in GROUPS:
                raise UserError(_('Unknown group.'))
            title = self.env._(GROUPS[gkey][0])
            rows = group_rows(gkey)
        elif node.startswith('acc:'):
            account = self._visible_accounts([int(node[4:])])
            if not account:
                raise UserError(_('This ledger is not available.'))
            title = account.name
            gkey = self._group_of(account, special)
            if gkey in PARTY_GROUPS:
                rows = self._party_rows(account, date_from, date_to)
            else:
                children = accounts.filtered(lambda a: a.parent_id == account)
                rows = [self._row('acc:%s' % c.id, c.name, account_vals(c), 'account', code=c.code,
                                  account_id=c.id, drill='ledger') for c in children]
                if not rows:
                    return {'title': title, 'goto': {'report': 'ledger', 'account_id': account.id}}
        else:
            raise UserError(_('Unknown report node.'))
        rows = [r for r in rows if any(abs(r[k]) > 0.005 for k in ('opening', 'debit', 'credit'))]
        return {'title': title, 'node': node or '', 'date_from': fields.Date.to_string(date_from),
                'date_to': fields.Date.to_string(date_to), 'rows': rows,
                'total': self._row('total', _('Grand Total'), self._sum(rows), 'total')}

    def _party_rows(self, account, date_from, date_to):
        balances = self._balances(date_from, date_to, [('account_id', '=', account.id)], by_partner=True)
        partners = self._visible_partners({pid for (_aid, pid) in balances})
        rows = []
        for (aid, pid), vals in balances.items():
            if not pid:
                rows.append(self._row('ledger:%s:0' % aid, _('(No party)'), vals, 'party',
                                      account_id=aid, partner_id=False, drill='ledger'))
            elif pid in partners.ids:
                partner = partners.browse(pid)
                rows.append(self._row('ledger:%s:%s' % (aid, pid), partner.name, vals, 'party',
                                      account_id=aid, partner_id=pid, drill='ledger'))
        rows.sort(key=lambda r: r['label'].lower())
        return rows

    # ------------------------------------------------------------------
    # Balance Sheet and Profit & Loss
    # ------------------------------------------------------------------
    @api.model
    def balance_sheet(self, date_to=None):
        _date_from, date_to = self._dates(None, date_to)
        tb = self.tree(None, _date_from, date_to)
        by_key = {r['node'][4:]: r for r in tb['rows']}
        pl = self.profit_loss(_date_from, date_to)
        liabilities, assets = [], []
        for gkey in GROUP_ORDER:
            label, parent, side = GROUPS[gkey]
            if parent or gkey not in by_key or side.startswith('pl'):
                continue
            row = dict(by_key[gkey], amount=by_key[gkey]['closing'])
            if side == 'bs_liab':
                row['amount'] = -row['amount']
                liabilities.append(row)
            else:
                assets.append(row)
        # Unclosed profit for the year sits on the liabilities side, as in Tally.
        liabilities.append({'node': 'pl', 'label': _('Profit & Loss A/c'), 'kind': 'pl',
                            'amount': pl['net_profit']})
        diff = sum(r['amount'] for r in assets) - sum(r['amount'] for r in liabilities)
        if abs(diff) > 0.005:
            liabilities.append({'node': '', 'label': _('Difference in opening balances'), 'kind': 'diff',
                                'amount': diff})
        return {'title': _('Balance Sheet'), 'date_to': fields.Date.to_string(date_to),
                'liabilities': liabilities, 'assets': assets,
                'total': sum(r['amount'] for r in assets)}

    @api.model
    def profit_loss(self, date_from=None, date_to=None):
        date_from, date_to = self._dates(date_from, date_to)
        tb = self.tree(None, date_from, date_to)
        expenses, incomes = [], []
        for row in tb['rows']:
            gkey = row['node'][4:]
            side = GROUPS[gkey][2]
            period = row['debit'] - row['credit']
            if side == 'pl_exp':
                expenses.append(dict(row, amount=period))
            elif side == 'pl_inc':
                incomes.append(dict(row, amount=-period))
        net = sum(r['amount'] for r in incomes) - sum(r['amount'] for r in expenses)
        return {'title': _('Profit & Loss A/c'), 'date_from': fields.Date.to_string(date_from),
                'date_to': fields.Date.to_string(date_to),
                'expenses': expenses, 'incomes': incomes, 'net_profit': net,
                'total': max(sum(r['amount'] for r in incomes), sum(r['amount'] for r in expenses))}

    # ------------------------------------------------------------------
    # Ledger vouchers and Day Book
    # ------------------------------------------------------------------
    def _particulars(self, move, skip_account_ids=()):
        if move.partner_id:
            return move.partner_id.name
        partners = move.line_ids.partner_id
        if partners:
            return partners[0].name
        names = [l.account_id.name for l in move.line_ids
                 if l.account_id.id not in skip_account_ids and l.display_type not in ('line_section', 'line_note')]
        return names[0] if names else ''

    @api.model
    def ledger(self, account_id, partner_id=None, date_from=None, date_to=None):
        date_from, date_to = self._dates(date_from, date_to)
        account = self._visible_accounts([account_id])
        if not account:
            raise UserError(_('This ledger is not available.'))
        partner = self.env['res.partner']
        extra = [('account_id', '=', account.id)]
        if partner_id:
            partner = self._visible_partners([partner_id])
            if not partner:
                raise UserError(_('This ledger is not available.'))
            extra.append(('partner_id', '=', partner.id))
        elif partner_id is False:
            extra.append(('partner_id', '=', False))
        opening = self._balances(date_from, date_to, extra).get(account.id, [0.0, 0.0, 0.0])[0]
        lines = self.env['account.move.line'].search(
            self._base_domain() + extra + [('date', '>=', date_from), ('date', '<=', date_to)],
            order='date, move_name, id')
        rows, running = [], opening
        for line in lines:
            running += line.debit - line.credit
            other = line.move_id.line_ids.filtered(lambda l: l.account_id != account and l.display_type not in ('line_section', 'line_note'))
            particulars = (other.partner_id[:1].name if partner_id is None and other.partner_id else '') or \
                (other.account_id[:1].name if other else line.name) or ''
            if partner_id and other:
                particulars = other.sorted(lambda l: -abs(l.balance))[:1].account_id.name
            rows.append({
                'node': 'move:%s' % line.move_id.id, 'move_id': line.move_id.id,
                'date': fields.Date.to_string(line.date), 'particulars': particulars,
                'voucher_type': dict(line.move_id._fields['tally_voucher_type']._description_selection(self.env)).get(line.move_id.tally_voucher_type, ''),
                'number': line.move_id.name, 'ref': line.move_id.ref or '',
                'debit': line.debit, 'credit': line.credit, 'balance': running,
                'narration': line.name or '',
            })
        return {'title': partner.name if partner else account.name,
                'subtitle': _('Ledger Account'), 'account_id': account.id,
                'partner_id': partner.id if partner else partner_id,
                'date_from': fields.Date.to_string(date_from), 'date_to': fields.Date.to_string(date_to),
                'opening': opening, 'rows': rows,
                'total_debit': sum(r['debit'] for r in rows), 'total_credit': sum(r['credit'] for r in rows),
                'closing': running}

    @api.model
    def day_book(self, date_from=None, date_to=None, voucher_type=None):
        date_to = fields.Date.to_date(date_to) or fields.Date.context_today(self)
        date_from = fields.Date.to_date(date_from) or date_to
        domain = [('state', '=', 'posted'), ('company_id', '=', self.env.company.id),
                  ('date', '>=', date_from), ('date', '<=', date_to)]
        if voucher_type:
            domain.append(('tally_voucher_type', '=', voucher_type))
        moves = self.env['account.move'].search(domain, order='date, id')
        labels = dict(self.env['account.move']._fields['tally_voucher_type']._description_selection(self.env))
        rows = []
        for move in moves:
            amount = sum(move.line_ids.mapped('debit'))
            rows.append({
                'node': 'move:%s' % move.id, 'move_id': move.id,
                'date': fields.Date.to_string(move.date), 'particulars': self._particulars(move),
                'voucher_type': labels.get(move.tally_voucher_type, ''), 'voucher_key': move.tally_voucher_type,
                'number': move.name, 'ref': move.ref or '',
                'debit': amount if move.tally_voucher_type in ('payment', 'purchase', 'debit_note', 'contra', 'journal') else 0.0,
                'credit': amount if move.tally_voucher_type in ('receipt', 'sales', 'credit_note') else 0.0,
            })
        return {'title': _('Day Book'), 'date_from': fields.Date.to_string(date_from),
                'date_to': fields.Date.to_string(date_to), 'rows': rows}

    @api.model
    def voucher_detail(self, move_id):
        move = self.env['account.move'].browse(move_id).exists()
        if not move:
            raise UserError(_('This voucher no longer exists.'))
        move.check_access('read')
        labels = dict(move._fields['tally_voucher_type']._description_selection(self.env))
        visible = self._visible_accounts(move.line_ids.account_id.ids)
        lines = []
        for l in move.line_ids.filtered(lambda l: l.display_type not in ('line_section', 'line_note')):
            lines.append({
                'ledger': (l.partner_id.name + ' / ' if l.partner_id and l.account_id.account_type in ('asset_receivable', 'liability_payable') else '')
                + (l.account_id.name if l.account_id in visible else _('(hidden ledger)')),
                'item': l.product_id.display_name or '', 'qty': l.quantity if l.product_id else 0,
                'rate': l.price_unit if l.product_id else 0,
                'debit': l.debit, 'credit': l.credit, 'name': l.name or '',
            })
        return {'move_id': move.id, 'number': move.name, 'date': fields.Date.to_string(move.date),
                'voucher_type': labels.get(move.tally_voucher_type, ''), 'party': move.partner_id.name or '',
                'ref': move.ref or '', 'narration': move.narration and str(move.narration) or '',
                'state': move.state, 'lines': lines, 'amount': move.amount_total or sum(move.line_ids.mapped('debit'))}

    # ------------------------------------------------------------------
    # Outstandings (bills receivable / payable)
    # ------------------------------------------------------------------
    @api.model
    def outstanding(self, kind='receivable', date_to=None):
        date_to = fields.Date.to_date(date_to) or fields.Date.context_today(self)
        account_type = 'asset_receivable' if kind == 'receivable' else 'liability_payable'
        lines = self.env['account.move.line'].search(self._base_domain() + [
            ('account_id.account_type', '=', account_type), ('reconciled', '=', False),
            ('amount_residual', '!=', 0), ('date', '<=', date_to)], order='partner_id, date_maturity, date')
        partners = self._visible_partners(lines.partner_id.ids)
        rows = []
        for line in lines.filtered(lambda l: not l.partner_id or l.partner_id in partners):
            due = line.date_maturity or line.date
            rows.append({
                'node': 'move:%s' % line.move_id.id, 'move_id': line.move_id.id,
                'party': line.partner_id.name or _('(No party)'), 'partner_id': line.partner_id.id,
                'date': fields.Date.to_string(line.date), 'number': line.move_id.name,
                'ref': line.move_id.ref or '', 'due': fields.Date.to_string(due),
                'overdue_days': max((date_to - due).days, 0),
                'pending': line.amount_residual if kind == 'receivable' else -line.amount_residual,
            })
        return {'title': _('Bills Receivable') if kind == 'receivable' else _('Bills Payable'),
                'date_to': fields.Date.to_string(date_to), 'rows': rows,
                'total': sum(r['pending'] for r in rows)}

    # ------------------------------------------------------------------
    # Stock
    # ------------------------------------------------------------------
    @api.model
    def stock_summary(self, warehouse_id=None, date_to=None, categ_id=None):
        date_to = fields.Date.to_date(date_to) or fields.Date.context_today(self)
        ctx = {'to_date': fields.Datetime.to_string(fields.Datetime.to_datetime(date_to).replace(hour=23, minute=59, second=59))}
        if warehouse_id:
            ctx['warehouse_id'] = warehouse_id
        domain = [('is_storable', '=', True)]
        if categ_id:
            domain.append(('categ_id', 'child_of', categ_id))
        products = self.env['product.product'].with_context(**ctx).search(domain, order='categ_id, name')
        groups = defaultdict(list)
        for product in products:
            qty = product.qty_available
            value = product.total_value if 'total_value' in product._fields else qty * product.standard_price
            if abs(qty) < 0.0001 and abs(value) < 0.005:
                continue
            groups[product.categ_id].append({
                'node': 'item:%s' % product.id, 'product_id': product.id, 'label': product.display_name,
                'qty': qty, 'uom': product.uom_id.name, 'rate': value / qty if qty else 0.0, 'value': value,
                'tracking': product.tracking or 'none',
            })
        rows = []
        for categ, items in groups.items():
            rows.append({'node': 'categ:%s' % categ.id, 'label': categ.complete_name, 'kind': 'group',
                         'qty': sum(i['qty'] for i in items), 'value': sum(i['value'] for i in items)})
            rows.extend(dict(i, kind='item', indent=1) for i in items)
        return {'title': _('Stock Summary'), 'date_to': fields.Date.to_string(date_to),
                'warehouse_id': warehouse_id or False, 'rows': rows,
                'total_value': sum(r['value'] for r in rows if r['kind'] == 'item')}

    @api.model
    def stock_item(self, product_id, warehouse_id=None):
        """The IMEIs (or quantities per godown) of one item on hand."""
        product = self.env['product.product'].browse(product_id).exists()
        if not product:
            raise UserError(_('This item no longer exists.'))
        domain = [('product_id', '=', product.id), ('location_id.usage', '=', 'internal'), ('quantity', '>', 0)]
        if warehouse_id:
            wh = self.env['stock.warehouse'].browse(warehouse_id)
            domain.append(('location_id', 'child_of', wh.view_location_id.id))
        quants = self.env['stock.quant'].search(domain, order='in_date, id')
        rows = []
        for q in quants:
            lot = q.lot_id
            rows.append({
                'node': 'imei:%s' % (lot.name or ''), 'imei': lot.name or '', 'imei2': lot.imei2 or '' if lot else '',
                'godown': q.warehouse_id.name or q.location_id.display_name,
                'qty': q.quantity, 'in_date': fields.Datetime.to_string(q.in_date) if q.in_date else '',
                'value': q.value if 'value' in q._fields else 0.0,
            })
        return {'title': product.display_name, 'subtitle': _('Stock on hand'), 'product_id': product.id,
                'rows': rows, 'total_qty': sum(r['qty'] for r in rows)}

    @api.model
    def imei_enquiry(self, imei):
        lot = self.env['stock.lot'].find_by_imei(imei)
        if not lot:
            return {'found': False, 'message': _('No handset with IMEI %s.', imei)}
        move_lines = self.env['stock.move.line'].search(
            [('lot_id', '=', lot.id), ('state', '=', 'done')], order='date, id')
        history = []
        for ml in move_lines:
            move = ml.move_id
            invoice = move.sale_line_id.invoice_lines.move_id[:1] if 'sale_line_id' in move._fields and move.sale_line_id else \
                (move.purchase_line_id.invoice_lines.move_id[:1] if 'purchase_line_id' in move._fields and move.purchase_line_id else False)
            history.append({
                'date': fields.Datetime.to_string(ml.date),
                'from': ml.location_id.display_name, 'to': ml.location_dest_id.display_name,
                'party': ml.picking_partner_id.name or move.partner_id.name or '',
                'transfer': ml.picking_id.name or move.reference or '',
                'invoice': invoice.name if invoice else '', 'invoice_id': invoice.id if invoice else False,
            })
        on_hand = lot.quant_ids.filtered(lambda q: q.quantity > 0)
        return {
            'found': True, 'imei': lot.name, 'imei2': lot.imei2 or '', 'product': lot.product_id.display_name,
            'where': ', '.join(on_hand.location_id.mapped('display_name')),
            'sold_on': fields.Date.to_string(lot.sale_date) if lot.sale_date else '',
            'sold_to': lot.sale_partner_id.name or '',
            'warranty_end': fields.Date.to_string(lot.warranty_end) if lot.warranty_end else '',
            'in_warranty': lot.in_warranty, 'history': history,
        }
