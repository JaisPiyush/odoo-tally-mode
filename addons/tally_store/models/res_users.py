from odoo import api, models
from odoo.exceptions import UserError


class ResUsers(models.Model):
    """The store has no outgoing mail server, so users are never invited by email.

    An administrator creates the user and types the first password on the user form
    ("Set Password"); the user can change it later from their own preferences.
    Set the system parameter ``tally_store.send_invite_emails`` to ``True`` to go back
    to Odoo's invitation emails once a mail server is set up.
    """
    _inherit = 'res.users'

    @api.model
    def _tally_invites_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_bool('tally_store.send_invite_emails', False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # "Set Password" typed on a new user's form: Odoo only applies it on later saves.
            if vals.get('new_password') and not vals.get('password'):
                vals['password'] = vals.pop('new_password')
        if not self._tally_invites_enabled():
            self = self.with_context(no_reset_password=True)
        return super().create(vals_list)

    def write(self, vals):
        # "Set Password" typed by an admin on another user's form.
        if vals.get('new_password') and not vals.get('password'):
            vals = dict(vals)
            new_password = vals.pop('new_password')
            if self.env.user in self and not self.env.su:
                raise UserError(self.env._(
                    'Please use the change password wizard (in User Preferences or User menu) '
                    'to change your own password.'))
            vals['password'] = new_password
        elif 'new_password' in vals and not vals['new_password']:
            vals = dict(vals)
            vals.pop('new_password')
        return super().write(vals)
