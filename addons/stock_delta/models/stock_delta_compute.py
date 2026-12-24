"""Stock balances per godown straight from Odoo's done stock move lines.

A godown is an Odoo warehouse. A move line counts for a godown when one side of it is an
internal location of that warehouse and the other side is not (moves between two shelves of
the same godown change nothing). The other side tells what kind of movement it is:

* customer location: sales (out) and sales returns (in), POS orders included
* vendor location: purchases (in) and purchase returns (out)
* anything else (inventory adjustment, scrap, another godown, transit): other
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields

_LEGS_SQL = """
WITH ml AS (
    SELECT l.product_id, l.lot_id, l.quantity_product_uom AS qty, l.date,
           s.warehouse_id AS src_wh, s.usage AS src_usage,
           d.warehouse_id AS dst_wh, d.usage AS dst_usage
      FROM stock_move_line l
      JOIN stock_move m ON m.id = l.move_id
      JOIN stock_location s ON s.id = l.location_id
      JOIN stock_location d ON d.id = l.location_dest_id
      JOIN product_product pp ON pp.id = l.product_id
      JOIN product_template pt ON pt.id = pp.product_tmpl_id
     WHERE m.state = 'done'
       AND pt.is_storable
       AND l.company_id = %(company)s
       AND l.date < %(date_to)s
       {extra}
), legs AS (
    SELECT product_id, lot_id, dst_wh AS wh, qty, src_usage AS other_usage, date
      FROM ml
     WHERE dst_usage = 'internal' AND dst_wh IS NOT NULL
       AND NOT (src_usage = 'internal' AND src_wh IS NOT DISTINCT FROM dst_wh)
    UNION ALL
    SELECT product_id, lot_id, src_wh AS wh, -qty, dst_usage AS other_usage, date
      FROM ml
     WHERE src_usage = 'internal' AND src_wh IS NOT NULL
       AND NOT (dst_usage = 'internal' AND dst_wh IS NOT DISTINCT FROM src_wh)
)
"""


def day_bounds(env, date_from, date_to):
    """UTC datetimes for the start of date_from and the end of date_to in the user's time zone."""
    tz = ZoneInfo(env.context.get('tz') or env.user.tz or 'UTC')
    start = datetime.combine(fields.Date.to_date(date_from), time.min, tzinfo=tz)
    end = datetime.combine(fields.Date.to_date(date_to) + timedelta(days=1), time.min, tzinfo=tz)
    utc = ZoneInfo('UTC')
    return (start.astimezone(utc).replace(tzinfo=None), end.astimezone(utc).replace(tzinfo=None))


def _extra(warehouse_ids, product_ids):
    extra, params = [], {}
    if warehouse_ids:
        extra.append('AND (s.warehouse_id = ANY(%(whs)s) OR d.warehouse_id = ANY(%(whs)s))')
        params['whs'] = list(warehouse_ids)
    if product_ids:
        extra.append('AND l.product_id = ANY(%(products)s)')
        params['products'] = list(product_ids)
    return '\n       '.join(extra), params


def movement_by_godown(env, company, dt_from, dt_to, warehouse_ids=None, product_ids=None):
    """{(product_id, warehouse_id): {opening, sale_out, sale_return, purchase_in,
    purchase_return, other_in, other_out}} for [dt_from, dt_to)."""
    extra, params = _extra(warehouse_ids, product_ids)
    query = _LEGS_SQL.format(extra=extra) + """
    SELECT product_id, wh,
           COALESCE(SUM(qty) FILTER (WHERE date < %(date_from)s), 0) AS opening,
           COALESCE(SUM(-qty) FILTER (WHERE date >= %(date_from)s AND qty < 0 AND other_usage = 'customer'), 0) AS sale_out,
           COALESCE(SUM(qty) FILTER (WHERE date >= %(date_from)s AND qty > 0 AND other_usage = 'customer'), 0) AS sale_return,
           COALESCE(SUM(qty) FILTER (WHERE date >= %(date_from)s AND qty > 0 AND other_usage = 'supplier'), 0) AS purchase_in,
           COALESCE(SUM(-qty) FILTER (WHERE date >= %(date_from)s AND qty < 0 AND other_usage = 'supplier'), 0) AS purchase_return,
           COALESCE(SUM(qty) FILTER (WHERE date >= %(date_from)s AND qty > 0 AND other_usage NOT IN ('customer', 'supplier')), 0) AS other_in,
           COALESCE(SUM(-qty) FILTER (WHERE date >= %(date_from)s AND qty < 0 AND other_usage NOT IN ('customer', 'supplier')), 0) AS other_out,
           COUNT(*) FILTER (WHERE date >= %(date_from)s AND other_usage = 'customer') AS n_sale,
           COUNT(*) FILTER (WHERE date >= %(date_from)s AND other_usage = 'supplier') AS n_purchase,
           COUNT(*) FILTER (WHERE date >= %(date_from)s) AS n_moves
      FROM legs
     {wh_filter}
     GROUP BY product_id, wh
    """.format(wh_filter='WHERE wh = ANY(%(whs)s)' if warehouse_ids else '')
    params.update(company=company.id, date_from=dt_from, date_to=dt_to)
    env['stock.move.line'].flush_model()
    env['stock.move'].flush_model(['state'])
    env.cr.execute(query, params)
    result = {}
    for row in env.cr.dictfetchall():
        result[(row.pop('product_id'), row.pop('wh'))] = row
    return result


def balance_by_lot(env, company, warehouse, dt, product_ids):
    """{(product_id, lot_id or None): quantity} in the godown at datetime dt (inclusive)."""
    extra, params = _extra([warehouse.id], product_ids)
    query = _LEGS_SQL.format(extra=extra) + """
    SELECT product_id, lot_id, SUM(qty) AS qty
      FROM legs
     WHERE wh = %(wh)s
     GROUP BY product_id, lot_id
    """
    # "inclusive" of the count moment: everything done up to and including dt
    params.update(company=company.id, date_to=dt + timedelta(seconds=1), wh=warehouse.id)
    env['stock.move.line'].flush_model()
    env['stock.move'].flush_model(['state'])
    env.cr.execute(query, params)
    return {(r['product_id'], r['lot_id']): r['qty'] for r in env.cr.dictfetchall()}
