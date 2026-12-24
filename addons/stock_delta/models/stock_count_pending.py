from datetime import timedelta

import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.phone_trade.models.imei import normalize_imei

_SPLIT = re.compile(r'[\s,;]+')


def parse_serials(text):
    """Scanned or typed IMEIs, one per line (or separated by commas), without duplicates."""
    seen, tokens = set(), []
    for raw in _SPLIT.split(text or ''):
        token = raw.strip()
        if not token:
            continue
        digits = normalize_imei(token)
        if digits and len(digits) == 15 and not any(c.isalpha() for c in token):
            token = digits
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens

RESOLUTION_KINDS = [
    ('found', 'Found'),
    ('explained', 'Explained by an entry'),
    ('write_off', 'Written off'),
    ('accept', 'Accepted excess'),
    ('transfer', 'Wrong godown (transfer)'),
    ('swap', 'Item swap'),
    ('superseded', 'Replaced by a recount'),
]
ADMIN_KINDS = ('write_off', 'accept', 'swap')


class StockCountPending(models.Model):
    _name = 'stock.count.pending'
    _description = 'Pending Stock Adjustment'
    _order = 'count_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(compute='_compute_name', store=True)
    count_id = fields.Many2one('stock.count', 'Stock Adjustment Record', required=True, ondelete='restrict',
                               index=True, readonly=True)
    line_id = fields.Many2one('stock.count.line', ondelete='set null', readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', 'Godown', required=True, readonly=True, index=True)
    count_date = fields.Datetime(related='count_id.count_date', store=True, string='Counted On')
    product_id = fields.Many2one('product.product', 'Item', required=True, readonly=True, index=True)
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Stock Group')
    is_serial = fields.Boolean(compute='_compute_is_serial', string='Tracked by IMEI')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    computer_qty = fields.Float('Computer', digits='Product Unit', readonly=True)
    counted_qty = fields.Float('Actual', digits='Product Unit', readonly=True)
    difference = fields.Float('Difference', digits='Product Unit', readonly=True,
                              help='Actual - computer at the count')
    kind = fields.Selection([('shortage', 'Shortage'), ('excess', 'Excess')],
                            compute='_compute_kind', store=True)
    resolved_qty = fields.Float('Resolved', digits='Product Unit', compute='_compute_open', store=True)
    open_qty = fields.Float('Pending', digits='Product Unit', compute='_compute_open', store=True,
                            help='Part of the difference not resolved yet (signed like the difference)')
    state = fields.Selection([('open', 'Open'), ('closed', 'Resolved'), ('superseded', 'Replaced by recount')],
                             compute='_compute_open', store=True, index=True)
    age_days = fields.Integer('Age (days)', compute='_compute_age')
    is_overdue = fields.Boolean('Overdue', compute='_compute_age', search='_search_is_overdue')
    hint = fields.Char('Check', readonly=True)
    resolution_ids = fields.One2many('stock.count.resolution', 'pending_id', string='Resolutions', readonly=True)
    resolution_summary = fields.Char('Resolution', compute='_compute_open', store=True)

    @api.depends('count_id.name', 'product_id', 'difference')
    def _compute_name(self):
        for item in self:
            parts = [item.count_id.name or '', item.product_id.display_name or '']
            item.name = '%s · %+g' % (' · '.join(p for p in parts if p), item.difference)

    @api.depends('product_id.tracking')
    def _compute_is_serial(self):
        for item in self:
            item.is_serial = item.product_id.tracking == 'serial'

    @api.depends('difference')
    def _compute_kind(self):
        for item in self:
            item.kind = 'shortage' if item.difference < 0 else 'excess'

    @api.depends('difference', 'resolution_ids.qty', 'resolution_ids.kind')
    def _compute_open(self):
        labels = dict(RESOLUTION_KINDS)
        for item in self:
            resolved = sum(item.resolution_ids.mapped('qty'))
            item.resolved_qty = resolved
            open_qty = item.difference - resolved
            if item.product_id.uom_id.is_zero(open_qty):
                open_qty = 0.0
            item.open_qty = open_qty
            if open_qty:
                item.state = 'open'
            elif 'superseded' in item.resolution_ids.mapped('kind'):
                item.state = 'superseded'
            else:
                item.state = 'closed'
            item.resolution_summary = ', '.join(dict.fromkeys(
                labels[r.kind] for r in item.resolution_ids.sorted('id'))) or False

    @api.depends('count_date', 'state', 'company_id.stock_delta_age_days')
    def _compute_age(self):
        now = fields.Datetime.now()
        for item in self:
            item.age_days = (now - item.count_date).days if item.count_date and item.state == 'open' else 0
            limit = item.company_id.stock_delta_age_days
            item.is_overdue = bool(limit and item.state == 'open' and item.age_days >= limit)

    def _search_is_overdue(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Unsupported search on Overdue.'))
        now = fields.Datetime.now()
        ids = []
        for company in self.env.companies:
            limit = company.stock_delta_age_days
            if not limit:
                continue
            ids += self.search([('company_id', '=', company.id), ('state', '=', 'open'),
                                ('count_date', '<=', now - timedelta(days=limit))]).ids
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in', ids)]

    # ------------------------------------------------------------------
    @api.model
    def _open_qty_by_godown(self, company, warehouse_ids, dt):
        """{(product_id, warehouse_id): open difference at datetime dt}."""
        domain = [('company_id', '=', company.id), ('count_date', '<', dt)]
        if warehouse_ids:
            domain.append(('warehouse_id', 'in', list(warehouse_ids)))
        result = {}
        for item in self.search(domain):
            resolved = sum(r.qty for r in item.resolution_ids if r.date < dt)
            open_qty = item.difference - resolved
            if not item.product_id.uom_id.is_zero(open_qty):
                key = (item.product_id.id, item.warehouse_id.id)
                result[key] = result.get(key, 0.0) + open_qty
        return result

    def _supersede(self, count):
        self.env['stock.count.resolution'].create([{
            'pending_id': item.id, 'kind': 'superseded', 'qty': item.open_qty,
            'superseded_by_id': count.id,
            'note': _('Counted again in %s', count.name),
        } for item in self if item.state == 'open'])

    def action_resolve(self):
        open_items = self.filtered(lambda p: p.state == 'open')
        if not open_items:
            raise UserError(_('Select open pending items.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Resolve Pending Adjustment'),
            'res_model': 'stock.count.resolve',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_pending_ids': open_items.ids},
        }

    # ------------------------------------------------------------------
    # Resolutions. Each returns the resolution record(s) it created.
    # ------------------------------------------------------------------
    def _check_open(self, qty=None):
        for item in self:
            if item.state != 'open':
                raise UserError(_('%s is not open any more.', item.name))
            if qty is not None and (qty <= 0 or item.product_id.uom_id.compare(qty, abs(item.open_qty)) > 0):
                raise UserError(_('Resolve between 0 and %(max)s of %(item)s.',
                                  max=abs(item.open_qty), item=item.name))

    @api.model
    def _check_admin(self, kind):
        if kind in ADMIN_KINDS and not self.env.user.has_group('stock.group_stock_manager'):
            raise AccessError(_('Only Inventory administrators can resolve as "%s": it changes the stock value.',
                                dict(RESOLUTION_KINDS)[kind]))

    def _signed(self, qty):
        self.ensure_one()
        return -qty if self.difference < 0 else qty

    def _add_resolution(self, kind, qty, note=False, **vals):
        self.ensure_one()
        return self.env['stock.count.resolution'].create(dict(
            vals, pending_id=self.id, kind=kind, qty=self._signed(qty), note=note))

    def resolve_found(self, qty=None, note=False):
        """A missing item turned up: the count was wrong, nothing changes in stock."""
        self.ensure_one()
        qty = abs(self.open_qty) if qty is None else qty
        self._check_open(qty)
        if self.kind != 'shortage':
            raise UserError(_('Found is for a shortage. For an excess use "Explained by an entry" or count again.'))
        return self._add_resolution('found', qty, note)

    def resolve_explained(self, qty=None, note=False, picking=None):
        """A late or corrected entry (receipt, delivery, return) explains the difference."""
        self.ensure_one()
        qty = abs(self.open_qty) if qty is None else qty
        self._check_open(qty)
        if not picking and not note:
            raise UserError(_('Pick the transfer that explains the difference, or write what explains it.'))
        return self._add_resolution('explained', qty, note, picking_id=picking.id if picking else False)

    def resolve_write_off(self, qty=None, note=False, lots=None):
        """The shortage is lost: scrap it to the write-off location, dated today.

        For a phone, ``lots`` are the IMEIs written off; without them the handsets received
        longest ago in that godown are taken.
        """
        self.ensure_one()
        self._check_admin('write_off')
        qty = abs(self.open_qty) if qty is None else qty
        self._check_open(qty)
        if self.kind != 'shortage':
            raise UserError(_('Only a shortage can be written off.'))
        dest = self.company_id._stock_delta_writeoff_location()
        moves = self._move_out_of_godown(self.warehouse_id, self.product_id, qty, lots, dest,
                                         _('%s: written off', self.count_id.name), scrap=True)
        return self._add_resolution('write_off', qty, note, move_ids=[(6, 0, moves.ids)],
                                    lot_ids=[(6, 0, moves.move_line_ids.lot_id.ids)])

    def resolve_accept(self, qty=None, note=False, serials=None):
        """The excess is real stock: bring it in with a positive inventory adjustment.

        For a phone, ``serials`` are the IMEIs of the extra handsets (one per piece).
        """
        self.ensure_one()
        self._check_admin('accept')
        qty = abs(self.open_qty) if qty is None else qty
        self._check_open(qty)
        if self.kind != 'excess':
            raise UserError(_('Only an excess can be accepted.'))
        lots = self._lots_for_incoming(self.product_id, qty, serials)
        moves = self._move_into_godown(self.warehouse_id, self.product_id, qty, lots,
                                       _('%s: accepted excess', self.count_id.name))
        return self._add_resolution('accept', qty, note, move_ids=[(6, 0, moves.ids)],
                                    lot_ids=[(6, 0, lots.ids)])

    def resolve_transfer(self, other, note=False, lots=None):
        """Shortage in one godown + excess of the same item in another: one internal transfer.

        For a phone, ``lots`` are the IMEIs moved; without them the handsets received longest
        ago in the shortage godown are moved.
        """
        shortage, excess = self._pair(other)
        if shortage.product_id != excess.product_id:
            raise UserError(_('A wrong-godown transfer needs the same item on both sides. '
                              'For different items use Item swap.'))
        if shortage.warehouse_id == excess.warehouse_id:
            raise UserError(_('Both differences are in %s. A transfer needs two godowns.',
                              shortage.warehouse_id.name))
        qty = min(abs(shortage.open_qty), abs(excess.open_qty))
        dest = excess.warehouse_id.lot_stock_id
        moves = self._move_out_of_godown(shortage.warehouse_id, shortage.product_id, qty, lots, dest,
                                         _('%(a)s / %(b)s: wrong godown', a=shortage.count_id.name,
                                           b=excess.count_id.name))
        vals = {'move_ids': [(6, 0, moves.ids)], 'lot_ids': [(6, 0, moves.move_line_ids.lot_id.ids)]}
        res = shortage._add_resolution('transfer', qty, note, paired_pending_id=excess.id, **vals)
        res |= excess._add_resolution('transfer', qty, note, paired_pending_id=shortage.id, **vals)
        return res

    def resolve_swap(self, other, note=False, picking=None, lots=None, serials=None):
        """Shortage of one item + excess of another in the same godown (e.g. 128GB sold as 256GB).

        With the correcting entry (the sale or purchase fixed to the right item) both close with
        no stock move. Without it, both are adjusted at once: the missing item goes out (``lots``,
        or the oldest handsets) and the found item comes in (``serials`` for a phone).
        """
        shortage, excess = self._pair(other)
        if shortage.warehouse_id != excess.warehouse_id:
            raise UserError(_('An item swap is within one godown. For two godowns use Wrong godown.'))
        if shortage.product_id == excess.product_id:
            raise UserError(_('Both sides are the same item. Use Found or Explained instead.'))
        qty = min(abs(shortage.open_qty), abs(excess.open_qty))
        moves = self.env['stock.move']
        lots_in = self.env['stock.lot']
        if not picking:
            self._check_admin('swap')
            ref = _('%s: item swap', shortage.count_id.name)
            lots_in = excess._lots_for_incoming(excess.product_id, qty, serials)
            loss = shortage._inventory_location(shortage.product_id)
            moves |= shortage._move_out_of_godown(shortage.warehouse_id, shortage.product_id, qty, lots,
                                                  loss, ref, inventory=True)
            moves |= excess._move_into_godown(excess.warehouse_id, excess.product_id, qty, lots_in, ref)
        vals = {'move_ids': [(6, 0, moves.ids)], 'picking_id': picking.id if picking else False,
                'lot_ids': [(6, 0, moves.move_line_ids.lot_id.ids)]}
        res = shortage._add_resolution('swap', qty, note, paired_pending_id=excess.id, **vals)
        res |= excess._add_resolution('swap', qty, note, paired_pending_id=shortage.id, **vals)
        return res

    def _pair(self, other):
        pair = self | other
        if len(pair) != 2:
            raise UserError(_('Pick exactly two pending items: one shortage and one excess.'))
        pair._check_open()
        shortage = pair.filtered(lambda p: p.kind == 'shortage')
        excess = pair.filtered(lambda p: p.kind == 'excess')
        if len(shortage) != 1 or len(excess) != 1:
            raise UserError(_('Pick one shortage and one excess.'))
        return shortage, excess

    # ------------------------------------------------------------------
    # Stock moves
    # ------------------------------------------------------------------
    def _inventory_location(self, product):
        location = product.with_company(self.company_id).property_stock_inventory
        if not location:
            loc_id = self.env['ir.default'].with_company(self.company_id)._get_model_defaults(
                'product.template').get('property_stock_inventory')
            location = self.env['stock.location'].browse(loc_id)
        if not location:
            raise UserError(_('No inventory adjustment location is set for %s.', product.display_name))
        return location

    def _lots_for_incoming(self, product, qty, serials):
        """The serial numbers extra handsets come in on: one IMEI per piece, created if new."""
        self.ensure_one()
        Lot = self.env['stock.lot']
        if product.tracking not in ('serial', 'lot'):
            return Lot
        tokens = parse_serials(serials)
        if product.tracking == 'serial' and len(tokens) != int(qty):
            raise UserError(_('Enter the IMEI of each of the %(qty)s extra %(item)s (%(n)s entered).',
                              qty=int(qty), item=product.display_name, n=len(tokens)))
        if not tokens:
            raise UserError(_('Enter the lot number of the extra %s.', product.display_name))
        lots = Lot
        for token in tokens:
            lot = Lot.search(['|', ('name', '=', token), ('imei2', '=', token),
                              ('product_id', '=', product.id)], limit=1)
            if lot:
                in_stock = self.env['stock.quant'].sudo().search([
                    ('lot_id', '=', lot.id), ('quantity', '>', 0), ('location_id.usage', '=', 'internal')])
                if in_stock:
                    raise UserError(_('IMEI %(imei)s is already in stock in %(where)s. If it was kept in the '
                                      'wrong godown, resolve it as Wrong godown with the shortage there.',
                                      imei=lot.name, where=', '.join(in_stock.location_id.mapped('display_name'))))
            else:
                lot = Lot.create({'name': token, 'product_id': product.id, 'company_id': self.company_id.id})
            lots |= lot
        return lots

    def _move_vals(self, product, qty, src, dest, lot, reference, **extra):
        return dict({
            'product_id': product.id,
            'uom_id': product.uom_id.id,
            'product_uom_qty': qty,
            'company_id': self.company_id.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'state': 'confirmed',
            'picked': True,
            'origin': self.count_id.name,
            'reference': reference,
            'move_line_ids': [(0, 0, {
                'product_id': product.id,
                'uom_id': product.uom_id.id,
                'quantity': qty,
                'location_id': src.id,
                'location_dest_id': dest.id,
                'company_id': self.company_id.id,
                'lot_id': lot.id if lot else False,
            })],
        }, **extra)

    def _move_out_of_godown(self, warehouse, product, qty, lots, dest, reference, scrap=False, inventory=False):
        """Take qty out of the godown's internal locations (where the computer has it) to dest.

        For a phone, the IMEIs given in ``lots`` are taken; without them, the handsets that came
        into the godown first (oldest receipt) are taken.
        """
        self.ensure_one()
        domain = [('product_id', '=', product.id), ('quantity', '>', 0),
                  ('location_id', 'child_of', warehouse.view_location_id.id),
                  ('location_id.usage', '=', 'internal')]
        if lots:
            if product.tracking == 'serial' and len(lots) != int(qty):
                raise UserError(_('Pick %(qty)s IMEI(s) of %(item)s (%(n)s picked).',
                                  qty=int(qty), item=product.display_name, n=len(lots)))
            domain.append(('lot_id', 'in', lots.ids))
        quants = self.env['stock.quant'].sudo().search(domain, order='in_date, id')
        if lots:
            missing = lots - quants.lot_id
            if missing:
                raise UserError(_('IMEI %(imei)s is not in stock in %(godown)s.',
                                  imei=', '.join(missing.mapped('name')), godown=warehouse.name))
        if product.uom_id.compare(sum(quants.mapped('quantity')), qty) < 0:
            raise UserError(_(
                'The computer no longer has %(qty)s of %(item)s in %(godown)s; it may have been sold '
                'or moved since the count. Count it again to replace this difference.',
                qty=qty, item=product.display_name, godown=warehouse.name))
        vals, left = [], qty
        for quant in quants:
            if product.uom_id.compare(left, 0) <= 0:
                break
            take = min(left, quant.quantity)
            vals.append(self._move_vals(product, take, quant.location_id, dest, quant.lot_id, reference,
                                        is_scrap=scrap, is_inventory=inventory))
            left -= take
        moves = self.env['stock.move'].create(vals)
        moves._action_done()
        return moves

    def _move_into_godown(self, warehouse, product, qty, lots, reference):
        self.ensure_one()
        src = self._inventory_location(product)
        if lots and product.tracking == 'serial':
            vals = [self._move_vals(product, 1, src, warehouse.lot_stock_id, lot, reference, is_inventory=True)
                    for lot in lots]
        else:
            vals = [self._move_vals(product, qty, src, warehouse.lot_stock_id, lots[:1] if lots else None,
                                    reference, is_inventory=True)]
        moves = self.env['stock.move'].create(vals)
        moves._action_done()
        return moves


class StockCountResolution(models.Model):
    _name = 'stock.count.resolution'
    _description = 'Pending Stock Adjustment Resolution'
    _order = 'date desc, id desc'

    pending_id = fields.Many2one('stock.count.pending', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='pending_id.company_id', store=True)
    kind = fields.Selection(RESOLUTION_KINDS, required=True)
    qty = fields.Float('Quantity', digits='Product Unit', required=True,
                       help='Signed like the difference it closes')
    date = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    user_id = fields.Many2one('res.users', 'By', default=lambda self: self.env.user, readonly=True)
    note = fields.Text()
    picking_id = fields.Many2one('stock.picking', 'Explained by / corrected in')
    move_ids = fields.Many2many('stock.move', string='Stock Moves', readonly=True)
    lot_ids = fields.Many2many('stock.lot', string='IMEIs', readonly=True,
                               help='The handsets written off, brought in or moved by this resolution')
    paired_pending_id = fields.Many2one('stock.count.pending', 'Paired with', readonly=True)
    superseded_by_id = fields.Many2one('stock.count', 'Replaced by', readonly=True)

    def write(self, vals):
        raise UserError(_('Resolutions are kept as history and cannot be changed.'))
