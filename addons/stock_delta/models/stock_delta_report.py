import io

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .stock_delta_compute import day_bounds, movement_by_godown

MOVEMENT = [
    ('all', 'All movements'),
    ('sale', 'Sold only'),
    ('purchase', 'Purchase only'),
]


class StockDeltaReport(models.Model):
    _name = 'stock.delta.report'
    _description = 'Delta Stock Report'
    _order = 'id desc'

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date('From', required=True, default=fields.Date.context_today)
    date_to = fields.Date('To', required=True, default=fields.Date.context_today)
    movement = fields.Selection(
        MOVEMENT, string='Movement', required=True, default='all',
        help='Sold only lists the items that had sales or sales returns in the period; '
             'Purchase only lists the items that had purchases or purchase returns. '
             'Opening and closing are always the true stock.')
    warehouse_ids = fields.Many2many(
        'stock.warehouse', string='Godowns', check_company=True,
        help='Leave empty for all godowns.')
    include_pending = fields.Boolean(
        'Also list items with pending adjustments', default=True,
        help='Also list items that did not move in the period but still have a pending adjustment.')
    line_ids = fields.One2many('stock.delta.report.line', 'report_id', string='Lines')
    line_count = fields.Integer(compute='_compute_counts')
    pending_line_count = fields.Integer(compute='_compute_counts')
    computed_at = fields.Datetime(readonly=True)
    count_ids = fields.One2many('stock.count', 'report_id', string='Stock Adjustment Records')

    @api.depends('date_from', 'date_to', 'movement')
    def _compute_name(self):
        labels = dict(MOVEMENT)
        for report in self:
            name = _('Delta stock %(from)s to %(to)s', **{'from': report.date_from, 'to': report.date_to})
            if report.movement != 'all':
                name += ' (%s)' % labels[report.movement]
            report.name = name

    @api.depends('line_ids.pending_qty')
    def _compute_counts(self):
        for report in self:
            report.line_count = len(report.line_ids)
            report.pending_line_count = len(report.line_ids.filtered('pending_qty'))

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for report in self:
            if report.date_from > report.date_to:
                raise UserError(_('The start date is after the end date.'))

    @api.model_create_multi
    def create(self, vals_list):
        reports = super().create(vals_list)
        reports.action_compute()
        return reports

    # ------------------------------------------------------------------
    def action_compute(self):
        Line = self.env['stock.delta.report.line']
        Pending = self.env['stock.count.pending']
        for report in self:
            report.line_ids.unlink()
            dt_from, dt_to = day_bounds(self.env, report.date_from, report.date_to)
            warehouses = report.warehouse_ids or self.env['stock.warehouse'].search(
                [('company_id', '=', report.company_id.id)])
            data = movement_by_godown(self.env, report.company_id, dt_from, dt_to, warehouses.ids)
            pending = Pending._open_qty_by_godown(report.company_id, warehouses.ids, dt_to)
            keys = set()
            for key, row in data.items():
                if report.movement == 'sale':
                    moved = row['n_sale']
                elif report.movement == 'purchase':
                    moved = row['n_purchase']
                else:
                    moved = row['n_moves']
                if moved:
                    keys.add(key)
            if report.include_pending:
                keys |= {k for k, qty in pending.items() if qty}
            vals = []
            empty = dict.fromkeys(('opening', 'sale_out', 'sale_return', 'purchase_in',
                                   'purchase_return', 'other_in', 'other_out'), 0.0)
            for product_id, wh_id in keys:
                row = data.get((product_id, wh_id), empty)
                vals.append({
                    'report_id': report.id,
                    'product_id': product_id,
                    'warehouse_id': wh_id,
                    'opening_qty': row['opening'],
                    'sale_out_qty': row['sale_out'],
                    'sale_return_qty': row['sale_return'],
                    'purchase_in_qty': row['purchase_in'],
                    'purchase_return_qty': row['purchase_return'],
                    'other_in_qty': row['other_in'],
                    'other_out_qty': row['other_out'],
                    'pending_qty': pending.get((product_id, wh_id), 0.0),
                })
            Line.create(vals)
            report.computed_at = fields.Datetime.now()
        return True

    def action_open_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock_delta.action_stock_delta_report_line')
        action['domain'] = [('report_id', '=', self.id)]
        action['name'] = self.name
        action['context'] = {'default_report_id': self.id}
        return action

    def action_new_count(self):
        """Open a new Stock Adjustment Record for this report (one godown)."""
        self.ensure_one()
        warehouses = self.warehouse_ids or self.line_ids.warehouse_id
        ctx = {'default_report_id': self.id}
        if len(warehouses) == 1:
            ctx['default_warehouse_id'] = warehouses.id
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.count',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'context': ctx,
        }

    # ------------------------------------------------------------------
    def action_export_xlsx(self):
        self.ensure_one()
        content = self._build_xlsx()
        filename = '%s.xlsx' % self.name.replace('/', '-')
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'raw': content,
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def _xlsx_columns(self):
        return [
            (_('Godown'), lambda l: l.warehouse_id.name, False),
            (_('Category'), lambda l: l.categ_id.display_name or '', False),
            (_('Item'), lambda l: l.product_id.display_name, False),
            (_('Opening'), lambda l: l.opening_qty, True),
            (_('Inward'), lambda l: l.in_qty, True),
            (_('Outward'), lambda l: l.out_qty, True),
            (_('Closing'), lambda l: l.closing_qty, True),
            (_('Sold (net)'), lambda l: l.sale_qty, True),
            (_('Purchased (net)'), lambda l: l.purchase_qty, True),
            (_('Pending adjustment'), lambda l: l.pending_qty, True),
            (_('Adjusted closing'), lambda l: l.adjusted_qty, True),
        ]

    def _build_xlsx(self):
        buf = io.BytesIO()
        book = xlsxwriter.Workbook(buf, {'in_memory': True})
        sheet = book.add_worksheet(_('Delta Stock'))
        bold = book.add_format({'bold': True})
        head = book.add_format({'bold': True, 'bottom': 1, 'text_wrap': True})
        num = book.add_format({'num_format': '#,##0.##;-#,##0.##;"-"'})
        num_bold = book.add_format({'num_format': '#,##0.##;-#,##0.##;"-"', 'bold': True, 'top': 1})
        sheet.write(0, 0, self.company_id.name, bold)
        sheet.write(1, 0, self.name, bold)
        godowns = ', '.join(self.warehouse_ids.mapped('name')) or _('All godowns')
        sheet.write(2, 0, _('Godowns: %s', godowns))
        cols = self._xlsx_columns()
        for c, (title, _get, _n) in enumerate(cols):
            sheet.write(4, c, title, head)
        lines = self.line_ids.sorted(lambda l: (l.warehouse_id.name or '', l.categ_id.display_name or '',
                                                l.product_id.display_name or ''))
        row = 5
        for line in lines:
            for c, (_title, get, is_num) in enumerate(cols):
                sheet.write(row, c, get(line), num if is_num else None)
            row += 1
        sheet.write(row, 0, _('Total'), bold)
        for c, (_title, get, is_num) in enumerate(cols):
            if is_num and c >= 3:
                sheet.write(row, c, sum(get(l) for l in lines), num_bold)
        sheet.set_column(0, 1, 16)
        sheet.set_column(2, 2, 34)
        sheet.set_column(3, len(cols) - 1, 11)
        sheet.freeze_panes(5, 3)
        book.close()
        return buf.getvalue()


class StockDeltaReportLine(models.Model):
    _name = 'stock.delta.report.line'
    _description = 'Delta Stock Report Line'
    _order = 'warehouse_id, categ_id, product_id'

    report_id = fields.Many2one('stock.delta.report', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='report_id.company_id', store=True)
    product_id = fields.Many2one('product.product', 'Item', required=True, readonly=True)
    categ_id = fields.Many2one(related='product_id.categ_id', store=True, string='Stock Group')
    is_handset = fields.Boolean(related='product_id.is_handset', string='Handset (IMEI)')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    warehouse_id = fields.Many2one('stock.warehouse', 'Godown', required=True, readonly=True)
    opening_qty = fields.Float('Opening', digits='Product Unit', readonly=True)
    purchase_in_qty = fields.Float('Purchased', digits='Product Unit', readonly=True)
    purchase_return_qty = fields.Float('Purchase Returns', digits='Product Unit', readonly=True)
    sale_out_qty = fields.Float('Sold', digits='Product Unit', readonly=True)
    sale_return_qty = fields.Float('Sales Returns', digits='Product Unit', readonly=True)
    other_in_qty = fields.Float('Other Inward', digits='Product Unit', readonly=True,
                                help='Inventory adjustments, transfers from other godowns and other inward moves')
    other_out_qty = fields.Float('Other Outward', digits='Product Unit', readonly=True,
                                 help='Scrap, write-offs, transfers to other godowns and other outward moves')
    in_qty = fields.Float('Inward', compute='_compute_totals', store=True, digits='Product Unit')
    out_qty = fields.Float('Outward', compute='_compute_totals', store=True, digits='Product Unit')
    closing_qty = fields.Float('Closing', compute='_compute_totals', store=True, digits='Product Unit')
    sale_qty = fields.Float('Sold (net)', compute='_compute_totals', store=True, digits='Product Unit',
                            help='Sales minus sales returns')
    purchase_qty = fields.Float('Purchased (net)', compute='_compute_totals', store=True, digits='Product Unit',
                                help='Purchases minus purchase returns')
    net_change = fields.Float('Net Change', compute='_compute_totals', store=True, digits='Product Unit')
    pending_qty = fields.Float('Pending Adjustment', digits='Product Unit', readonly=True,
                               help='Open differences from Stock Adjustment Records (actual - computer) '
                                    'at the end of the period. They do not change stock on hand.')
    adjusted_qty = fields.Float('Adjusted Closing', compute='_compute_totals', store=True, digits='Product Unit',
                                help='Closing plus pending adjustment: what should be on the shelf')
    has_pending = fields.Boolean(compute='_compute_totals', store=True)

    @api.depends('opening_qty', 'purchase_in_qty', 'purchase_return_qty', 'sale_out_qty', 'sale_return_qty',
                 'other_in_qty', 'other_out_qty', 'pending_qty')
    def _compute_totals(self):
        for line in self:
            line.in_qty = line.purchase_in_qty + line.sale_return_qty + line.other_in_qty
            line.out_qty = line.sale_out_qty + line.purchase_return_qty + line.other_out_qty
            line.net_change = line.in_qty - line.out_qty
            line.closing_qty = line.opening_qty + line.net_change
            line.sale_qty = line.sale_out_qty - line.sale_return_qty
            line.purchase_qty = line.purchase_in_qty - line.purchase_return_qty
            line.adjusted_qty = line.closing_qty + line.pending_qty
            line.has_pending = bool(line.pending_qty)

    def action_open_pending(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock_delta.action_stock_count_pending')
        action['domain'] = [('product_id', '=', self.product_id.id), ('warehouse_id', '=', self.warehouse_id.id)]
        action['context'] = {'search_default_open': 1}
        return action

    def action_open_moves(self):
        self.ensure_one()
        dt_from, dt_to = day_bounds(self.env, self.report_id.date_from, self.report_id.date_to)
        view_loc = self.warehouse_id.view_location_id
        return {
            'type': 'ir.actions.act_window',
            'name': _('Moves of %s', self.product_id.display_name),
            'res_model': 'stock.move.line',
            'view_mode': 'list,form',
            'domain': [('product_id', '=', self.product_id.id), ('state', '=', 'done'),
                       ('date', '>=', dt_from), ('date', '<', dt_to),
                       '|', ('location_id', 'child_of', view_loc.id), ('location_dest_id', 'child_of', view_loc.id)],
        }

    def action_count_selected(self):
        """Create one draft Stock Adjustment Record per godown for the selected items,
        prefilled with the computer stock: edit only what differs."""
        if not self:
            raise UserError(_('Select the items to count.'))
        counts = self.env['stock.count']
        for warehouse in self.warehouse_id:
            lines = self.filtered(lambda l: l.warehouse_id == warehouse)
            count = self.env['stock.count'].create({
                'warehouse_id': warehouse.id,
                'report_id': lines.report_id[:1].id,
                'company_id': lines.report_id[:1].company_id.id,
            })
            count._add_products(lines.product_id)
            counts |= count
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.count',
            'name': _('Stock Adjustment Records'),
        }
        if len(counts) == 1:
            action.update(view_mode='form', views=[(False, 'form')], res_id=counts.id)
        else:
            action.update(view_mode='list,form', views=[(False, 'list'), (False, 'form')],
                          domain=[('id', 'in', counts.ids)])
        return action
