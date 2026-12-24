import { Component, onMounted, onPatched, proxy, signal, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { fmt, fmtDate, fmtQty, parseAmount, parseDate } from "../utils";
import { PickList } from "../picklist/picklist";

const ITEM_TYPES = ["sales", "purchase", "credit_note", "debit_note"];
const CASH_TYPES = ["receipt", "payment", "contra"];

const BILL_TYPES = [
    { key: "agst", label: "Agst Ref" },
    { key: "new", label: "New Ref" },
    { key: "advance", label: "Advance" },
    { key: "on_account", label: "On Account" },
];

function emptyItem() {
    return { product: null, qty: "", rate: "", imeis: [] };
}
function emptyLedger(drCr = "dr") {
    return { ledger: null, amount: "", dr_cr: drCr, bills: [] };
}

/**
 * One voucher entry screen for every Tally voucher type.
 *
 * The cursor moves through an ordered list of fields (fieldOrder). Enter commits the
 * field and moves on, Backspace on an empty field steps back, Ctrl+A accepts the
 * voucher, Esc steps out of a popup or asks before quitting.
 */
export class VoucherScreen extends Component {
    static template = "tally_mode.VoucherScreen";
    static components = { PickList };

    props = useProps({ app: t.object(), screen: t.object() });
    root = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.app = this.props.app;
        this.app.activeScreen = this;
        this.state = proxy(this.blankState(this.props.screen.vtype || "sales"));
        this.searchSeq = 0;
        onMounted(() => this.focusCurrent(true));
        onPatched(() => this.focusCurrent(false));
    }

    // ------------------------------------------------------------------
    // State
    // ------------------------------------------------------------------
    blankState(vtype, keep = {}) {
        const info = this.app.info;
        const warehouses = info.warehouses || [];
        const state = {
            vtype,
            mode: ITEM_TYPES.includes(vtype) ? "item" : "entry",
            date: keep.date || info.today,
            ref: "",
            narration: "",
            partner: null,
            warehouse: warehouses.length ? warehouses[0] : null,
            cashAccount: null,
            items: [emptyItem()],
            ledgers: [emptyLedger(vtype === "journal" ? "dr" : this.defaultSide(vtype))],
            text: {},
            focus: null,
            pick: null,
            popup: null,
            message: "",
            saving: false,
            lastSaved: keep.lastSaved || "",
        };
        if (CASH_TYPES.includes(vtype) && info.cash_bank_accounts?.length) {
            state.cashAccount = keep.cashAccount || info.cash_bank_accounts[0];
        }
        state.focus = this.firstField(state);
        return state;
    }

    defaultSide(vtype) {
        return { receipt: "cr", payment: "dr", contra: "dr" }[vtype] || "dr";
    }

    get vtypeLabel() {
        const vt = (this.app.info.voucher_types || []).find((v) => v.key === this.state.vtype);
        return vt ? vt.label : this.state.vtype;
    }

    get isItemType() {
        return ITEM_TYPES.includes(this.state.vtype);
    }

    get isItemMode() {
        return this.isItemType && this.state.mode === "item";
    }

    get isCashType() {
        return CASH_TYPES.includes(this.state.vtype);
    }

    get showGodown() {
        return this.isItemMode && (this.app.info.warehouses || []).length > 1;
    }

    get refLabel() {
        return ["purchase", "debit_note"].includes(this.state.vtype) ? "Supplier Invoice No." : "Reference No.";
    }

    get partyLabel() {
        return "Party A/c name";
    }

    // ------------------------------------------------------------------
    // Field order (the cursor path)
    // ------------------------------------------------------------------
    firstField(state = this.state) {
        return this.fieldOrder(state).find((f) => f !== "date");
    }

    fieldOrder(state = this.state) {
        const order = ["date", "ref"];
        const vtype = state.vtype;
        if (ITEM_TYPES.includes(vtype)) {
            order.push("party");
            if (state.mode === "item") {
                if ((this.app.info.warehouses || []).length > 1) {
                    order.push("godown");
                }
                state.items.forEach((_row, i) => order.push(`item:${i}`, `qty:${i}`, `rate:${i}`));
            } else {
                state.ledgers.forEach((_row, i) => order.push(`ledger:${i}`, `amount:${i}`));
            }
        } else {
            if (CASH_TYPES.includes(vtype)) {
                order.push("account");
            }
            state.ledgers.forEach((_row, i) => {
                if (vtype === "journal") {
                    order.push(`drcr:${i}`);
                }
                order.push(`ledger:${i}`, `amount:${i}`);
            });
        }
        order.push("narration");
        return order;
    }

    rowOf(field) {
        const [, index] = field.split(":");
        return index === undefined ? -1 : Number(index);
    }

    kindOf(field) {
        return field.split(":")[0];
    }

    isPickField(field) {
        return ["party", "godown", "account", "item", "ledger"].includes(this.kindOf(field));
    }

    // ------------------------------------------------------------------
    // Display helpers used by the template
    // ------------------------------------------------------------------
    displayValue(field) {
        const st = this.state;
        if (field in st.text) {
            return st.text[field];
        }
        const kind = this.kindOf(field);
        const i = this.rowOf(field);
        switch (kind) {
            case "date":
                return fmtDate(st.date);
            case "ref":
                return st.ref;
            case "narration":
                return st.narration;
            case "party":
                return st.partner ? st.partner.name : "";
            case "godown":
                return st.warehouse ? st.warehouse.name : "";
            case "account":
                return st.cashAccount ? st.cashAccount.name : "";
            case "item":
                return st.items[i]?.product ? st.items[i].product.name : "";
            case "qty":
                return st.items[i]?.qty === "" ? "" : fmtQty(st.items[i].qty);
            case "rate":
                return st.items[i]?.rate === "" ? "" : fmt(st.items[i].rate);
            case "ledger":
                return st.ledgers[i]?.ledger ? st.ledgers[i].ledger.name : "";
            case "amount":
                return st.ledgers[i]?.amount === "" ? "" : fmt(st.ledgers[i].amount);
            case "drcr":
                return st.ledgers[i]?.dr_cr === "cr" ? "Cr" : "Dr";
        }
        return "";
    }

    itemAmount(row) {
        const qty = Number(row.qty) || 0;
        const rate = Number(row.rate) || 0;
        return qty * rate;
    }

    get itemTotal() {
        return this.state.items.reduce((sum, row) => sum + this.itemAmount(row), 0);
    }

    get ledgerTotals() {
        let dr = 0;
        let cr = 0;
        for (const row of this.state.ledgers) {
            const amount = Number(row.amount) || 0;
            if (row.dr_cr === "cr") {
                cr += amount;
            } else {
                dr += amount;
            }
        }
        return { dr, cr };
    }

    get total() {
        if (this.isItemMode) {
            return this.itemTotal;
        }
        const { dr, cr } = this.ledgerTotals;
        return this.state.vtype === "journal" ? dr : Math.abs(dr - cr) || dr || cr;
    }

    fmt(v, blank) {
        return fmt(v, blank);
    }
    fmtQty(v) {
        return fmtQty(v);
    }
    fmtDate(v) {
        return fmtDate(v);
    }

    isFocused(field) {
        return this.state.focus === field && !this.state.popup;
    }

    // ------------------------------------------------------------------
    // Focus handling
    // ------------------------------------------------------------------
    focusCurrent(selectAll) {
        const root = this.root();
        if (!root) {
            return;
        }
        let selector;
        if (this.state.popup) {
            selector = `[data-popup-field="${this.state.popup.focus}"]`;
        } else {
            selector = `[data-field="${this.state.focus}"]`;
        }
        const el = root.querySelector(selector);
        if (el && document.activeElement !== el) {
            el.focus();
            if (selectAll && el.select) {
                el.select();
            }
        }
    }

    setFocus(field) {
        this.state.focus = field;
        this.state.message = "";
        if (this.isPickField(field)) {
            this.openPick(field, "");
        } else {
            this.state.pick = null;
        }
    }

    moveNext() {
        const order = this.fieldOrder();
        const idx = order.indexOf(this.state.focus);
        const next = order[idx + 1];
        if (next) {
            this.setFocus(next);
        } else {
            this.state.pick = null;
            this.state.message = "Press Ctrl+A to accept this voucher.";
        }
    }

    movePrev() {
        const order = this.fieldOrder();
        const idx = order.indexOf(this.state.focus);
        if (idx > 1) {
            this.setFocus(order[idx - 1]);
        }
    }

    // Handlers read the field from the element: template variables are shared by every input.
    onInputEvent(ev) {
        this.onInput(ev.target.dataset.field, ev);
    }

    onClickEvent(ev) {
        this.onFieldClick(ev.target.dataset.field);
    }

    onFieldClick(field) {
        if (!this.state.popup) {
            this.setFocus(field);
        }
    }

    // ------------------------------------------------------------------
    // Pick lists
    // ------------------------------------------------------------------
    async openPick(field, query) {
        const kind = this.kindOf(field);
        const seq = ++this.searchSeq;
        let title = "";
        let options = [];
        const vtype = this.state.vtype;
        if (kind === "party") {
            title = "List of Ledger Accounts";
            const kindArg = this.isItemMode ? "party" : null;
            options = (await this.orm.call("tally.voucher", "search_ledgers", [query, kindArg])).map((o) => ({
                ...o,
                label: o.name,
                sub: o.group,
            }));
        } else if (kind === "godown") {
            title = "List of Godowns";
            options = (this.app.info.warehouses || [])
                .filter((w) => !query || w.name.toLowerCase().includes(query.toLowerCase()))
                .map((w) => ({ ...w, key: `wh:${w.id}`, label: w.name, sub: w.code }));
        } else if (kind === "account") {
            title = vtype === "contra" ? "List of Cash/Bank Ledgers" : "Account (Cash/Bank)";
            options = (await this.orm.call("tally.voucher", "search_ledgers", [query, "cash_bank"])).map((o) => ({
                ...o,
                label: o.name,
                sub: o.group,
            }));
        } else if (kind === "item") {
            title = "List of Stock Items";
            options = (
                await this.orm.call("tally.voucher", "search_items", [query], {
                    context: { tally_sale: vtype === "sales" },
                })
            ).map((o) => ({
                ...o,
                key: `item:${o.id}`,
                label: o.name,
                sub: `${fmtQty(o.qty_available)} ${o.uom}`,
            }));
            options.unshift({ key: "end", label: "End of List", sub: "" });
        } else if (kind === "ledger") {
            title = "List of Ledger Accounts";
            let kindArg = null;
            if (vtype === "contra") {
                kindArg = "cash_bank";
            } else if (["receipt", "payment"].includes(vtype)) {
                kindArg = "non_cash";
            } else if (this.isItemType) {
                kindArg = ["sales", "credit_note"].includes(vtype) ? null : null;
            }
            options = (await this.orm.call("tally.voucher", "search_ledgers", [query, kindArg])).map((o) => ({
                ...o,
                label: o.name,
                sub: o.group,
            }));
            options.unshift({ key: "end", label: "End of List", sub: "" });
        }
        if (seq !== this.searchSeq || this.state.focus !== field) {
            return;
        }
        let index = 0;
        if (options[0]?.key === "end" && (query || this.rowOf(field) === 0) && options.length > 1) {
            index = 1;
        }
        this.state.pick = {
            field, title, options, index, query,
            canCreate: ["party", "item", "ledger", "godown"].includes(kind),
        };
    }

    movePick(delta) {
        const pick = this.state.pick;
        if (!pick || !pick.options.length) {
            return;
        }
        pick.index = Math.max(0, Math.min(pick.options.length - 1, pick.index + delta));
    }

    onPickChoose(index) {
        if (this.state.pick) {
            this.state.pick.index = index;
            this.commitField(this.state.focus);
        }
    }

    async createMaster() {
        const kind = this.kindOf(this.state.focus);
        const field = this.state.focus;
        const models = {
            party: ["res.partner", { default_customer_rank: this.state.vtype === "sales" ? 1 : 0, default_supplier_rank: this.state.vtype === "purchase" ? 1 : 0 }],
            ledger: ["account.account", {}],
            item: ["product.product", { default_is_storable: true }],
            godown: ["stock.warehouse", {}],
        };
        const spec = models[kind];
        if (!spec) {
            return;
        }
        const typed = this.state.text[field] || "";
        const context = { ...spec[1], default_name: typed };
        await this.action.doAction(
            { type: "ir.actions.act_window", res_model: spec[0], views: [[false, "form"]], target: "new", context },
            {
                onClose: async () => {
                    if (kind === "godown") {
                        this.app.info.warehouses = await this.orm.searchRead("stock.warehouse", [], ["name", "code"]);
                    }
                    this.openPick(field, typed);
                },
            }
        );
    }

    // ------------------------------------------------------------------
    // Typing
    // ------------------------------------------------------------------
    onInput(field, ev) {
        this.state.text[field] = ev.target.value;
        if (this.isPickField(field)) {
            this.openPick(field, ev.target.value);
        }
        if (this.kindOf(field) === "drcr") {
            const v = ev.target.value.trim().toLowerCase();
            if (v.startsWith("c") || v.startsWith("d")) {
                this.state.ledgers[this.rowOf(field)].dr_cr = v.startsWith("c") ? "cr" : "dr";
                delete this.state.text[field];
                this.moveNext();
            }
        }
    }

    /** Commit what was typed in a field. Returns false if the cursor must stay. */
    async commitField(field) {
        const st = this.state;
        const kind = this.kindOf(field);
        const i = this.rowOf(field);
        const typed = field in st.text ? st.text[field] : null;
        delete st.text[field];

        if (this.isPickField(field)) {
            if (typed !== null && (!st.pick || st.pick.field !== field || st.pick.query !== typed)) {
                // The list for what was typed has not arrived yet: wait for it.
                await this.openPick(field, typed);
            }
            const pick = st.pick && st.pick.field === field ? st.pick : null;
            const option = pick ? pick.options[pick.index] : null;
            if (kind === "item" || kind === "ledger") {
                const rows = kind === "item" ? st.items : st.ledgers;
                const current = kind === "item" ? rows[i].product : rows[i].ledger;
                if ((!option || option.key === "end") && (typed === null || typed === "") && !current) {
                    // End of List: drop the empty row and go to narration.
                    if (rows.length > 1) {
                        rows.splice(i, 1);
                    }
                    this.setFocus("narration");
                    return;
                }
                if (option && option.key === "end") {
                    if (rows.length > 1 && !current) {
                        rows.splice(i, 1);
                    }
                    this.setFocus("narration");
                    return;
                }
                if (!option && current && (typed === null || typed === current.label)) {
                    this.moveNext();
                    return;
                }
                if (!option) {
                    st.message = "Choose from the list (Alt+C creates a new one).";
                    return;
                }
                if (kind === "item") {
                    rows[i].product = option;
                    if (rows[i].rate === "") {
                        rows[i].rate = ["purchase", "debit_note"].includes(st.vtype) ? option.cost || 0 : option.sale_price || 0;
                    }
                } else {
                    rows[i].ledger = option;
                    if (rows[i].amount === "" && this.isCashType && i > 0) {
                        rows[i].amount = "";
                    }
                }
                this.moveNext();
                return;
            }
            if (!option) {
                if ((kind === "party" && st.partner) || (kind === "godown" && st.warehouse) || (kind === "account" && st.cashAccount)) {
                    this.moveNext();
                    return;
                }
                st.message = "Choose from the list (Alt+C creates a new one).";
                return;
            }
            if (kind === "party") {
                st.partner = option;
            } else if (kind === "godown") {
                st.warehouse = option;
            } else if (kind === "account") {
                st.cashAccount = option;
            }
            this.moveNext();
            return;
        }

        switch (kind) {
            case "date": {
                if (typed !== null) {
                    const parsed = parseDate(typed, st.date);
                    if (!parsed) {
                        st.message = "Type a date like 24-12-2026.";
                        return;
                    }
                    st.date = parsed;
                }
                this.moveNext();
                return;
            }
            case "ref":
                if (typed !== null) {
                    st.ref = typed.trim();
                }
                this.moveNext();
                return;
            case "narration":
                if (typed !== null) {
                    st.narration = typed;
                }
                st.pick = null;
                st.message = "Press Ctrl+A to accept this voucher.";
                return;
            case "qty": {
                if (typed !== null) {
                    const qty = parseAmount(typed);
                    if (isNaN(qty) || qty < 0) {
                        st.message = "Type a quantity.";
                        return;
                    }
                    st.items[i].qty = qty;
                }
                const row = st.items[i];
                if (!(Number(row.qty) > 0)) {
                    st.message = "Quantity must be more than zero.";
                    return;
                }
                if (row.product && row.product.tracking === "serial") {
                    this.openImeiPopup(i);
                    return;
                }
                this.moveNext();
                return;
            }
            case "rate": {
                if (typed !== null) {
                    const rate = parseAmount(typed);
                    if (isNaN(rate) || rate < 0) {
                        st.message = "Type a rate.";
                        return;
                    }
                    st.items[i].rate = rate;
                }
                if (i === st.items.length - 1) {
                    st.items.push(emptyItem());
                }
                this.moveNext();
                return;
            }
            case "amount": {
                if (typed !== null) {
                    const amount = parseAmount(typed);
                    if (isNaN(amount) || amount < 0) {
                        st.message = "Type an amount.";
                        return;
                    }
                    st.ledgers[i].amount = amount;
                }
                const row = st.ledgers[i];
                if (!(Number(row.amount) > 0)) {
                    st.message = "Amount must be more than zero.";
                    return;
                }
                if (row.ledger && row.ledger.partner_id && !this.isItemType) {
                    await this.openBillsPopup(i);
                    return;
                }
                this.afterLedgerAmount(i);
                return;
            }
            case "drcr":
                this.moveNext();
                return;
        }
        this.moveNext();
    }

    afterLedgerAmount(i) {
        const st = this.state;
        if (i === st.ledgers.length - 1) {
            let side = this.defaultSide(st.vtype);
            if (st.vtype === "journal") {
                const { dr, cr } = this.ledgerTotals;
                side = dr > cr ? "cr" : "dr";
                if (Math.abs(dr - cr) < 0.005) {
                    this.setFocus("narration");
                    return;
                }
                const next = emptyLedger(side);
                next.amount = Math.abs(dr - cr);
                st.ledgers.push(next);
            } else {
                st.ledgers.push(emptyLedger(side));
            }
        }
        this.moveNext();
    }

    // ------------------------------------------------------------------
    // IMEI popup (batch / serial allocation)
    // ------------------------------------------------------------------
    openImeiPopup(i) {
        const row = this.state.items[i];
        const qty = Math.round(Number(row.qty) || 0);
        const entries = row.imeis.slice(0, qty).map((e) => ({ ...e }));
        while (entries.length < qty) {
            entries.push({ imei: "", imei2: "", ok: false, message: "" });
        }
        const dual = ["purchase"].includes(this.state.vtype) && row.product.is_handset;
        this.state.pick = null;
        this.state.popup = { kind: "imei", row: i, entries, dual, focus: "imei:0" };
    }

    async commitImei(field, value) {
        const popup = this.state.popup;
        const [part, idxText] = field.split(":");
        const idx = Number(idxText);
        const entry = popup.entries[idx];
        const row = this.state.items[popup.row];
        value = (value || "").replace(/\D/g, "");
        if (part === "imei2") {
            entry.imei2 = value;
            this.nextImeiField(idx, part);
            return;
        }
        if (!value) {
            entry.message = "Scan or type the IMEI.";
            return;
        }
        const dupe = popup.entries.some((e, j) => j !== idx && (e.imei === value || e.imei2 === value));
        if (dupe) {
            entry.message = "Already entered above.";
            return;
        }
        const purpose = { sales: "sale", purchase: "purchase", credit_note: "credit_note", debit_note: "debit_note" }[this.state.vtype];
        const res = await this.orm.call("tally.voucher", "lookup_imei", [
            value,
            row.product.id,
            this.state.warehouse ? this.state.warehouse.id : false,
            purpose,
        ]);
        entry.imei = res.imei || value;
        entry.ok = res.ok;
        entry.message = res.ok ? res.product || "" : res.message;
        if (!res.ok) {
            return;
        }
        this.nextImeiField(idx, part);
    }

    nextImeiField(idx, part) {
        const popup = this.state.popup;
        if (popup.dual && part === "imei") {
            popup.focus = `imei2:${idx}`;
            return;
        }
        if (idx + 1 < popup.entries.length) {
            popup.focus = `imei:${idx + 1}`;
            return;
        }
        this.closeImeiPopup(true);
    }

    closeImeiPopup(accept) {
        const popup = this.state.popup;
        if (accept) {
            if (popup.entries.some((e) => !e.ok)) {
                const bad = popup.entries.findIndex((e) => !e.ok);
                popup.focus = `imei:${bad}`;
                popup.entries[bad].message = popup.entries[bad].message || "Scan or type the IMEI.";
                return;
            }
            this.state.items[popup.row].imeis = popup.entries.map((e) => ({ imei: e.imei, imei2: e.imei2 || false, ok: true }));
        }
        const rowIndex = popup.row;
        this.state.popup = null;
        this.setFocus(accept ? `rate:${rowIndex}` : `qty:${rowIndex}`);
    }

    // ------------------------------------------------------------------
    // Bill-wise popup
    // ------------------------------------------------------------------
    async openBillsPopup(i) {
        const row = this.state.ledgers[i];
        const bills = await this.orm.call("tally.voucher", "open_bills", [row.ledger.partner_id, row.ledger.account_id]);
        const allocations = row.bills.length ? row.bills.map((b) => ({ ...b })) : [];
        this.state.pick = null;
        this.state.popup = {
            kind: "bills",
            row: i,
            amount: Number(row.amount),
            openBills: bills,
            allocations,
            focus: "type",
            choice: 0,
            stage: "type", // type -> bill (for agst) -> amount
            draft: null,
        };
        this.state.popup.choice = bills.length ? 0 : 1;
    }

    get billsAllocated() {
        const popup = this.state.popup;
        return popup ? popup.allocations.reduce((s, a) => s + (Number(a.amount) || 0), 0) : 0;
    }

    get billsRemaining() {
        const popup = this.state.popup;
        return popup ? Math.round((popup.amount - this.billsAllocated) * 100) / 100 : 0;
    }

    get billChoices() {
        const popup = this.state.popup;
        if (!popup) {
            return [];
        }
        if (popup.stage === "type") {
            return BILL_TYPES.map((b) => ({ key: b.key, label: b.label, sub: "" }));
        }
        if (popup.stage === "bill") {
            const used = new Set(popup.allocations.filter((a) => a.type === "agst").map((a) => a.line_id));
            return popup.openBills
                .filter((b) => !used.has(b.line_id))
                .map((b) => ({
                    key: `bill:${b.line_id}`,
                    label: `${b.name}${b.ref ? " / " + b.ref : ""}`,
                    sub: `${fmtDate(b.date)}  ${fmt(b.amount)} ${b.dr_cr === "dr" ? "Dr" : "Cr"}`,
                    bill: b,
                }));
        }
        return [];
    }

    billsKey(name, ev) {
        const popup = this.state.popup;
        const choices = this.billChoices;
        if (name === "ArrowDown" || name === "ArrowUp") {
            popup.choice = Math.max(0, Math.min(choices.length - 1, popup.choice + (name === "ArrowDown" ? 1 : -1)));
            return true;
        }
        if (name !== "Enter") {
            return false;
        }
        ev.preventDefault();
        if (popup.stage === "type") {
            const type = choices[popup.choice]?.key;
            if (!type) {
                return true;
            }
            popup.draft = { type, amount: this.billsRemaining, name: "" };
            if (type === "agst") {
                if (!popup.openBills.length) {
                    this.state.message = "This party has no open bills.";
                    return true;
                }
                popup.stage = "bill";
                popup.choice = 0;
            } else {
                popup.stage = "amount";
                popup.focus = "billamount";
            }
            return true;
        }
        if (popup.stage === "bill") {
            const choice = choices[popup.choice];
            if (!choice) {
                return true;
            }
            popup.draft.line_id = choice.bill.line_id;
            popup.draft.label = choice.label;
            popup.draft.amount = Math.min(this.billsRemaining, choice.bill.amount);
            popup.stage = "amount";
            popup.focus = "billamount";
            return true;
        }
        return false;
    }

    commitBillAmount(value) {
        const popup = this.state.popup;
        const amount = parseAmount(value === "" ? popup.draft.amount : value);
        if (isNaN(amount) || amount <= 0 || amount - this.billsRemaining > 0.005) {
            this.state.message = `Type an amount up to ${fmt(this.billsRemaining)}.`;
            return;
        }
        const label = BILL_TYPES.find((b) => b.key === popup.draft.type).label;
        popup.allocations.push({
            type: popup.draft.type,
            line_id: popup.draft.line_id || false,
            label: popup.draft.label ? `${label} ${popup.draft.label}` : label,
            amount,
        });
        popup.draft = null;
        if (this.billsRemaining <= 0.005) {
            this.closeBillsPopup(true);
            return;
        }
        popup.stage = "type";
        popup.focus = "type";
        popup.choice = 0;
    }

    closeBillsPopup(accept) {
        const popup = this.state.popup;
        const i = popup.row;
        if (accept) {
            this.state.ledgers[i].bills = popup.allocations.map((a) => ({ ...a }));
        }
        this.state.popup = null;
        if (accept) {
            this.afterLedgerAmount(i);
        } else {
            this.setFocus(`amount:${i}`);
        }
    }

    // ------------------------------------------------------------------
    // Keyboard
    // ------------------------------------------------------------------
    /** Called by the app for every key press while this screen is active. */
    onKey(name, ev) {
        const st = this.state;
        // Popups first
        if (st.popup?.kind === "confirm") {
            if (name === "Y" || name === "Enter") {
                st.popup.onYes();
            } else if (name === "N" || name === "Escape") {
                st.popup = null;
            }
            return true;
        }
        if (st.popup?.kind === "imei") {
            if (name === "Escape") {
                this.closeImeiPopup(false);
                return true;
            }
            if (name === "Ctrl+A") {
                this.closeImeiPopup(true);
                return true;
            }
            if (name === "Enter") {
                const field = st.popup.focus;
                const el = this.root().querySelector(`[data-popup-field="${field}"]`);
                this.commitImei(field, el ? el.value : "");
                return true;
            }
            return false;
        }
        if (st.popup?.kind === "bills") {
            if (name === "Escape") {
                this.closeBillsPopup(false);
                return true;
            }
            if (st.popup.stage === "amount" && name === "Enter") {
                const el = this.root().querySelector('[data-popup-field="billamount"]');
                this.commitBillAmount(el ? el.value : "");
                return true;
            }
            return this.billsKey(name, ev);
        }

        // Voucher-level keys
        if (name === "Ctrl+A") {
            this.accept();
            return true;
        }
        if (name === "Escape") {
            this.quit();
            return true;
        }
        if (name === "F2") {
            this.setFocus("date");
            return true;
        }
        if (name === "Ctrl+H" && this.isItemType) {
            st.mode = st.mode === "item" ? "accounting" : "item";
            st.message = st.mode === "item" ? "Item Invoice mode" : "Accounting Invoice mode";
            this.setFocus("party");
            return true;
        }
        if (name === "Alt+C" && this.isPickField(st.focus)) {
            this.createMaster();
            return true;
        }
        const vt = (this.app.info.voucher_types || []).find((v) => v.hotkey === name);
        if (vt) {
            this.switchType(vt.key);
            return true;
        }
        if (this.isPickField(st.focus) && (name === "ArrowDown" || name === "ArrowUp")) {
            this.movePick(name === "ArrowDown" ? 1 : -1);
            return true;
        }
        if (name === "ArrowUp") {
            this.movePrev();
            return true;
        }
        if (name === "Enter" || name === "Tab") {
            this.commitField(st.focus);
            return true;
        }
        if (name === "Backspace") {
            const el = ev.target;
            if (el && el.value === "" && !(st.focus in st.text && st.text[st.focus] !== "")) {
                this.movePrev();
                return true;
            }
        }
        return false;
    }

    switchType(vtype) {
        if (vtype === this.state.vtype) {
            return;
        }
        const st = this.state;
        const keep = { date: st.date, lastSaved: st.lastSaved };
        Object.assign(st, this.blankState(vtype, keep));
        this.props.screen.vtype = vtype;
        this.app.updateTitle();
        this.focusCurrent(true);
    }

    get isDirty() {
        const st = this.state;
        return Boolean(
            st.partner ||
                st.ref ||
                st.narration ||
                st.items.some((r) => r.product) ||
                st.ledgers.some((r) => r.ledger || r.amount)
        );
    }

    quit() {
        if (!this.isDirty) {
            this.app.back();
            return;
        }
        this.state.pick = null;
        this.state.popup = {
            kind: "confirm",
            focus: "confirm",
            text: "Quit without saving this voucher?",
            onYes: () => this.app.back(),
        };
    }

    // ------------------------------------------------------------------
    // Accept (Ctrl+A)
    // ------------------------------------------------------------------
    buildPayload() {
        const st = this.state;
        const payload = { type: st.vtype, date: st.date, ref: st.ref, narration: st.narration };
        if (this.isItemType) {
            if (!st.partner) {
                throw new Error("Choose the party.");
            }
            payload.partner_id = st.partner.partner_id;
            if (st.partner.group === "Sundry Creditors") {
                payload.party_side = "supplier";
            }
            if (st.mode === "item") {
                payload.warehouse_id = st.warehouse ? st.warehouse.id : false;
                payload.items = st.items
                    .filter((r) => r.product)
                    .map((r) => ({
                        product_id: r.product.id,
                        qty: Number(r.qty),
                        rate: Number(r.rate),
                        imeis: r.imeis.map((e) => ({ imei: e.imei, imei2: e.imei2 || false })),
                    }));
                if (!payload.items.length) {
                    throw new Error("Add at least one item.");
                }
                const missing = payload.items.find(
                    (r, idx) => st.items[idx].product.tracking === "serial" && r.imeis.length !== r.qty
                );
                if (missing) {
                    throw new Error("Scan the IMEIs for every handset.");
                }
            } else {
                payload.ledgers = st.ledgers
                    .filter((r) => r.ledger && Number(r.amount) > 0)
                    .map((r) => ({ account_id: r.ledger.account_id, amount: Number(r.amount) }));
            }
            return payload;
        }
        if (this.isCashType) {
            if (!st.cashAccount) {
                throw new Error("Choose the cash or bank account.");
            }
            payload.account_id = st.cashAccount.account_id;
        }
        payload.lines = st.ledgers
            .filter((r) => r.ledger && Number(r.amount) > 0)
            .map((r) => ({
                account_id: r.ledger.account_id,
                partner_id: r.ledger.partner_id || false,
                amount: Number(r.amount),
                dr_cr: st.vtype === "journal" ? r.dr_cr : undefined,
                bills: r.bills.map((b) => ({ type: b.type, line_id: b.line_id, amount: b.amount })),
            }));
        if (!payload.lines.length) {
            throw new Error("Add at least one ledger with an amount.");
        }
        if (st.vtype === "journal") {
            const { dr, cr } = this.ledgerTotals;
            if (Math.abs(dr - cr) > 0.005) {
                throw new Error(`Debit ${fmt(dr)} and credit ${fmt(cr)} are not equal.`);
            }
        }
        return payload;
    }

    async accept() {
        const st = this.state;
        if (st.saving) {
            return;
        }
        let payload;
        try {
            payload = this.buildPayload();
        } catch (e) {
            st.message = e.message;
            return;
        }
        st.saving = true;
        try {
            const res = await this.orm.call("tally.voucher", "post_voucher", [payload]);
            const keep = { date: st.date, cashAccount: st.cashAccount, lastSaved: res.message };
            Object.assign(st, this.blankState(st.vtype, keep));
            this.notification.add(res.message, { type: "success" });
            this.focusCurrent(true);
        } catch (e) {
            st.saving = false;
            st.message = e?.data?.message || e?.message || String(e);
        }
    }
}
