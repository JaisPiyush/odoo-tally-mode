def post_init_hook(env):
    """Create the Tally voucher journals for every company that already has a chart of accounts."""
    for company in env['res.company'].search([]):
        if company.chart_template:
            env['account.journal']._tally_setup_journals(company)
