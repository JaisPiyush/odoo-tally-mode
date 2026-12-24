import datetime
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..models import tally_backup as tb

D = datetime.date


class FakeR2:
    """In-memory stand-in for the R2 bucket."""

    def __init__(self, keys=()):
        self.objects = {k: 10 for k in keys}
        self.log = []

    def upload_file(self, path, key, content_type='application/zip'):
        self.objects[key] = 1234
        self.log.append(('put', key))
        return 1234

    def copy(self, src, dst):
        assert src in self.objects
        self.objects[dst] = self.objects[src]
        self.log.append(('copy', dst))

    def list_keys(self, prefix):
        return [(k, v) for k, v in sorted(self.objects.items()) if k.startswith(prefix)]

    def delete(self, key):
        del self.objects[key]
        self.log.append(('delete', key))

    def check_bucket(self):
        return True


@tagged('post_install', '-at_install')
class TestBackupPlanning(TransactionCase):

    def test_names_and_retention(self):
        keys = [('daily/20261218.zip', 1), ('daily/20261224.zip', 1), ('daily/notes.txt', 1),
                ('daily/sub/20261201.zip', 1), ('other/20261201.zip', 1)]
        dated = tb.TallyBackup._dated(keys, 'daily')
        self.assertEqual(sorted(dated), [D(2026, 12, 18), D(2026, 12, 24)])
        # 7 days kept: Dec 18..24 stay when today is Dec 24, Dec 17 goes
        days = [D(2026, 12, d) for d in range(10, 25)]
        gone = tb.TallyBackup._daily_to_delete(D(2026, 12, 24), days, 7)
        self.assertEqual(gone, [D(2026, 12, d) for d in range(10, 18)])
        # the newest backup is never deleted, even if the cron stopped for weeks
        self.assertEqual(tb.TallyBackup._daily_to_delete(D(2027, 2, 1), [D(2026, 12, 1)], 7), [])

    def test_checkpoint_interval(self):
        due = tb.TallyBackup._checkpoint_due
        self.assertTrue(due(D(2026, 12, 24), [], 1, 'months'))
        self.assertFalse(due(D(2026, 12, 24), [D(2026, 12, 1)], 1, 'months'))
        self.assertTrue(due(D(2027, 1, 1), [D(2026, 12, 1)], 1, 'months'))
        self.assertFalse(due(D(2026, 12, 24), [D(2026, 12, 15)], 10, 'days'))
        self.assertTrue(due(D(2026, 12, 25), [D(2026, 12, 15)], 10, 'days'))
        self.assertTrue(due(D(2027, 3, 1), [D(2026, 12, 1)], 3, 'months'))

    def test_run_uploads_checkpoints_and_prunes(self):
        p = self.env['ir.config_parameter'].sudo()
        for key, value in [('account_id', 'acc'), ('bucket', 'store'), ('access_key', 'k'), ('secret_key', 's'),
                           ('daily_folder', 'backups/daily/'), ('checkpoint_folder', '/backups/checkpoints'),
                           ('checkpoint_every', '15'), ('checkpoint_unit', 'days')]:
            p.set_str('tally_backup.' + key, value)
        existing = ['backups/daily/202612%02d.zip' % d for d in range(10, 24)] + ['backups/checkpoints/20261201.zip']
        fake = FakeR2(existing)
        Backup = self.env['tally.backup']
        with patch.object(type(Backup), '_client', lambda self, cfg=None: fake), \
                patch.object(type(Backup), '_today', lambda self, cfg: D(2026, 12, 24)), \
                patch('odoo.modules.db.dump', lambda db, f, **kw: f.write(b'PK fake')):
            result = Backup.run_backup()
        self.assertEqual(result['key'], 'backups/daily/20261224.zip')
        self.assertIn('backups/checkpoints/20261224.zip', fake.objects)  # Dec 1 + 15 days has passed
        daily = sorted(k for k in fake.objects if k.startswith('backups/daily/'))
        self.assertEqual(daily, ['backups/daily/202612%02d.zip' % d for d in range(18, 25)])
        # uploaded before anything was deleted
        first_delete = next(i for i, (op, _k) in enumerate(fake.log) if op == 'delete')
        self.assertLess(fake.log.index(('put', 'backups/daily/20261224.zip')), first_delete)
        self.assertTrue(p.get_str('tally_backup.last_result').startswith('OK'))

        # next day: no new checkpoint, one more daily pruned
        with patch.object(type(Backup), '_client', lambda self, cfg=None: fake), \
                patch.object(type(Backup), '_today', lambda self, cfg: D(2026, 12, 25)), \
                patch('odoo.modules.db.dump', lambda db, f, **kw: f.write(b'PK fake')):
            Backup.run_backup()
        self.assertNotIn('backups/checkpoints/20261225.zip', fake.objects)
        self.assertNotIn('backups/daily/20261218.zip', fake.objects)

    def test_failed_upload_deletes_nothing(self):
        p = self.env['ir.config_parameter'].sudo()
        for key, value in [('account_id', 'acc'), ('bucket', 'store'), ('access_key', 'k'), ('secret_key', 's')]:
            p.set_str('tally_backup.' + key, value)
        fake = FakeR2(['daily/202612%02d.zip' % d for d in range(1, 24)])

        def boom(*a, **kw):
            raise RuntimeError('network down')
        fake.upload_file = boom
        Backup = self.env['tally.backup']
        with patch.object(type(Backup), '_client', lambda self, cfg=None: fake), \
                patch('odoo.modules.db.dump', lambda db, f, **kw: f.write(b'PK fake')):
            Backup._cron_run()
        self.assertEqual(len(fake.objects), 23)
        self.assertTrue(p.get_str('tally_backup.last_result').startswith('FAILED'))
