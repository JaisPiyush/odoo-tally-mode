{
    'name': 'Tally Store (phone distribution)',
    'version': '20.0.1.0.0',
    'category': 'Hidden',
    'summary': 'Installs everything the store runs on: Indian accounting, inventory, sales, purchase, POS, the Cybrosys accounting kit and Tally mode',
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': [
        'l10n_in',
        'sale_management', 'purchase', 'stock', 'point_of_sale',
        'base_accounting_kit',
        'phone_trade',
        'tally_mode',
        'tally_backup',
        'stock_delta',
    ],
    'data': [
        'views/res_users_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
}
