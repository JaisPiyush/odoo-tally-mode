"""Tally voucher types and how they map onto Odoo."""

# key: (label, Tally hot key, Odoo move_type used for entries of this type)
VOUCHER_TYPES = [
    ('contra', 'Contra', 'F4'),
    ('payment', 'Payment', 'F5'),
    ('receipt', 'Receipt', 'F6'),
    ('journal', 'Journal', 'F7'),
    ('sales', 'Sales', 'F8'),
    ('purchase', 'Purchase', 'F9'),
    ('credit_note', 'Credit Note', 'Alt+F6'),
    ('debit_note', 'Debit Note', 'Alt+F5'),
]

VOUCHER_TYPE_SELECTION = [(key, label) for key, label, _hotkey in VOUCHER_TYPES]

# Journals Tally mode creates so each voucher type keeps its own numbering, as Tally does.
# Sales, Purchase, Credit Note and Debit Note reuse Odoo's own sale and purchase journals
# (credit and debit notes use those journals' refund sequences).
GENERAL_VOUCHER_JOURNALS = {
    'contra': ('Contra', 'CNTR'),
    'payment': ('Payment', 'PYMT'),
    'receipt': ('Receipt', 'RCPT'),
}

MOVE_TYPE_TO_VOUCHER = {
    'out_invoice': 'sales',
    'out_receipt': 'sales',
    'in_invoice': 'purchase',
    'in_receipt': 'purchase',
    'out_refund': 'credit_note',
    'in_refund': 'debit_note',
}
