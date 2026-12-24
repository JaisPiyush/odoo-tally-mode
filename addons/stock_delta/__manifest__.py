{
    'name': 'Delta Stock and Stock Adjustment Records',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Date-range delta stock report per godown, stock counts with pending differences, and resolutions',
    'description': """
Stock tallying inside the Inventory app, built on Odoo's own stock moves, quants,
serial numbers (IMEIs), warehouses (godowns), inventory adjustments and scrap.

* Delta Stock report: for a date range, every item that moved in each godown with
  opening, inward, outward and closing stock, the net sales and purchases, the
  pending adjustment and the adjusted closing. "Sold only" and "Purchase only"
  limit the list to items with that kind of movement; closing stays the true closing.
* Stock Adjustment Record (SAR): a physical count per godown. Difference = actual -
  computer. Phones are compared IMEI by IMEI. Confirming it opens a pending item for
  each difference and changes nothing in stock on hand.
* Pending items close only through resolutions, with the history kept: Found,
  Explained by a late entry, Written off (scrap of that exact IMEI to a loss account),
  Accepted excess (positive inventory adjustment), Wrong godown (one internal transfer),
  Item swap (pairs a shortage and an excess). A recount of the same item and godown
  supersedes the older open items. Old open items are flagged.
""",
    'author': 'Piyush',
    'license': 'LGPL-3',
    'depends': ['stock_account', 'phone_trade'],
    'data': [
        'security/ir.access.csv',
        'data/stock_delta_data.xml',
        'views/stock_delta_report_views.xml',
        'views/stock_count_views.xml',
        'views/stock_count_pending_views.xml',
        'wizard/stock_count_resolve_views.xml',
        'views/res_config_settings_views.xml',
        'views/stock_delta_menus.xml',
    ],
    'installable': True,
}
