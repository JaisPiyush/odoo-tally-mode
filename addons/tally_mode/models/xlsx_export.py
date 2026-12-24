"""Excel export of Tally-mode reports, for the CA.

Each report is recomputed on the server with the same parameters the screen used,
so the sheet always matches what the user saw (and respects hidden ledgers).
"""
import io

import xlsxwriter

from odoo import _, fields
from odoo.exceptions import UserError

ALLOWED = {'tree', 'balance_sheet', 'profit_loss', 'ledger', 'day_book', 'outstanding',
           'stock_summary', 'stock_item'}


def _columns(report, data):
    """(headers, rows as lists, number column indexes) for each report."""
    if report == 'tree':
        headers = [_('Particulars'), _('Opening'), _('Debit'), _('Credit'), _('Closing')]
        rows = [[r['label'], r['opening'], r['debit'], r['credit'], r['closing']] for r in data['rows']]
        t = data['total']
        rows.append([_('Grand Total'), t['opening'], t['debit'], t['credit'], t['closing']])
        return headers, rows, {1, 2, 3, 4}
    if report == 'balance_sheet':
        headers = [_('Liabilities'), _('Amount'), _('Assets'), _('Amount')]
        left, right = data['liabilities'], data['assets']
        rows = []
        for i in range(max(len(left), len(right))):
            l = left[i] if i < len(left) else None
            r = right[i] if i < len(right) else None
            rows.append([l['label'] if l else '', l['amount'] if l else None,
                         r['label'] if r else '', r['amount'] if r else None])
        rows.append([_('Total'), sum(x['amount'] for x in left), _('Total'), data['total']])
        return headers, rows, {1, 3}
    if report == 'profit_loss':
        headers = [_('Expenses'), _('Amount'), _('Income'), _('Amount')]
        left, right = data['expenses'], data['incomes']
        net = data['net_profit']
        left = left + ([{'label': _('Net Profit'), 'amount': net}] if net >= 0 else [])
        right = right + ([{'label': _('Net Loss'), 'amount': -net}] if net < 0 else [])
        rows = []
        for i in range(max(len(left), len(right))):
            l = left[i] if i < len(left) else None
            r = right[i] if i < len(right) else None
            rows.append([l['label'] if l else '', l['amount'] if l else None,
                         r['label'] if r else '', r['amount'] if r else None])
        return headers, rows, {1, 3}
    if report == 'ledger':
        headers = [_('Date'), _('Particulars'), _('Vch Type'), _('Vch No.'), _('Debit'), _('Credit'), _('Balance')]
        rows = [['', _('Opening Balance'), '', '', None, None, data['opening']]]
        rows += [[r['date'], r['particulars'], r['voucher_type'], r['number'], r['debit'] or None,
                  r['credit'] or None, r['balance']] for r in data['rows']]
        rows.append(['', _('Closing Balance'), '', '', data['total_debit'], data['total_credit'], data['closing']])
        return headers, rows, {4, 5, 6}
    if report == 'day_book':
        headers = [_('Date'), _('Particulars'), _('Vch Type'), _('Vch No.'), _('Ref'), _('Debit'), _('Credit')]
        rows = [[r['date'], r['particulars'], r['voucher_type'], r['number'], r['ref'],
                 r['debit'] or None, r['credit'] or None] for r in data['rows']]
        return headers, rows, {5, 6}
    if report == 'outstanding':
        headers = [_('Party'), _('Date'), _('Ref. No.'), _('Bill Ref'), _('Due on'), _('Overdue (days)'), _('Pending')]
        rows = [[r['party'], r['date'], r['number'], r['ref'], r['due'], r['overdue_days'], r['pending']]
                for r in data['rows']]
        rows.append([_('Total'), '', '', '', '', None, data['total']])
        return headers, rows, {6}
    if report == 'stock_summary':
        headers = [_('Particulars'), _('Quantity'), _('Unit'), _('Rate'), _('Value')]
        rows = [[('    ' if r.get('indent') else '') + r['label'], r['qty'], r.get('uom', ''),
                 r.get('rate') if r['kind'] == 'item' else None, r['value']] for r in data['rows']]
        rows.append([_('Grand Total'), None, '', None, data['total_value']])
        return headers, rows, {1, 3, 4}
    if report == 'stock_item':
        headers = [_('IMEI 1'), _('IMEI 2'), _('Godown'), _('Quantity'), _('Since'), _('Value')]
        rows = [[r['imei'], r['imei2'], r['godown'], r['qty'], r['in_date'], r['value']] for r in data['rows']]
        return headers, rows, {3, 5}
    raise UserError(_('This report cannot be exported.'))


def build_report_xlsx(env, report, params):
    if report not in ALLOWED:
        raise UserError(_('This report cannot be exported.'))
    method = getattr(env['tally.report'], report)
    data = method(**params)
    if data.get('goto'):
        raise UserError(_('Open the ledger to export it.'))
    headers, rows, number_cols = _columns(report, data)

    buf = io.BytesIO()
    book = xlsxwriter.Workbook(buf, {'in_memory': True})
    sheet = book.add_worksheet((data.get('title') or report)[:31])
    bold = book.add_format({'bold': True})
    head = book.add_format({'bold': True, 'bottom': 1, 'bg_color': '#D9E1F2'})
    money = book.add_format({'num_format': '#,##0.00'})
    company = env.company
    period = ' to '.join(filter(None, [data.get('date_from'), data.get('date_to')]))
    sheet.write(0, 0, company.name, bold)
    sheet.write(1, 0, data.get('title') or '', bold)
    sheet.write(2, 0, period)
    for c, h in enumerate(headers):
        sheet.write(4, c, h, head)
    for r, row in enumerate(rows, start=5):
        for c, value in enumerate(row):
            if value is None:
                continue
            if c in number_cols and isinstance(value, (int, float)):
                sheet.write_number(r, c, value, money)
            else:
                sheet.write(r, c, value)
    for c in range(len(headers)):
        sheet.set_column(c, c, 40 if c in (0, 1) and c not in number_cols else 16)
    book.close()
    stamp = fields.Date.to_string(fields.Date.context_today(env['tally.report']))
    filename = '%s %s.xlsx' % (data.get('title') or report, stamp)
    return buf.getvalue(), filename
