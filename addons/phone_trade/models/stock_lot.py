from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .imei import imei_problem, normalize_imei


class StockLot(models.Model):
    _inherit = 'stock.lot'
    _rec_names_search = ['name', 'ref', 'imei2']

    imei2 = fields.Char(string='IMEI 2', index='btree_not_null', copy=False,
                        help='Second IMEI of a dual-SIM handset. IMEI 1 is the serial number.')
    is_handset = fields.Boolean(related='product_id.categ_id.imei_tracking', string='Handset')
    sale_date = fields.Date(compute='_compute_sale_info', string='Sold On')
    sale_partner_id = fields.Many2one('res.partner', compute='_compute_sale_info', string='Sold To')
    warranty_end = fields.Date(compute='_compute_sale_info', string='Warranty Ends')
    in_warranty = fields.Boolean(compute='_compute_sale_info', string='In Warranty')

    _imei2_unique = models.Constraint(
        'unique(imei2)',
        'This IMEI 2 is already on another handset.',
    )

    # ------------------------------------------------------------------
    # Normalise scanner input before it hits the database
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._normalize_vals(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._normalize_vals(vals)
        return super().write(vals)

    @api.model
    def _normalize_vals(self, vals):
        for key in ('imei2',):
            if vals.get(key):
                vals[key] = normalize_imei(vals[key])
        # IMEI 1 is the lot name: only strip separators when the whole value is digits + separators
        name = vals.get('name')
        if name and normalize_imei(name) and len(normalize_imei(name)) == 15 and not any(c.isalpha() for c in name):
            vals['name'] = normalize_imei(name)

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------
    @api.constrains('name', 'imei2', 'product_id')
    def _check_imei(self):
        for lot in self.filtered('is_handset'):
            problem = imei_problem(lot.name)
            if problem:
                raise ValidationError(_('IMEI 1 %(imei)s of %(product)s %(problem)s.',
                                        imei=lot.name, product=lot.product_id.display_name, problem=problem))
            if lot.imei2:
                problem = imei_problem(lot.imei2)
                if problem:
                    raise ValidationError(_('IMEI 2 %(imei)s of %(product)s %(problem)s.',
                                            imei=lot.imei2, product=lot.product_id.display_name, problem=problem))
                if lot.imei2 == lot.name:
                    raise ValidationError(_('IMEI 1 and IMEI 2 of %s are the same.', lot.name))
        # A handset's IMEI may appear only once in the whole database, whichever slot it is in.
        for lot in self:
            numbers = [n for n in (lot.name if lot.is_handset else None, lot.imei2) if n]
            if not numbers:
                continue
            clash = self.sudo().search([
                ('id', '!=', lot.id),
                '|', ('imei2', 'in', numbers),
                '&', ('product_id.categ_id.imei_tracking', '=', True), ('name', 'in', numbers),
            ], limit=1)
            if clash:
                raise ValidationError(_('IMEI %(imei)s is already on %(product)s (serial %(serial)s).',
                                        imei=', '.join(numbers), product=clash.product_id.display_name,
                                        serial=clash.name))

    # ------------------------------------------------------------------
    # Sale and warranty info, read from the stock moves Odoo already keeps
    # ------------------------------------------------------------------
    def _compute_sale_info(self):
        today = fields.Date.context_today(self)
        MoveLine = self.env['stock.move.line'].sudo()
        for lot in self:
            last_out = MoveLine.search([
                ('lot_id', '=', lot.id), ('state', '=', 'done'),
                ('location_dest_id.usage', '=', 'customer'),
            ], order='date desc, id desc', limit=1)
            came_back = last_out and MoveLine.search_count([
                ('lot_id', '=', lot.id), ('state', '=', 'done'),
                ('location_id.usage', '=', 'customer'), ('date', '>', last_out.date),
            ])
            if last_out and not came_back:
                lot.sale_date = fields.Date.to_date(last_out.date)
                lot.sale_partner_id = last_out.picking_partner_id or last_out.move_id.partner_id
                months = lot.product_id.warranty_months
                lot.warranty_end = lot.sale_date + relativedelta(months=months) if months else False
                lot.in_warranty = bool(lot.warranty_end and lot.warranty_end >= today)
            else:
                lot.sale_date = False
                lot.sale_partner_id = False
                lot.warranty_end = False
                lot.in_warranty = False

    @api.model
    def find_by_imei(self, imei, product_id=None):
        """Find a lot by IMEI 1 or IMEI 2 (normalised)."""
        digits = normalize_imei(imei or '')
        if not digits:
            return self.browse()
        domain = ['|', ('name', '=', digits), ('imei2', '=', digits)]
        if product_id:
            domain = [('product_id', '=', product_id)] + domain
        return self.search(domain, limit=1)
