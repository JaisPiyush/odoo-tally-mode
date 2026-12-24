import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.phone_trade.models.imei import normalize_imei

from .stock_delta_compute import balance_by_lot

_SPLIT = re.compile(r'[\s,;]+')


class StockCount(models.Model):
    _name = 'stock.count'
    _description = 'Stock Adjustment Record'
    _inherit = ['mail.thread']
    _order = 'count_date desc, id desc'

    name = fields.Char(default='/', readonly=True, copy=False, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one(
        'stock.warehouse', 'Godown', required=True, check_company=True, tracking=True,
        default=lambda self: self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1))
    count_date = fields.Datetime(
        'Counted On', required=True, default=fields.Datetime.now, tracking=True,
        help='When the shelf was counted. The computer stock is taken at this moment.')
    user_id = fields.Many2one('res.users', 'Counted By', default=lambda self: self.env.user)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Pending'),
        ('done', 'Settled'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, readonly=True, tracking=True, copy=False,
        compute='_compute_state', store=True)
    confirmed = fields.Boolean(readonly=True, copy=False)
    cancelled = fields.Boolean(readonly=True, copy=False)
    report_id = fields.Many2one('stock.delta.report', 'From Report', ondelete='set null', readonly=True)
    note = fields.Text()
    line_ids = fields.One2many('stock.count.line', 'count_id', string='Counted Items', copy=True)
    pending_ids = fields.One2many('stock.count.pending', 'count_id', string='Differences', readonly=True)
    difference_count = fields.Integer(compute='_compute_pending_stats')
    open_pending_count = fields.Integer(compute='_compute_pending_stats')
    open_picking_ids = fields.Many2many(
        'stock.picking', compute='_compute_open_pickings', string='Unvalidated Transfers',
        help='Receipts, deliveries and transfers of this godown, planned up to the count time but '
             'not validated. They often explain a difference: check them before resolving.')
    open_picking_count = fields.Integer(compute='_compute_open_pickings')

    @api.depends('confirmed', 'cancelled', 'pending_ids.state')
    def _compute_state(self):
        for count in self:
            if count.cancelled:
                count.state = 'cancel'
            elif not count.confirmed:
                count.state = 'draft'
            elif any(p.state == 'open' for p in count.pending_ids):
                count.state = 'confirmed'
            else:
                count.state = 'done'

    @api.depends('pending_ids.state')
    def _compute_pending_stats(self):
        for count in self:
            count.difference_count = len(count.pending_ids)
            count.open_pending_count = len(count.pending_ids.filtered(lambda p: p.state == 'open'))

    @api.depends('warehouse_id', 'count_date', 'line_ids.product_id')
    def _compute_open_pickings(self):
        for count in self:
            pickings = self.env['stock.picking']
            if count.warehouse_id and count.count_date:
                domain = [
                    ('picking_type_id.warehouse_id', '=', count.warehouse_id.id),
                    ('state', 'not in', ('done', 'cancel')),
                    ('scheduled_date', '<=', count.count_date),
                ]
                products = count.line_ids.product_id
                if products:
                    domain.append(('move_ids.product_id', 'in', products.ids))
                pickings = self.env['stock.picking'].search(domain)
            count.open_picking_ids = pickings
            count.open_picking_count = len(pickings)

    @api.model_create_multi
    def create(self, vals_list):
        counts = super().create(vals_list)
        for count in counts:
            if count.name == '/':
                count.name = self.env['ir.sequence'].with_company(count.company_id).next_by_code(
                    'stock.count', sequence_date=count.count_date) or '/'
        return counts

    def write(self, vals):
        if any(count.state != 'draft' for count in self) and set(vals) & {'warehouse_id', 'count_date', 'company_id'}:
            raise UserError(_('A confirmed Stock Adjustment Record cannot be changed. Resolve its differences instead.'))
        res = super().write(vals)
        if set(vals) & {'warehouse_id', 'count_date'}:
            self.line_ids._refresh_computer()
        return res

    def unlink(self):
        if any(count.confirmed for count in self):
            raise UserError(_('A confirmed Stock Adjustment Record cannot be deleted; it is part of the stock history.'))
        return super().unlink()

    # ------------------------------------------------------------------
    def _add_products(self, products):
        """Add lines prefilled with the computer stock, so only what differs has to be edited."""
        self.ensure_one()
        existing = self.line_ids.product_id
        lines = self.env['stock.count.line'].create([
            {'count_id': self.id, 'product_id': p.id} for p in products if p not in existing])
        for line in lines:
            if line.is_serial:
                line.scanned_serials = line.computer_serials
            else:
                line.counted_qty = line.computer_qty
        return lines

    def action_confirm(self):
        for count in self:
            if count.state != 'draft':
                raise UserError(_('%s is already confirmed.', count.name))
            if not count.line_ids:
                raise UserError(_('Add the counted items first.'))
            count.line_ids._refresh_computer()
            count._supersede_older_pending()
            vals = []
            for line in count.line_ids:
                vals += line._pending_vals()
            self.env['stock.count.pending'].create(vals)
            count.confirmed = True
        return True

    def action_cancel(self):
        for count in self:
            if count.confirmed:
                raise UserError(_('A confirmed Stock Adjustment Record cannot be cancelled. '
                                  'Resolve its differences, or count again to replace them.'))
            count.cancelled = True

    def action_draft(self):
        self.filtered('cancelled').write({'cancelled': False})

    def _supersede_older_pending(self):
        """A recount of an item in a godown replaces its older open differences there."""
        self.ensure_one()
        older = self.env['stock.count.pending'].search([
            ('warehouse_id', '=', self.warehouse_id.id),
            ('product_id', 'in', self.line_ids.product_id.ids),
            ('state', '=', 'open'),
            ('count_id', '!=', self.id),
            ('count_date', '<=', self.count_date),
        ])
        older._supersede(self)

    def action_open_pending(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock_delta.action_stock_count_pending')
        action['domain'] = [('count_id', '=', self.id)]
        action['context'] = {}
        return action

    def action_open_pickings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Unvalidated Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.open_picking_ids.ids)],
        }


class StockCountLine(models.Model):
    _name = 'stock.count.line'
    _description = 'Stock Adjustment Record Line'
    _order = 'count_id, id'

    count_id = fields.Many2one('stock.count', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='count_id.company_id', store=True)
    state = fields.Selection(related='count_id.state')
    warehouse_id = fields.Many2one(related='count_id.warehouse_id', store=True, string='Godown')
    product_id = fields.Many2one(
        'product.product', 'Item', required=True, check_company=True,
        domain=[('is_storable', '=', True)])
    is_serial = fields.Boolean(compute='_compute_is_serial', store=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    computer_qty = fields.Float('Computer', digits='Product Unit', readonly=True,
                                help='Stock in the godown at the count time, from validated moves')
    computer_serials = fields.Text('IMEIs in Computer', readonly=True)
    scanned_serials = fields.Text(
        'IMEIs Found',
        help='Scan or type every IMEI found on the shelf for this item, one per line. '
             'IMEI 1 or IMEI 2 both work.')
    counted_qty = fields.Float('Actual', digits='Product Unit', compute='_compute_counted_qty',
                               store=True, readonly=False)
    difference = fields.Float('Difference', digits='Product Unit', compute='_compute_difference', store=True,
                              help='Actual - computer: negative is a shortage, positive an excess')
    missing_serials = fields.Text('Missing IMEIs', compute='_compute_serial_diff', store=True)
    extra_serials = fields.Text('Extra IMEIs', compute='_compute_serial_diff', store=True)

    @api.depends('product_id.tracking')
    def _compute_is_serial(self):
        for line in self:
            line.is_serial = line.product_id.tracking == 'serial'

    @api.depends('scanned_serials', 'is_serial')
    def _compute_counted_qty(self):
        for line in self:
            if line.is_serial:
                line.counted_qty = len(line._scanned_tokens())

    @api.depends('scanned_serials', 'computer_serials', 'is_serial')
    def _compute_serial_diff(self):
        for line in self:
            if not line.is_serial:
                line.missing_serials = line.extra_serials = False
                continue
            missing, extra = line._serial_diff()
            line.missing_serials = '\n'.join(lot.name for lot in missing) or False
            line.extra_serials = '\n'.join(lot.name if lot else token for token, lot in extra) or False

    @api.depends('counted_qty', 'computer_qty', 'missing_serials', 'extra_serials', 'is_serial')
    def _compute_difference(self):
        for line in self:
            line.difference = line.counted_qty - line.computer_qty

    @api.constrains('product_id', 'count_id')
    def _check_unique_product(self):
        for line in self:
            if len(line.count_id.line_ids.filtered(lambda l: l.product_id == line.product_id)) > 1:
                raise ValidationError(_('%s is on this record twice.', line.product_id.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._refresh_computer()
        return lines

    def write(self, vals):
        if any(line.count_id.state != 'draft' for line in self):
            raise UserError(_('A confirmed Stock Adjustment Record cannot be changed. Resolve its differences instead.'))
        res = super().write(vals)
        if 'product_id' in vals:
            self._refresh_computer()
        return res

    def unlink(self):
        if any(line.count_id.state != 'draft' for line in self):
            raise UserError(_('A confirmed Stock Adjustment Record cannot be changed.'))
        return super().unlink()

    @api.onchange('product_id')
    def _onchange_product_id(self):
        self._refresh_computer()

    # ------------------------------------------------------------------
    def _computer_by_lot(self):
        """{product_id: {lot or empty: qty}} at the count time, for these lines' godown."""
        result = {}
        for count in self.count_id:
            lines = self.filtered(lambda l: l.count_id == count and l.product_id)
            if not lines or not count.warehouse_id:
                continue
            data = balance_by_lot(self.env, count.company_id, count.warehouse_id, count.count_date,
                                  lines.product_id.ids)
            Lot = self.env['stock.lot']
            for (product_id, lot_id), qty in data.items():
                result.setdefault((count.id, product_id), {})[Lot.browse(lot_id) if lot_id else Lot] = qty
        return result

    def _refresh_computer(self):
        lines = self.filtered(lambda l: not l.count_id.confirmed)
        if not lines:
            return
        data = lines._computer_by_lot()
        for line in lines:
            by_lot = data.get((line.count_id.id, line.product_id.id), {})
            qty = sum(by_lot.values())
            serials = False
            if line.is_serial:
                lots = sorted((lot for lot, q in by_lot.items() if lot and q > 0), key=lambda l: l.name)
                serials = '\n'.join(lot.name for lot in lots) or False
            # write through super to skip the "confirmed" guard during confirmation
            super(StockCountLine, line).write({'computer_qty': qty, 'computer_serials': serials})

    def _scanned_tokens(self):
        self.ensure_one()
        seen, tokens = set(), []
        for raw in _SPLIT.split(self.scanned_serials or ''):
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

    def _find_lot(self, token):
        """The serial number a scanned token refers to: this item's first, then any item."""
        Lot = self.env['stock.lot']
        domain = ['|', ('name', '=', token), ('imei2', '=', token),
                  ('company_id', 'in', [self.company_id.id, False])]
        return (Lot.search([('product_id', '=', self.product_id.id)] + domain, limit=1)
                or Lot.search(domain, limit=1))

    def _computer_lots(self):
        self.ensure_one()
        names = [n for n in (self.computer_serials or '').split('\n') if n]
        return self.env['stock.lot'].search([('product_id', '=', self.product_id.id), ('name', 'in', names)])

    def _serial_diff(self):
        """(missing lots, [(token, lot or empty) extra]) for a serial-tracked line."""
        self.ensure_one()
        computer = self._computer_lots()
        found = self.env['stock.lot']
        extra = []
        for token in self._scanned_tokens():
            lot = self._find_lot(token)
            if lot and lot in computer:
                found |= lot
            else:
                extra.append((token, lot))
        return computer - found, extra

    def _pending_vals(self):
        self.ensure_one()
        count = self.count_id
        base = {'count_id': count.id, 'line_id': self.id, 'warehouse_id': count.warehouse_id.id,
                'company_id': count.company_id.id}
        open_moves = count.open_picking_ids.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        if not self.is_serial:
            if self.product_id.uom_id.is_zero(self.difference):
                return []
            return [dict(base, product_id=self.product_id.id, computer_qty=self.computer_qty,
                         counted_qty=self.counted_qty, difference=self.difference,
                         hint=self._open_picking_hint(open_moves, self.product_id))]
        vals = []
        missing, extra = self._serial_diff()
        for lot in missing:
            vals.append(dict(base, product_id=self.product_id.id, lot_id=lot.id, serial_name=lot.name,
                             computer_qty=1, counted_qty=0, difference=-1,
                             hint=self._open_picking_hint(open_moves, self.product_id, lot)))
        for token, lot in extra:
            product = lot.product_id if lot else self.product_id
            vals.append(dict(base, product_id=product.id, lot_id=lot.id, serial_name=lot.name if lot else token,
                             computer_qty=0, counted_qty=1, difference=1,
                             hint=self._extra_serial_hint(token, lot) or self._open_picking_hint(open_moves, product)))
        return vals

    def _open_picking_hint(self, open_moves, product, lot=None):
        moves = open_moves.filtered(lambda m: m.product_id == product)
        if not moves:
            return False
        return _('Not yet validated: %s', ', '.join(moves.picking_id.mapped('name')))

    def _extra_serial_hint(self, token, lot):
        if not lot:
            return _('This IMEI is not in the system')
        hints = []
        if lot.product_id != self.product_id:
            hints.append(_('the system has this IMEI as %s', lot.product_id.display_name))
        quants = self.env['stock.quant'].search([('lot_id', '=', lot.id), ('quantity', '>', 0)])
        internal = quants.filtered(lambda q: q.location_id.usage == 'internal')
        if internal:
            hints.append(_('the system has it in %s', ', '.join(internal.location_id.warehouse_id.mapped('name')
                                                                 or internal.location_id.mapped('display_name'))))
        elif quants.filtered(lambda q: q.location_id.usage == 'customer'):
            hints.append(_('the system shows it as sold'))
        elif quants.filtered(lambda q: q.location_id.usage == 'supplier'):
            hints.append(_('the system shows it as returned to the supplier'))
        if not hints:
            return False
        text = '; '.join(hints)
        return text[0].upper() + text[1:]

    def action_fill_computer(self):
        for line in self:
            if line.is_serial:
                line.scanned_serials = line.computer_serials
            else:
                line.counted_qty = line.computer_qty
