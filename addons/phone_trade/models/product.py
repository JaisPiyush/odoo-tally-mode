from odoo import api, fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    imei_tracking = fields.Boolean(
        string='Handsets (track by IMEI)',
        help='Products in this category are tracked by unique serial number, '
             'the serial number must be a valid IMEI, and each unit keeps its own cost.')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_handset = fields.Boolean(related='categ_id.imei_tracking', string='Handset')
    warranty_months = fields.Integer(
        string='Warranty (months)',
        help='Manufacturer warranty from the date the unit is sold. Used for the warranty end date on each IMEI.')

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        templates._apply_handset_defaults()
        return templates

    def write(self, vals):
        res = super().write(vals)
        if 'categ_id' in vals:
            self._apply_handset_defaults()
        return res

    def _apply_handset_defaults(self):
        handsets = self.filtered(lambda t: t.categ_id.imei_tracking and t.type == 'consu')
        to_fix = handsets.filtered(lambda t: not t.is_storable or t.tracking != 'serial' or not t.lot_valuated)
        if to_fix:
            super(ProductTemplate, to_fix).write({'is_storable': True, 'tracking': 'serial'})
            super(ProductTemplate, to_fix).write({'lot_valuated': True})
