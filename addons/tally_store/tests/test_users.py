from unittest.mock import patch

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestUserCreation(TransactionCase):

    def test_admin_creates_user_with_password_and_no_invite(self):
        ResUsers = type(self.env['res.users'])
        with patch.object(ResUsers, '_action_reset_password') as invite:
            user = self.env['res.users'].create({
                'name': 'Counter Staff', 'login': 'counter1', 'email': 'counter1@example.com',
                'new_password': 'Counter#2027',
                'group_ids': [Command.set([self.env.ref('tally_mode.group_tally_user').id])],
            })
            invite.assert_not_called()
        # the password the admin typed works
        user.with_user(user)._check_credentials(
            {'type': 'password', 'login': 'counter1', 'password': 'Counter#2027'}, {'interactive': False})
        # and the admin can reset it from the form later
        user.write({'new_password': 'Counter#2028'})
        self.env.flush_all()
        self.env.invalidate_all()
        user.with_user(user)._check_credentials(
            {'type': 'password', 'login': 'counter1', 'password': 'Counter#2028'}, {'interactive': False})

    def test_invites_can_be_switched_back_on(self):
        self.env['ir.config_parameter'].sudo().set_bool('tally_store.send_invite_emails', True)
        ResUsers = type(self.env['res.users'])
        with patch.object(ResUsers, '_action_reset_password') as invite:
            self.env['res.users'].create({'name': 'Mailer', 'login': 'mailer', 'email': 'mailer@example.com'})
            invite.assert_called_once()
