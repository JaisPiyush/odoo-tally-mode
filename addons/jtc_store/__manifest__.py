{
    'name': 'Jtc Store',
    'version': '20.0.1.0.0',
    'category': 'Sales',
    'summary': 'The store app: the first app in the menu and the one that opens after sign-in',
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': ['base_accounting_kit', 'sale_management', 'purchase', 'stock'],
    'data': [
        'views/account_account_views.xml',
        'views/jtc_store_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'jtc_store/static/src/**/*',
        ],
    },
    'installable': True,
    'application': True,
}
