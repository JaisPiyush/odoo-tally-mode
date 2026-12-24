from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    tally_hidden_account_ids = fields.Many2many(
        'account.account', 'tally_user_hidden_account_rel', 'user_id', 'account_id',
        string='Hidden Ledgers (accounts)',
        help='These accounts do not appear for this user in any list, search or report.')
    tally_hidden_partner_ids = fields.Many2many(
        'res.partner', 'tally_user_hidden_partner_rel', 'user_id', 'partner_id',
        string='Hidden Ledgers (parties)',
        help='These parties do not appear for this user in any list, search or report.')

    @api.model
    @api.ormcache('uid')
    def _tally_hidden_ids_for(self, uid):
        """Hidden (account ids, partner ids) for a user, read straight from the relation tables
        so that evaluating the access domain never re-enters the access check."""
        cr = self.env.cr
        cr.execute("SELECT account_id FROM tally_user_hidden_account_rel WHERE user_id = %s", [uid])
        accounts = tuple(sorted(r[0] for r in cr.fetchall()))
        cr.execute("SELECT partner_id FROM tally_user_hidden_partner_rel WHERE user_id = %s", [uid])
        partners = tuple(sorted(r[0] for r in cr.fetchall()))
        return accounts, partners

    def _tally_hidden_ids(self):
        return self._tally_hidden_ids_for(self.env.uid)

    def write(self, vals):
        res = super().write(vals)
        if {'tally_hidden_account_ids', 'tally_hidden_partner_ids'} & set(vals):
            self.env.transaction.invalidate_ormcache('default')
        return res


class IrAccess(models.Model):
    _inherit = 'ir.access'

    def _eval_context(self):
        ctx = super()._eval_context()
        accounts, partners = self.env['res.users']._tally_hidden_ids_for(self.env.uid)
        ctx['tally_hidden_account_ids'] = list(accounts)
        ctx['tally_hidden_partner_ids'] = list(partners)
        return ctx
