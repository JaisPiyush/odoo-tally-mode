{
    'name': 'Phone Trade (IMEI)',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'IMEI 1 / IMEI 2 on serial numbers, Luhn checks, warranty dates for a phone distributor',
    'description': """
Built on Odoo's own serial numbers (stock.lot):

* IMEI 1 is the serial number itself; IMEI 2 is an extra indexed field.
* Both are checked for 15 digits and the Luhn check digit, and must be unique
  across the database, including IMEI 2 against every IMEI 1.
* Searching a serial by either IMEI works everywhere Odoo searches lots
  (receipts, deliveries, POS, traceability).
* Handset categories turn on serial tracking and per-unit valuation, so each
  phone keeps its own purchase cost.
* Warranty months on the product give each sold IMEI a warranty end date.
""",
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': ['stock_account', 'point_of_sale'],
    'data': [
        'views/product_views.xml',
        'views/stock_lot_views.xml',
    ],
    'installable': True,
}
