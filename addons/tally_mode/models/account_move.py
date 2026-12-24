from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .voucher_types import MOVE_TYPE_TO_VOUCHER, VOUCHER_TYPE_SELECTION

# Changing any of these on a voucher counts as altering it.
LOCKED_MOVE_FIELDS = {
    'date', 'invoice_date', 'journal_id', 'partner_id', 'line_ids', 'invoice_line_ids',
    'ref', 'narration', 'currency_id', 'move_type', 'invoice_payment_term_id',
    'invoice_date_due', 'fiscal_position_id', 'name', 'state',
}
LOCKED_LINE_FIELDS = {
    'account_id', 'partner_id', 'debit', 'credit', 'balance', 'amount_currency',
    'price_unit', 'quantity', 'discount', 'tax_ids', 'product_id', 'date', 'move_id',
}


class AccountMove(models.Model):
    _inherit = 'account.move'

    tally_voucher_type = fields.Selection(
        VOUCHER_TYPE_SELECTION, string='Voucher Type',
        compute='_compute_tally_voucher_type', store=True, readonly=False, index=True)

    @api.depends('move_type', 'journal_id.tally_voucher_type')
    def _compute_tally_voucher_type(self):
        for move in self:
            if move.tally_voucher_type:
                continue
            move.tally_voucher_type = MOVE_TYPE_TO_VOUCHER.get(move.move_type) \
                or move.journal_id.tally_voucher_type or 'journal'

    # ------------------------------------------------------------------
    # Voucher lock: non-admins cannot touch vouchers dated before today
    # ------------------------------------------------------------------
    def _tally_lock_applies(self):
        if self.env.su or self.env.context.get('tally_skip_lock'):
            return False
        return not self.env.user.has_group('tally_mode.group_tally_admin')

    def _tally_check_not_past(self, action):
        if not self._tally_lock_applies():
            return
        today = fields.Date.context_today(self)
        for move in self:
            if not move.company_id.tally_lock_past_vouchers:
                continue
            if move.date and move.date < today and (move.state != 'draft' or move.name not in (False, '/')):
                raise UserError(_(
                    "You can't %(action)s %(voucher)s: it is dated %(date)s, and only a Tally Mode "
                    "administrator can change vouchers older than today.",
                    action=action, voucher=move.name or _('this voucher'), date=move.date))

    def write(self, vals):
        if LOCKED_MOVE_FIELDS & set(vals):
            self._tally_check_not_past(_('alter'))
        res = super().write(vals)
        if 'date' in vals or 'invoice_date' in vals:
            self._tally_check_not_past(_('move a voucher to'))
        return res

    def unlink(self):
        self._tally_check_not_past(_('delete'))
        return super().unlink()

    def button_draft(self):
        self._tally_check_not_past(_('reset to draft'))
        return super().button_draft()

    def button_cancel(self):
        self._tally_check_not_past(_('cancel'))
        return super().button_cancel()

    def _post(self, soft=True):
        if self._tally_lock_applies():
            today = fields.Date.context_today(self)
            for move in self:
                if move.company_id.tally_block_backdated_entry and move.date and move.date < today:
                    raise UserError(_(
                        "You can't post a voucher dated %(date)s: only a Tally Mode administrator "
                        "can enter vouchers dated before today.", date=move.date))
        return super()._post(soft=soft)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def write(self, vals):
        if LOCKED_LINE_FIELDS & set(vals) and self:
            self.move_id._tally_check_not_past(_('alter'))
        return super().write(vals)

    def unlink(self):
        if self:
            self.move_id._tally_check_not_past(_('alter'))
        return super().unlink()
