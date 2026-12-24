import json


from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

from ..models.xlsx_export import build_report_xlsx


class TallyExport(http.Controller):

    @http.route('/tally_mode/export/xlsx', type='http', auth='user', methods=['POST'], csrf=True)
    def export_xlsx(self, report, params='{}', **kw):
        params = json.loads(params or '{}')
        content, filename = build_report_xlsx(request.env, report, params)
        return request.make_response(content, headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(filename)),
        ])
