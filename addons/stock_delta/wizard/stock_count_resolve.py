from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.stock_count_pending import ADMIN_KINDS

WIZARD_KINDS = [
    ('found', 'Found (it was there, no stock change)'),
    ('explained', 'Explained by a late or corrected entry (no stock change)'),
    ('write_off', 'Write off as lost (scrap, admin only)'),
    ('accept', 'Accept the excess into stock (admin only)'),
    ('transfer', 'Wrong godown: transfer between the two godowns'),
    ('swap', 'Item swap: a shortage and an excess of different items or IMEIs'),
]


class StockCountResolve(models.TransientModel):
    _name = 'stock.count.resolve'
    _description = 'Resolve Pending Stock Adjustments'

    pending_ids = fields.Many2many('stock.count.pending', string='Pending Items', required=True)
    pending_count = fields.Integer(compute='_compute_info')
    kind = fields.Selection(WIZARD_KINDS, string='Resolution', required=True,
                            compute='_compute_kind', store=True, readonly=False, precompute=True)
    qty = fields.Float('Quantity', digits='Product Unit', default=lambda self: self._default_qty(),
                       help='How much of the difference this resolves (one item only); the rest stays pending.')
    max_qty = fields.Float(compute='_compute_info', digits='Product Unit')
    picking_id = fields.Many2one('stock.picking', 'Explained by / corrected in',
                                 help='The receipt, delivery or return entered late or corrected')
    note = fields.Text('Note')
    lot_ids = fields.Many2many(
        'stock.lot', string='IMEIs going out',
        domain="[('id', 'in', available_lot_ids)]",
        help='Which handsets in the computer stock are written off, moved or swapped out. '
             'Leave empty to take the ones received longest ago in that godown.')
    available_lot_ids = fields.Many2many('stock.lot', compute='_compute_lots')
    show_lots = fields.Boolean(compute='_compute_lots')
    serials = fields.Text(
        'IMEIs coming in',
        help='Scan or type the IMEI of each extra handset, one per line (IMEI 1 or IMEI 2).')
    show_serials = fields.Boolean(compute='_compute_lots')
    is_admin = fields.Boolean(compute='_compute_info')
    warning = fields.Char(compute='_compute_info')

    @api.depends('pending_ids')
    def _compute_kind(self):
        for wiz in self:
            items = wiz.pending_ids
            kinds = set(items.mapped('kind'))
            if len(items) == 2 and kinds == {'shortage', 'excess'}:
                wiz.kind = 'transfer' if len(items.warehouse_id) == 2 else 'swap'
            elif kinds == {'shortage'}:
                wiz.kind = 'found'
            else:
                wiz.kind = 'explained'

    @api.depends('pending_ids', 'kind', 'picking_id')
    def _compute_lots(self):
        for wiz in self:
            shortage = wiz.pending_ids.filtered(lambda p: p.kind == 'shortage')[:1]
            excess = wiz.pending_ids.filtered(lambda p: p.kind == 'excess')[:1]
            out_kinds = ('write_off', 'transfer') + (('swap',) if not wiz.picking_id else ())
            in_kinds = ('accept',) + (('swap',) if not wiz.picking_id else ())
            wiz.show_lots = bool(wiz.kind in out_kinds and shortage.is_serial and len(wiz.pending_ids) <= 2)
            wiz.show_serials = bool(wiz.kind in in_kinds and excess.is_serial and len(wiz.pending_ids) <= 2)
            lots = self.env['stock.lot']
            if wiz.show_lots:
                quants = self.env['stock.quant'].search([
                    ('product_id', '=', shortage.product_id.id), ('quantity', '>', 0), ('lot_id', '!=', False),
                    ('location_id', 'child_of', shortage.warehouse_id.view_location_id.id),
                    ('location_id.usage', '=', 'internal')])
                lots = quants.lot_id
            wiz.available_lot_ids = lots

    def _default_qty(self):
        ids = self.env.context.get('default_pending_ids') or []
        items = self.env['stock.count.pending'].browse(ids)
        return abs(items.open_qty) if len(items) == 1 else 0.0

    @api.depends('pending_ids', 'kind', 'picking_id')
    def _compute_info(self):
        for wiz in self:
            items = wiz.pending_ids
            wiz.pending_count = len(items)
            wiz.is_admin = self.env.user.has_group('stock.group_stock_manager')
            wiz.max_qty = abs(items.open_qty) if len(items) == 1 else 0.0
            warning = False
            if wiz.kind in ADMIN_KINDS and not wiz.is_admin and not (wiz.kind == 'swap' and wiz.picking_id):
                warning = _('Only Inventory administrators can do this, because it changes the stock value.')
            elif wiz.kind in ('transfer', 'swap') and len(items) != 2:
                warning = _('Select exactly two items: one shortage and one excess.')
            wiz.warning = warning

    def action_apply(self):
        self.ensure_one()
        items = self.pending_ids
        if not items:
            raise UserError(_('Nothing to resolve.'))
        qty = self.qty if len(items) == 1 and self.qty else None
        if self.kind in ('transfer', 'swap'):
            if len(items) != 2:
                raise UserError(_('Select exactly two items: one shortage and one excess.'))
            first, second = items[0], items[1]
            if self.kind == 'transfer':
                first.resolve_transfer(second, note=self.note, lots=self.lot_ids or None)
            else:
                first.resolve_swap(second, note=self.note, picking=self.picking_id or None,
                                   lots=self.lot_ids or None, serials=self.serials)
        else:
            for item in items:
                if self.kind == 'found':
                    item.resolve_found(qty, note=self.note)
                elif self.kind == 'explained':
                    item.resolve_explained(qty, note=self.note, picking=self.picking_id or None)
                elif self.kind == 'write_off':
                    item.resolve_write_off(qty, note=self.note, lots=self.lot_ids if len(items) == 1 else None)
                elif self.kind == 'accept':
                    item.resolve_accept(qty, note=self.note, serials=self.serials if len(items) == 1 else None)
        return {'type': 'ir.actions.act_window_close'}
