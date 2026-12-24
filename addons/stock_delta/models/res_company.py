from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    stock_delta_age_days = fields.Integer(
        string='Flag pending adjustments after (days)', default=7,
        help='Open pending adjustment items older than this many days are flagged as overdue.')
    stock_delta_loss_account_id = fields.Many2one(
        'account.account', string='Stock loss account', check_company=True,
        help='Written-off shortages are scrapped to the "Stock Count Write-off" location; '
             'with real-time valuation their value goes to this account.')
    stock_delta_writeoff_location_id = fields.Many2one(
        'stock.location', string='Write-off location', readonly=True, copy=False)

    def write(self, vals):
        res = super().write(vals)
        if 'stock_delta_loss_account_id' in vals:
            for company in self.filtered('stock_delta_writeoff_location_id'):
                company.stock_delta_writeoff_location_id.sudo().valuation_account_id = company.stock_delta_loss_account_id
        return res

    def _stock_delta_writeoff_location(self):
        """The company's write-off location, created on first use."""
        self.ensure_one()
        location = self.stock_delta_writeoff_location_id
        if not location:
            location = self.env['stock.location'].sudo().create({
                'name': self.env._('Stock Count Write-off'),
                'usage': 'inventory',
                'company_id': self.id,
                'valuation_account_id': self.stock_delta_loss_account_id.id,
            })
            self.sudo().stock_delta_writeoff_location_id = location
        return location


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    stock_delta_age_days = fields.Integer(related='company_id.stock_delta_age_days', readonly=False)
    stock_delta_loss_account_id = fields.Many2one(related='company_id.stock_delta_loss_account_id', readonly=False)
