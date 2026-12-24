import { Component, onMounted, onPatched, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { download } from "@web/core/network/download";
import { fmt, fmtDate, fmtDrCr, fmtQty, parseDate } from "../utils";

/**
 * Every Tally-mode report: Up/Down to move, Enter to drill down, Esc to come back,
 * F2 to change the period, Alt+F1 for the detailed view, Alt+E to export to Excel.
 */
export class ReportScreen extends Component {
    static template = "tally_mode.ReportScreen";
    props = useProps({ app: t.object(), screen: t.object() });
    root = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.app = this.props.app;
        this.app.activeScreen = this;
        const screen = this.props.screen;
        const info = this.app.info;
        const periodFromFy = ["tree", "pl", "ledger"].includes(screen.kind);
        this.state = proxy({
            data: null,
            index: screen.index || 0,
            detailed: screen.detailed || false,
            from: screen.from || (periodFromFy ? info.fy_start : info.today),
            to: screen.to || info.today,
            period: null, // the F2 popup
            imeiQuery: screen.imei || "",
            error: "",
            loading: false,
        });
        onWillStart(() => this.load());
        onMounted(() => this.focus());
        onPatched(() => this.focus());
    }

    focus() {
        const root = this.root();
        if (!root) {
            return;
        }
        const target = this.state.period
            ? root.querySelector(`[data-period-field='${this.state.period.focus}']`)
            : root.querySelector("[data-autofocus]") || root;
        if (target && document.activeElement !== target && !root.contains(document.activeElement)) {
            target.focus();
        }
        const active = root.querySelector(".o_tally_active");
        if (active && active.scrollIntoView) {
            active.scrollIntoView({ block: "nearest" });
        }
    }

    get kind() {
        return this.props.screen.kind;
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    reportCall() {
        const s = this.props.screen;
        const st = this.state;
        switch (s.kind) {
            case "tree":
                return ["tree", { node: s.node || null, date_from: st.from, date_to: st.to }];
            case "bs":
                return ["balance_sheet", { date_to: st.to }];
            case "pl":
                return ["profit_loss", { date_from: st.from, date_to: st.to }];
            case "ledger":
                return ["ledger", { account_id: s.account_id, partner_id: s.partner_id, date_from: st.from, date_to: st.to }];
            case "daybook":
                return ["day_book", { date_from: st.from, date_to: st.to }];
            case "outstanding":
                return ["outstanding", { kind: s.outKind, date_to: st.to }];
            case "stock":
                return ["stock_summary", { warehouse_id: s.warehouse_id || null, date_to: st.to }];
            case "stockitem":
                return ["stock_item", { product_id: s.product_id, warehouse_id: s.warehouse_id || null }];
            case "voucherview":
                return ["voucher_detail", { move_id: s.move_id }];
            case "imei":
                return st.imeiQuery ? ["imei_enquiry", { imei: st.imeiQuery }] : null;
        }
        return null;
    }

    async load() {
        const call = this.reportCall();
        if (!call) {
            this.state.data = null;
            return;
        }
        const [method, kwargs] = call;
        this.state.loading = true;
        this.state.error = "";
        try {
            const data = await this.orm.call("tally.report", method, [], kwargs);
            if (data.goto) {
                // A ledger with no sub-ledgers opens straight on its vouchers.
                this.app.replace({ kind: "ledger", account_id: data.goto.account_id, title: data.title });
                return;
            }
            this.state.data = data;
            if (this.state.index >= this.rows.length) {
                this.state.index = Math.max(0, this.rows.length - 1);
            }
            if (data.title && !["voucherview"].includes(this.kind)) {
                this.props.screen.title = data.title;
                this.app.updateTitle();
            }
        } catch (e) {
            this.state.error = e?.data?.message || e?.message || String(e);
        } finally {
            this.state.loading = false;
        }
    }

    // ------------------------------------------------------------------
    // Rows the cursor moves over
    // ------------------------------------------------------------------
    get rows() {
        const d = this.state.data;
        if (!d) {
            return [];
        }
        switch (this.kind) {
            case "bs":
                return [...d.liabilities, ...d.assets];
            case "pl":
                return [...d.expenses, ...d.incomes];
            case "imei":
                return d.history || [];
            case "voucherview":
                return d.lines || [];
            default:
                return d.rows || [];
        }
    }

    isActive(row) {
        return this.rows[this.state.index] === row;
    }

    isActiveIn(list, i, offset = 0) {
        return this.state.index === i + offset;
    }

    choose(row) {
        const i = this.rows.indexOf(row);
        if (i >= 0) {
            this.state.index = i;
            this.drill();
        }
    }

    // ------------------------------------------------------------------
    // Drill-down
    // ------------------------------------------------------------------
    drill() {
        const row = this.rows[this.state.index];
        if (!row) {
            return;
        }
        const st = this.state;
        const period = { from: st.from, to: st.to };
        this.props.screen.index = st.index;
        switch (this.kind) {
            case "tree":
            case "bs":
            case "pl": {
                if (row.kind === "pl") {
                    this.app.push({ kind: "pl", to: st.to });
                } else if (row.node && row.node.startsWith("grp:")) {
                    this.app.push({ kind: "tree", node: row.node, title: row.label, ...(this.kind === "bs" ? { to: st.to } : period) });
                } else if (row.node && row.node.startsWith("acc:")) {
                    if (row.drill === "ledger") {
                        this.app.push({ kind: "ledger", account_id: row.account_id, title: row.label, ...period });
                    } else {
                        this.app.push({ kind: "tree", node: row.node, title: row.label, ...period });
                    }
                } else if (row.node && row.node.startsWith("ledger:")) {
                    this.app.push({
                        kind: "ledger",
                        account_id: row.account_id,
                        partner_id: row.partner_id || false,
                        title: row.label,
                        ...period,
                    });
                }
                return;
            }
            case "ledger":
            case "daybook":
            case "outstanding":
                if (row.move_id) {
                    this.app.push({ kind: "voucherview", move_id: row.move_id, title: row.number });
                }
                return;
            case "stock":
                if (row.product_id) {
                    this.app.push({ kind: "stockitem", product_id: row.product_id, warehouse_id: this.props.screen.warehouse_id, title: row.label });
                }
                return;
            case "stockitem":
                if (row.imei) {
                    this.app.push({ kind: "imei", imei: row.imei });
                }
                return;
            case "imei":
                if (row.invoice_id) {
                    this.app.push({ kind: "voucherview", move_id: row.invoice_id, title: row.invoice });
                }
                return;
            case "voucherview":
                this.alterVoucher();
                return;
        }
    }

    /** Alter opens the voucher in Odoo's own form: reset to draft, edit, post (the lock still applies). */
    async alterVoucher() {
        const d = this.state.data;
        if (!d || !d.move_id) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: d.move_id,
            views: [[false, "form"]],
            target: "current",
            name: d.number,
        });
    }

    // ------------------------------------------------------------------
    // Period (F2)
    // ------------------------------------------------------------------
    get showsFrom() {
        return ["tree", "pl", "ledger", "daybook"].includes(this.kind);
    }

    openPeriod() {
        if (["stockitem", "voucherview", "imei"].includes(this.kind)) {
            return;
        }
        this.state.period = { from: fmtDate(this.state.from), to: fmtDate(this.state.to), focus: this.showsFrom ? "from" : "to" };
    }

    async applyPeriod() {
        const root = this.root();
        const fromText = root.querySelector("[data-period-field='from']")?.value;
        const toText = root.querySelector("[data-period-field='to']")?.value;
        const to = parseDate(toText, this.state.to);
        const from = this.showsFrom ? parseDate(fromText, this.state.from) : this.state.from;
        if (!to || !from || from > to) {
            this.state.error = "Type a valid period, like 1-4-2026 to 31-3-2027.";
            return;
        }
        this.state.from = from;
        this.state.to = to;
        this.props.screen.from = from;
        this.props.screen.to = to;
        this.state.period = null;
        await this.load();
    }

    // ------------------------------------------------------------------
    // Excel export (Alt+E)
    // ------------------------------------------------------------------
    async exportExcel() {
        const call = this.reportCall();
        if (!call || this.kind === "imei" || this.kind === "voucherview") {
            this.state.error = "This screen has nothing to export.";
            return;
        }
        const [method, kwargs] = call;
        try {
            await download({
                url: "/tally_mode/export/xlsx",
                data: { report: method, params: JSON.stringify(kwargs) },
            });
        } catch (e) {
            this.state.error = e?.data?.message || e?.message || String(e);
        }
    }

    // ------------------------------------------------------------------
    // IMEI Enquiry
    // ------------------------------------------------------------------
    async searchImei() {
        const el = this.root().querySelector("[data-imei-input]");
        this.state.imeiQuery = (el?.value || "").trim();
        this.props.screen.imei = this.state.imeiQuery;
        this.state.index = 0;
        await this.load();
    }

    // ------------------------------------------------------------------
    // Keyboard
    // ------------------------------------------------------------------
    onKey(name, ev) {
        const st = this.state;
        if (st.period) {
            if (name === "Escape") {
                st.period = null;
                return true;
            }
            if (name === "Enter") {
                if (st.period.focus === "from") {
                    st.period.focus = "to";
                    this.root().querySelector("[data-period-field='to']")?.focus();
                } else {
                    this.applyPeriod();
                }
                return true;
            }
            return false;
        }
        if (this.kind === "imei" && name === "Enter" && ev.target.matches && ev.target.matches("[data-imei-input]")) {
            this.searchImei();
            return true;
        }
        const rows = this.rows;
        switch (name) {
            case "ArrowDown":
                st.index = Math.min(rows.length - 1, st.index + 1);
                return true;
            case "ArrowUp":
                st.index = Math.max(0, st.index - 1);
                return true;
            case "PageDown":
                st.index = Math.min(rows.length - 1, st.index + 15);
                return true;
            case "PageUp":
                st.index = Math.max(0, st.index - 15);
                return true;
            case "Home":
                st.index = 0;
                return true;
            case "End":
                st.index = Math.max(0, rows.length - 1);
                return true;
            case "Enter":
                this.drill();
                return true;
            case "F2":
            case "Alt+F2":
                this.openPeriod();
                return true;
            case "Alt+F1":
                st.detailed = !st.detailed;
                this.props.screen.detailed = st.detailed;
                return true;
            case "Alt+E":
                this.exportExcel();
                return true;
            case "Alt+A":
            case "Ctrl+Enter":
                if (this.kind === "voucherview") {
                    this.alterVoucher();
                    return true;
                }
                return false;
            case "Escape":
                this.app.back();
                return true;
        }
        return false;
    }

    // template helpers
    fmt(v, blank) {
        return fmt(v, blank);
    }
    fmtDrCr(v) {
        return fmtDrCr(v);
    }
    fmtQty(v) {
        return fmtQty(v);
    }
    fmtDate(v) {
        return fmtDate(v);
    }
    get netProfit() {
        return this.state.data ? this.state.data.net_profit : 0;
    }
}
