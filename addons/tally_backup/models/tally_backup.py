import datetime
import logging
import os
import re
import tempfile

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .r2_client import COPY_LIMIT, R2Client

_logger = logging.getLogger(__name__)

PARAM = 'tally_backup.'
NAME_RE = re.compile(r'^(\d{8})\.zip$')
UNIT_DELTA = {
    'days': lambda n: relativedelta(days=n),
    'weeks': lambda n: relativedelta(weeks=n),
    'months': lambda n: relativedelta(months=n),
    'years': lambda n: relativedelta(years=n),
}
LOCK_KEY = 7302461001  # pg advisory lock: one backup at a time


def _folder(value):
    return (value or '').strip().strip('/')


def _key(folder, name):
    return '%s/%s' % (folder, name) if folder else name


class TallyBackup(models.AbstractModel):
    _name = 'tally.backup'
    _description = 'Backups to Cloudflare R2'

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    @api.model
    def _config(self):
        p = self.env['ir.config_parameter'].sudo()
        return {
            'account_id': p.get_str(PARAM + 'account_id', '').strip(),
            'endpoint': p.get_str(PARAM + 'endpoint', '').strip(),
            'bucket': p.get_str(PARAM + 'bucket', '').strip(),
            'access_key': p.get_str(PARAM + 'access_key', '').strip(),
            'secret_key': p.get_str(PARAM + 'secret_key', '').strip(),
            'daily_folder': _folder(p.get_str(PARAM + 'daily_folder', 'daily')),
            'checkpoint_folder': _folder(p.get_str(PARAM + 'checkpoint_folder', 'checkpoints')),
            'keep_days': max(1, p.get_int(PARAM + 'keep_days', 7)),
            'checkpoint_every': max(1, p.get_int(PARAM + 'checkpoint_every', 1)),
            'checkpoint_unit': p.get_str(PARAM + 'checkpoint_unit', 'months') or 'months',
            'timezone': p.get_str(PARAM + 'timezone', '') or 'Asia/Kolkata',
        }

    @api.model
    def _client(self, cfg=None):
        cfg = cfg or self._config()
        missing = [label for key, label in (('bucket', _('bucket')), ('access_key', _('access key ID')),
                                            ('secret_key', _('secret access key')))
                   if not cfg[key]]
        if not cfg['account_id'] and not cfg['endpoint']:
            missing.insert(0, _('account ID or endpoint'))
        if missing:
            raise UserError(_('Backups are not set up yet: add the R2 %s in Settings.', ', '.join(missing)))
        endpoint = cfg['endpoint'] or 'https://%s.r2.cloudflarestorage.com' % cfg['account_id']
        return R2Client(endpoint, cfg['bucket'], cfg['access_key'], cfg['secret_key'])

    @api.model
    def _today(self, cfg):
        try:
            tz = pytz.timezone(cfg['timezone'])
        except pytz.UnknownTimeZoneError:
            tz = pytz.timezone('Asia/Kolkata')
        return datetime.datetime.now(tz).date()

    @api.model
    def _set_status(self, message, ok):
        p = self.env['ir.config_parameter'].sudo()
        p.set_str(PARAM + 'last_run', fields.Datetime.to_string(fields.Datetime.now()))
        p.set_str(PARAM + 'last_result', ('OK: ' if ok else 'FAILED: ') + message)

    # ------------------------------------------------------------------
    # Planning (pure: easy to test)
    # ------------------------------------------------------------------
    @staticmethod
    def _dated(keys, folder):
        """{date: key} for keys named YYYYMMDD.zip directly inside folder; others are ignored."""
        result = {}
        prefix = folder + '/' if folder else ''
        for key, _size in keys:
            if not key.startswith(prefix):
                continue
            match = NAME_RE.match(key[len(prefix):])
            if not match:
                continue
            try:
                result[datetime.datetime.strptime(match.group(1), '%Y%m%d').date()] = key
            except ValueError:
                continue
        return result

    @staticmethod
    def _checkpoint_due(today, checkpoint_dates, every, unit):
        if not checkpoint_dates:
            return True
        latest = max(checkpoint_dates)
        return today >= latest + UNIT_DELTA.get(unit, UNIT_DELTA['months'])(every)

    @staticmethod
    def _daily_to_delete(today, daily_dates, keep_days):
        """Daily backups dated before the last `keep_days` days (today included). The newest always stays."""
        cutoff = today - datetime.timedelta(days=keep_days - 1)
        newest = max(daily_dates) if daily_dates else None
        return sorted(d for d in daily_dates if d < cutoff and d != newest)

    # ------------------------------------------------------------------
    # Running
    # ------------------------------------------------------------------
    @api.model
    def _cron_run(self):
        try:
            self.run_backup()
        except Exception as e:  # noqa: BLE001 - report and let the next day try again
            _logger.exception('Backup to R2 failed')
            self._set_status(str(e), ok=False)

    @api.model
    def run_backup(self):
        if not self.env.su and not self.env.user.has_group('base.group_system'):
            raise UserError(_('Only administrators can run backups.'))
        cfg = self._config()
        client = self._client(cfg)
        cr = self.env.cr
        cr.execute('SELECT pg_try_advisory_lock(%s)', [LOCK_KEY])
        if not cr.fetchone()[0]:
            raise UserError(_('A backup is already running.'))
        try:
            return self._run_locked(cfg, client)
        finally:
            cr.execute('SELECT pg_advisory_unlock(%s)', [LOCK_KEY])

    def _run_locked(self, cfg, client):
        from odoo.modules import db as db_module
        today = self._today(cfg)
        name = today.strftime('%Y%m%d') + '.zip'
        daily_key = _key(cfg['daily_folder'], name)
        dbname = self.env.cr.dbname
        notes = []
        fd, path = tempfile.mkstemp(prefix='odoo-backup-', suffix='.zip')
        os.close(fd)
        try:
            with open(path, 'wb') as f:
                db_module.dump(dbname, f, backup_format='zip', with_filestore=True)
            size = client.upload_file(path, daily_key)
            notes.append(_('uploaded %(key)s (%(mb).1f MB)', key=daily_key, mb=size / 1024 / 1024))

            checkpoint_keys = client.list_keys(_key(cfg['checkpoint_folder'], '') if cfg['checkpoint_folder'] else '')
            checkpoints = self._dated(checkpoint_keys, cfg['checkpoint_folder'])
            if cfg['checkpoint_folder'] != cfg['daily_folder'] and self._checkpoint_due(
                    today, list(checkpoints), cfg['checkpoint_every'], cfg['checkpoint_unit']):
                checkpoint_key = _key(cfg['checkpoint_folder'], name)
                if size < COPY_LIMIT:
                    client.copy(daily_key, checkpoint_key)
                else:
                    client.upload_file(path, checkpoint_key)
                notes.append(_('checkpoint %s', checkpoint_key))
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

        # Only now that today's backup is safely in R2: remove old daily backups.
        daily_keys = client.list_keys(_key(cfg['daily_folder'], '') if cfg['daily_folder'] else '')
        daily = self._dated(daily_keys, cfg['daily_folder'])
        deleted = []
        for day in self._daily_to_delete(today, list(daily), cfg['keep_days']):
            client.delete(daily[day])
            deleted.append(daily[day])
        if deleted:
            notes.append(_('deleted %s old daily backup(s)', len(deleted)))
        message = '; '.join(notes)
        self._set_status(message, ok=True)
        _logger.info('Backup to R2: %s', message)
        return {'key': daily_key, 'deleted': deleted, 'message': message}

    @api.model
    def check_connection(self):
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_('Only administrators can change backups.'))
        self._client().check_bucket()
        return True
