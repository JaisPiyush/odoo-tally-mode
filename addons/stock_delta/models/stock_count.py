from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .stock_delta_compute import balance_by_lot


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
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    computer_qty = fields.Float('Computer', digits='Product Unit', readonly=True,
                                help='Stock in the godown at the count time, from validated moves')
    counted_qty = fields.Float('Actual', digits='Product Unit', help='Pieces found on the shelf')
    difference = fields.Float('Difference', digits='Product Unit', compute='_compute_difference', store=True,
                              help='Actual - computer: negative is a shortage, positive an excess')

    @api.depends('counted_qty', 'computer_qty')
    def _compute_difference(self):
        for line in self:
            line.difference = line.counted_qty - line.computer_qty

    @api.constrains('product_id', 'count_id')
    def _check_unique_product(self):
        for line in self:
            if len(line.count_id.line_ids.filtered(lambda l: l.product_id == line.product_id)) > 1:
                raise ValidationError(_('%s is on this record twice.', line.product_id.display_name))

    @api.constrains('counted_qty')
    def _check_counted_qty(self):
        for line in self:
            if line.counted_qty < 0:
                raise ValidationError(_('The actual count of %s cannot be negative.', line.product_id.display_name))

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

    def _refresh_computer(self):
        lines = self.filtered(lambda l: l.product_id and l.count_id.warehouse_id and not l.count_id.confirmed)
        for count in lines.count_id:
            mine = lines.filtered(lambda l: l.count_id == count)
            data = balance_by_lot(self.env, count.company_id, count.warehouse_id, count.count_date,
                                  mine.product_id.ids)
            for line in mine:
                qty = sum(q for (product_id, _lot), q in data.items() if product_id == line.product_id.id)
                # through super: skips the "confirmed" guard while confirming
                super(StockCountLine, line).write({'computer_qty': qty})

    def _pending_vals(self):
        self.ensure_one()
        if self.product_id.uom_id.is_zero(self.difference):
            return []
        count = self.count_id
        open_moves = count.open_picking_ids.move_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.product_id == self.product_id)
        hint = _('Not yet validated: %s', ', '.join(open_moves.picking_id.mapped('name'))) if open_moves else False
        return [{
            'count_id': count.id, 'line_id': self.id, 'warehouse_id': count.warehouse_id.id,
            'company_id': count.company_id.id, 'product_id': self.product_id.id,
            'computer_qty': self.computer_qty, 'counted_qty': self.counted_qty,
            'difference': self.difference, 'hint': hint,
        }]

    def action_fill_computer(self):
        for line in self:
            line.counted_qty = line.computer_qty
