from datetime import timedelta

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import TallyCommon


@tagged('post_install', '-at_install')
class TestControls(TallyCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clerk = cls.env['res.users'].create({
            'name': 'Store Clerk', 'login': 'clerk',
            'company_id': cls.env.company.id, 'company_ids': [Command.set(cls.env.company.ids)],
            'group_ids': [Command.set([cls.env.ref('tally_mode.group_tally_user').id])],
        })

    def _entry(self, date):
        expense = self.company_data['default_account_expense']
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': date,
            'journal_id': self.env['account.journal']._tally_journal('journal').id,
            'line_ids': [Command.create({'account_id': expense.id, 'debit': 100}),
                         Command.create({'account_id': self.cash.id, 'credit': 100})],
        })
        move.action_post()
        return move

    def test_past_voucher_locked_for_clerk(self):
        old = self._entry(self.today - timedelta(days=1))  # admin may back-date
        as_clerk = old.with_user(self.clerk)
        with self.assertRaises(UserError):
            as_clerk.button_draft()
        with self.assertRaises(UserError):
            as_clerk.write({'ref': 'changed'})
        # today's voucher stays editable for the clerk
        new = self._entry(self.today)
        new.with_user(self.clerk).button_draft()
        self.assertEqual(new.state, 'draft')
        # admin can still alter the old one
        old.button_draft()
        self.assertEqual(old.state, 'draft')

    def test_clerk_cannot_back_date(self):
        expense = self.company_data['default_account_expense']
        with self.assertRaises(UserError):
            self.Voucher.with_user(self.clerk).post_voucher({
                'type': 'payment', 'account_id': self.cash.id,
                'date': str(self.today - timedelta(days=3)),
                'lines': [{'account_id': expense.id, 'amount': 10}]})

    def test_hidden_ledgers(self):
        secret = self.env['account.account'].create({
            'name': 'Partner Drawings (private)', 'code': '999001', 'account_type': 'equity'})
        party = self.env['res.partner'].create({'name': 'Private Lender', 'supplier_rank': 1})
        self.clerk.write({'tally_hidden_account_ids': [Command.set(secret.ids)],
                          'tally_hidden_partner_ids': [Command.set(party.ids)]})
        Account = self.env['account.account'].with_user(self.clerk)
        self.assertFalse(Account.search([('name', 'ilike', 'Drawings')]))
        self.assertFalse(self.env['res.partner'].with_user(self.clerk).search([('name', '=', 'Private Lender')]))
        names = [r['name'] for r in self.Voucher.with_user(self.clerk).search_ledgers('Private')]
        self.assertNotIn('Private Lender', names)
        names = [r['name'] for r in self.Voucher.with_user(self.clerk).search_ledgers('Drawings')]
        self.assertFalse(names)
        # still visible to the admin
        self.assertTrue(self.env['account.account'].search([('name', 'ilike', 'Drawings')]))
        # hidden from the clerk's Trial Balance even with a balance
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': self.today,
            'line_ids': [Command.create({'account_id': secret.id, 'debit': 50}),
                         Command.create({'account_id': self.cash.id, 'credit': 50})]})
        move.action_post()
        capital = self.Report.with_user(self.clerk).tree('grp:capital')
        self.assertNotIn(secret.name, [r['label'] for r in capital['rows']])
        with self.assertRaises((AccessError, UserError)):
            self.Report.with_user(self.clerk).ledger(secret.id)
