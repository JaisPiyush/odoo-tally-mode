from odoo import api, fields, models

from .voucher_types import GENERAL_VOUCHER_JOURNALS, VOUCHER_TYPE_SELECTION


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    tally_voucher_type = fields.Selection(
        VOUCHER_TYPE_SELECTION, string='Tally Voucher Type',
        help='Voucher type that Tally mode posts into this journal.')

    @api.model
    def _tally_setup_journals(self, company):
        """Make sure every Tally voucher type has a journal. Safe to run again."""
        Journal = self.sudo().with_company(company)
        base = [('company_id', '=', company.id)]
        created = Journal.browse()
        for vtype, (name, code) in GENERAL_VOUCHER_JOURNALS.items():
            if Journal.search(base + [('tally_voucher_type', '=', vtype)], limit=1):
                continue
            existing = Journal.search(base + [('code', '=', code)], limit=1)
            if existing:
                existing.tally_voucher_type = vtype
                continue
            created |= Journal.create({
                'name': name, 'code': code, 'type': 'general',
                'company_id': company.id, 'tally_voucher_type': vtype,
            })
        misc = Journal.search(base + [('tally_voucher_type', '=', 'journal')], limit=1) or \
            Journal.search(base + [('type', '=', 'general'), ('tally_voucher_type', '=', False),
                                   ('code', 'not in', ['EXCH', 'CABA', 'STJ'])], limit=1)
        if misc and not misc.tally_voucher_type:
            misc.tally_voucher_type = 'journal'
        if not Journal.search(base + [('type', '=', 'cash')], limit=1):
            # Tally's Cash ledger: Odoo creates its account with the journal.
            created |= Journal.create({'name': 'Cash', 'code': 'CSH1', 'type': 'cash', 'company_id': company.id})
        for jtype, vtype in (('sale', 'sales'), ('purchase', 'purchase')):
            journal = Journal.search(base + [('type', '=', jtype)], limit=1)
            if journal and not journal.tally_voucher_type:
                journal.tally_voucher_type = vtype
        return created

    @api.model
    def _tally_journal(self, vtype, company=None):
        company = company or self.env.company
        mapping = {'credit_note': 'sales', 'debit_note': 'purchase'}
        key = mapping.get(vtype, vtype)
        journal = self.search([('company_id', '=', company.id), ('tally_voucher_type', '=', key)], limit=1)
        if not journal:
            self._tally_setup_journals(company)
            journal = self.search([('company_id', '=', company.id), ('tally_voucher_type', '=', key)], limit=1)
        return journal


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _load(self, template_code, company, install_demo, force_create=True):
        res = super()._load(template_code, company, install_demo, force_create)
        self.env['account.journal']._tally_setup_journals(self.env['res.company'].browse(company.id))
        return res
