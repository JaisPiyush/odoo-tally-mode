{
    'name': 'Tally Store Backups (Cloudflare R2)',
    'version': '20.0.1.0.0',
    'category': 'Administration',
    'summary': 'Daily full backups (database + filestore) to Cloudflare R2, with 7-day retention and periodic checkpoints',
    'description': """
One scheduled action, once a day:

1. Makes a full Odoo backup: the PostgreSQL dump plus the filestore, in Odoo's own .zip
   format, so it can be restored from the database manager or with ``odoo db load``.
2. Uploads it to the daily folder of an R2 bucket as ``YYYYMMDD.zip``.
3. If the checkpoint interval has passed since the newest checkpoint, copies it to the
   checkpoint folder as ``YYYYMMDD.zip``. Checkpoints are never deleted.
4. Only after the upload succeeded, deletes daily backups older than the retention period
   (7 days by default).

Settings → General Settings → Backups holds the R2 account, bucket, keys, folders,
retention and checkpoint interval, with buttons to test the connection and back up now.
""",
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': ['base_setup'],
    'data': [
        'data/ir_cron.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
}
