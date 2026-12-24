from . import models


def post_init_hook(env):
    """Set up the Tally voucher journals on companies that already have a chart of accounts.

    Create the database with ``scripts/new-db.sh`` (country India) so Odoo loads the
    Indian chart of accounts and GST taxes; Tally mode adds its journals when the chart loads.
    """
    for company in env['res.company'].search([('chart_template', '!=', False)]):
        env['account.journal']._tally_setup_journals(company)
