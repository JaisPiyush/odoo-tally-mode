from odoo import _, fields, models
from odoo.addons.base.models.res_partner import _tz_get

PARAM = 'tally_backup.'


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tally_backup_account_id = fields.Char('R2 Account ID', config_parameter=PARAM + 'account_id')
    tally_backup_endpoint = fields.Char(
        'S3 Endpoint (optional)', config_parameter=PARAM + 'endpoint',
        help='Leave empty for Cloudflare R2: https://<account id>.r2.cloudflarestorage.com is used.')
    tally_backup_bucket = fields.Char('Bucket', config_parameter=PARAM + 'bucket')
    tally_backup_access_key = fields.Char('Access Key ID', config_parameter=PARAM + 'access_key')
    tally_backup_secret_key = fields.Char('Secret Access Key', config_parameter=PARAM + 'secret_key')
    tally_backup_daily_folder = fields.Char('Daily folder', config_parameter=PARAM + 'daily_folder', default='daily')
    tally_backup_checkpoint_folder = fields.Char(
        'Checkpoint folder', config_parameter=PARAM + 'checkpoint_folder', default='checkpoints')
    tally_backup_keep_days = fields.Integer('Keep daily backups for (days)', config_parameter=PARAM + 'keep_days',
                                            default=7)
    tally_backup_checkpoint_every = fields.Integer('Checkpoint every', config_parameter=PARAM + 'checkpoint_every',
                                                   default=1)
    tally_backup_checkpoint_unit = fields.Selection(
        [('days', 'Days'), ('weeks', 'Weeks'), ('months', 'Months'), ('years', 'Years')],
        string='Checkpoint unit', config_parameter=PARAM + 'checkpoint_unit', default='months')
    tally_backup_timezone = fields.Selection(
        _tz_get, string='Date backups by', config_parameter=PARAM + 'timezone', default='Asia/Kolkata',
        help='The date in this time zone names each file (YYYYMMDD).')
    tally_backup_last_run = fields.Char('Last backup', compute='_compute_tally_backup_status')
    tally_backup_last_result = fields.Char('Result', compute='_compute_tally_backup_status')
    tally_backup_cron_nextcall = fields.Datetime('Next backup', compute='_compute_tally_backup_status')

    def _compute_tally_backup_status(self):
        p = self.env['ir.config_parameter'].sudo()
        cron = self.env.ref('tally_backup.ir_cron_tally_backup', raise_if_not_found=False)
        for rec in self:
            rec.tally_backup_last_run = p.get_str(PARAM + 'last_run', '') or _('Never')
            rec.tally_backup_last_result = p.get_str(PARAM + 'last_result', '')
            rec.tally_backup_cron_nextcall = cron.sudo().nextcall if cron else False

    def action_tally_backup_test(self):
        self.execute()
        self.env['tally.backup'].check_connection()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success', 'message': _('Connected to the R2 bucket.')}}

    def action_tally_backup_now(self):
        self.execute()
        result = self.env['tally.backup'].run_backup()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success', 'sticky': True, 'message': _('Backup done: %s', result['message'])}}

    def action_tally_backup_schedule(self):
        cron = self.env.ref('tally_backup.ir_cron_tally_backup')
        return {'type': 'ir.actions.act_window', 'res_model': 'ir.cron', 'res_id': cron.id,
                'views': [[False, 'form']], 'target': 'current'}
