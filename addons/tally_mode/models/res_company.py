from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    tally_lock_past_vouchers = fields.Boolean(
        string='Lock vouchers older than today',
        default=True,
        help='Users who are not Tally Mode administrators cannot alter, cancel, delete or '
             'reset to draft any voucher dated before today.')
    tally_block_backdated_entry = fields.Boolean(
        string='Block back-dated new vouchers',
        default=True,
        help='Users who are not Tally Mode administrators cannot post a new voucher dated before today.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tally_lock_past_vouchers = fields.Boolean(related='company_id.tally_lock_past_vouchers', readonly=False)
    tally_block_backdated_entry = fields.Boolean(related='company_id.tally_block_backdated_entry', readonly=False)
