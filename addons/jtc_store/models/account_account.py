from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    jtc_is_group = fields.Boolean(
        string='Is a Group',
        help="Listed under Accounting > Group instead of Ledger. Set it as the Parent Account of its ledgers.")
