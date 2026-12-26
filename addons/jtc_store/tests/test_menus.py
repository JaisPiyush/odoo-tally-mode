from ast import literal_eval

from odoo.tests import TransactionCase, tagged

MENUS = {
    'Accounting': ['Group', 'Ledger', 'Chart of Accounts'],
    'Inventory': ['Category', 'Group', 'Unit', 'Warehouse'],
    'Transactions': ['Purchase', 'Sales Order', 'Sales'],
    'Reports': ['Stock Summary', 'Trial Balance', 'Day Book', 'Cash Flow', 'Fund Flow'],
    'Company': [],
}


@tagged('post_install', '-at_install')
class TestMenus(TransactionCase):

    def test_header_menus(self):
        root = self.env.ref('jtc_store.menu_jtc_store_root')
        sections = root.child_id.sorted('sequence')
        self.assertEqual(sections.mapped('name'), list(MENUS))
        for section in sections:
            entries = section.child_id.sorted('sequence')
            self.assertEqual(entries.mapped('name'), MENUS[section.name])
            for menu in entries or section:
                self.assertTrue(menu.action, menu.complete_name)

    def test_groups_and_ledgers_are_listed_apart(self):
        Account = self.env['account.account']
        group = Account.create({'name': 'Test Group', 'code': '999901',
                                'account_type': 'expense', 'jtc_is_group': True})
        ledger = Account.create({'name': 'Test Ledger', 'code': '999902',
                                 'account_type': 'expense', 'parent_id': group.id})
        for xmlid, inside, outside in (
                ('jtc_store.action_jtc_group', group, ledger),
                ('jtc_store.action_jtc_ledger', ledger, group)):
            action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
            found = Account.search(literal_eval(action['domain']))
            self.assertIn(inside, found)
            self.assertNotIn(outside, found)
