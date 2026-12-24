import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Put a fresh database on the Indian chart of accounts and set up Tally journals.

    Only touches a company that has no accounting entries yet, so it is safe on a live database.
    """
    india = env.ref('base.in')
    inr = env.ref('base.INR')
    for company in env['res.company'].search([]):
        if company.chart_template != 'in' and not company.root_id._existing_accounting():
            if not company.country_id:
                company.country_id = india
            if company.country_id == india:
                inr.active = True
                company.currency_id = inr
                _logger.info('Loading the Indian chart of accounts on %s', company.name)
                env['account.chart.template'].try_loading('in', company, install_demo=False)
        env['account.journal']._tally_setup_journals(company)
