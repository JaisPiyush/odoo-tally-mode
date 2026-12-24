/** Masters open in Odoo's own forms (create) or lists (alter): Tally mode adds no master screens of its own. */
export const MASTERS = [
    { key: "ledger", letter: "L", label: "Ledger", model: "account.account" },
    { key: "party", letter: "P", label: "Party (Debtor / Creditor)", model: "res.partner" },
    { key: "item", letter: "I", label: "Stock Item", model: "product.template", context: { default_is_storable: true } },
    { key: "group", letter: "S", label: "Stock Group (Brand)", model: "product.category" },
    { key: "godown", letter: "G", label: "Godown", model: "stock.warehouse" },
    { key: "unit", letter: "U", label: "Unit", model: "uom.uom" },
    { key: "pricelist", letter: "R", label: "Price List", model: "product.pricelist" },
    { key: "imei", letter: "M", label: "IMEI / Serial Numbers", model: "stock.lot", alterOnly: true },
];

/** Every place Go To (Alt+G) can open. */
export function destinations(info) {
    const list = [
        { label: "Gateway of Tally", screen: { kind: "gateway" } },
        { label: "Balance Sheet", screen: { kind: "bs" } },
        { label: "Profit & Loss A/c", screen: { kind: "pl" } },
        { label: "Trial Balance", screen: { kind: "tree", node: "" } },
        { label: "Day Book", screen: { kind: "daybook" } },
        { label: "Stock Summary", screen: { kind: "stock" } },
        { label: "Bills Receivable", screen: { kind: "outstanding", outKind: "receivable" } },
        { label: "Bills Payable", screen: { kind: "outstanding", outKind: "payable" } },
        { label: "IMEI Enquiry", screen: { kind: "imei" } },
        { label: "Sundry Debtors", screen: { kind: "tree", node: "grp:sundry_debtors" } },
        { label: "Sundry Creditors", screen: { kind: "tree", node: "grp:sundry_creditors" } },
        { label: "Cash-in-Hand", screen: { kind: "tree", node: "grp:cash_in_hand" } },
        { label: "Bank Accounts", screen: { kind: "tree", node: "grp:bank_accounts" } },
        { label: "Duties & Taxes", screen: { kind: "tree", node: "grp:duties_taxes" } },
        { label: "Sales Accounts", screen: { kind: "tree", node: "grp:sales" } },
        { label: "Indirect Expenses", screen: { kind: "tree", node: "grp:indirect_expenses" } },
    ];
    for (const vt of info.voucher_types || []) {
        list.push({ label: `${vt.label} Voucher (${vt.hotkey})`, screen: { kind: "voucher", vtype: vt.key } });
    }
    for (const m of MASTERS) {
        if (!m.alterOnly) {
            list.push({ label: `Create ${m.label}`, master: m, mode: "create" });
        }
        list.push({ label: `Alter ${m.label}`, master: m, mode: "alter" });
    }
    return list;
}

