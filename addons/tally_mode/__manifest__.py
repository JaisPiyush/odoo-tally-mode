{
    'name': 'Tally Mode',
    'version': '20.0.1.1.0',
    'category': 'Accounting/Accounting',
    'summary': 'Keyboard-first TallyPrime-style screens on top of standard Odoo accounting and inventory',
    'description': """
Tally Mode gives Odoo the TallyPrime way of working without changing what Odoo stores:

* Gateway of Tally with single-letter menus, Go To (Alt+G) and Tally's voucher keys
  (F4 Contra, F5 Payment, F6 Receipt, F7 Journal, F8 Sales, F9 Purchase,
  Alt+F6 Credit Note, Alt+F5 Debit Note), Enter to move on, Ctrl+A to accept, Esc to go back.
* Item vouchers create Odoo sale/purchase orders, transfers with the exact IMEIs, and
  invoices; accounting vouchers create journal entries with Tally's bill-wise allocation.
* Reports with Enter-to-drill and Esc-to-go-back: Balance Sheet, Profit & Loss,
  Trial Balance, Group Summary, Ledger, Day Book, Outstandings, Stock Summary, IMEI Enquiry.
* Excel export of every report.
* Jump to Odoo's own apps and menus from Tally mode (Alt+O, Go To, or J on the Gateway), and
  back with Alt+Shift+T or the Tally button in Odoo's menu bar.
* Voucher lock: only Tally Mode administrators can alter vouchers dated before today.
* Hidden ledgers: accounts and parties can be hidden per user from every list and search.
""",
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': ['account', 'sale_stock', 'purchase_stock', 'phone_trade', 'web'],
    'data': [
        'security/tally_security.xml',
        'security/ir.access.csv',
        'views/account_views.xml',
        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
        'views/tally_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tally_mode/static/src/**/*',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
}
