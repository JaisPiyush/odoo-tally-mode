import { Component, onMounted, onPatched, onWillStart, proxy, signal, t, useListener, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { keyName, fmtDate } from "../utils";
import { VoucherScreen } from "../voucher/voucher_screen";
import { ReportScreen } from "../reports/report_screen";
import { GatewayScreen } from "./gateway_screen";
import { MASTERS, destinations } from "./masters";
import { filterOdooDestinations } from "./odoo_apps";

let screenSeq = 0;

export class TallyApp extends Component {
    static template = "tally_mode.App";
    static components = { GatewayScreen, VoucherScreen, ReportScreen };

    props = useProps(standardActionServiceProps);
    gotoInput = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menu = useService("menu");
        this.activeScreen = null;
        this.state = proxy({
            info: null,
            stack: [{ kind: "gateway", id: ++screenSeq }],
            goto: null,
            title: "Gateway of Tally",
        });
        onWillStart(async () => {
            this.info = await this.orm.call("tally.voucher", "get_session_info", []);
            this.state.info = this.info;
        });
        useListener(window, "keydown", (ev) => this.onKeydown(ev), true);
        // The Go To / Odoo Apps input only exists after the next render, and the screen under it
        // grabs focus when it re-renders, so (re)focus it after every render while it is open.
        // Children's hooks run before the parent's, so this one wins.
        const focusGoto = () => {
            const input = this.state.goto && this.gotoInput();
            if (input && document.activeElement !== input) {
                input.focus();
            }
        };
        onMounted(focusGoto);
        onPatched(focusGoto);
    }

    get current() {
        return this.state.stack[this.state.stack.length - 1];
    }

    // ------------------------------------------------------------------
    // Screen stack (Enter goes deeper, Esc comes back)
    // ------------------------------------------------------------------
    push(screen) {
        this.activeScreen = null;
        this.state.stack.push({ ...screen, id: ++screenSeq });
        this.updateTitle();
    }

    replace(screen) {
        this.activeScreen = null;
        this.state.stack.splice(this.state.stack.length - 1, 1, { ...screen, id: ++screenSeq });
        this.updateTitle();
    }

    back() {
        if (this.state.stack.length > 1) {
            this.activeScreen = null;
            this.state.stack.pop();
            this.updateTitle();
        }
    }

    home() {
        this.activeScreen = null;
        this.state.stack.splice(1);
        this.updateTitle();
    }

    updateTitle() {
        const s = this.current;
        const titles = {
            gateway: "Gateway of Tally",
            bs: "Balance Sheet",
            pl: "Profit & Loss A/c",
            daybook: "Day Book",
            stock: "Stock Summary",
            imei: "IMEI Enquiry",
        };
        if (s.kind === "voucher") {
            const vt = (this.info.voucher_types || []).find((v) => v.key === s.vtype);
            this.state.title = `Voucher Creation: ${vt ? vt.label : s.vtype}`;
        } else {
            this.state.title = s.title || titles[s.kind] || "";
        }
    }

    openVoucher(vtype) {
        if (this.current.kind === "voucher" && this.activeScreen?.switchType) {
            this.activeScreen.switchType(vtype);
            return;
        }
        this.push({ kind: "voucher", vtype });
    }

    async openMaster(master, mode) {
        if (mode === "create") {
            await this.action.doAction(
                {
                    type: "ir.actions.act_window",
                    res_model: master.model,
                    views: [[false, "form"]],
                    target: "new",
                    context: master.context || {},
                    name: `Create ${master.label}`,
                },
                {}
            );
        } else {
            await this.action.doAction({
                type: "ir.actions.act_window",
                res_model: master.model,
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
                name: master.label,
            });
        }
    }

    async quitTally() {
        await this.action.doAction("menu");
    }

    // ------------------------------------------------------------------
    // Go To (Alt+G)
    // ------------------------------------------------------------------
    /** mode "tally": Go To (Alt+G); mode "odoo": Odoo Apps (Alt+O). */
    openGoto(mode = "tally") {
        this.state.goto = { query: "", index: 0, mode };
    }

    openOdooApps() {
        this.openGoto("odoo");
    }

    get gotoTitle() {
        return this.state.goto?.mode === "odoo" ? "Odoo Apps" : "Go To";
    }

    get gotoOptions() {
        const goto = this.state.goto;
        if (!goto || !this.info) {
            return [];
        }
        if (goto.mode === "odoo") {
            return filterOdooDestinations(this.menu, goto.query).map((d) => ({ ...d, odoo: true }));
        }
        const q = goto.query.trim().toLowerCase();
        const tally = destinations(this.info).filter((d) => !q || d.label.toLowerCase().includes(q));
        // Odoo's own apps come after Tally's screens: all apps with no query, matching menus once typing.
        const odoo = filterOdooDestinations(this.menu, goto.query).map((d) => ({
            ...d,
            label: `Odoo: ${d.label}`,
            odoo: true,
        }));
        return [...tally, ...odoo];
    }

    /** Leave Tally mode for one of Odoo's apps or menus, with Odoo's normal menu bar. */
    async openOdoo(dest) {
        await this.menu.selectMenu(dest.menu);
    }

    onGotoInput(ev) {
        this.state.goto.query = ev.target.value;
        this.state.goto.index = 0;
    }

    chooseGoto(dest) {
        this.state.goto = null;
        if (!dest) {
            return;
        }
        if (dest.odoo) {
            this.openOdoo(dest);
            return;
        }
        if (dest.master) {
            this.openMaster(dest.master, dest.mode);
            return;
        }
        if (dest.screen.kind === "gateway") {
            this.home();
        } else if (dest.screen.kind === "voucher") {
            this.openVoucher(dest.screen.vtype);
        } else {
            this.push(dest.screen);
        }
    }

    // ------------------------------------------------------------------
    // Keyboard
    // ------------------------------------------------------------------
    onKeydown(ev) {
        if (!this.info) {
            return;
        }
        // Leave Odoo dialogs (Create master popups) alone.
        if (ev.target.closest && ev.target.closest(".modal")) {
            return;
        }
        const name = keyName(ev);
        if (["Shift", "Control", "Alt", "Meta"].includes(ev.key)) {
            return;
        }
        let handled = false;
        if (this.state.goto) {
            handled = this.gotoKey(name);
        } else if (name === "Alt+G") {
            this.openGoto();
            handled = true;
        } else if (name === "Alt+O") {
            this.openOdooApps();
            handled = true;
        } else if (name === "Ctrl+Q") {
            this.quitTally();
            handled = true;
        } else if (this.activeScreen && this.activeScreen.onKey) {
            handled = this.activeScreen.onKey(name, ev);
        }
        if (!handled && this.current.kind !== "voucher") {
            const vt = (this.info.voucher_types || []).find((v) => v.hotkey === name);
            if (vt) {
                this.openVoucher(vt.key);
                handled = true;
            } else if (name === "Escape") {
                this.back();
                handled = true;
            }
        }
        // Function keys would otherwise reload the page (F5), open help (F1), search (F3)...
        if (handled || /^(Alt\+|Ctrl\+)?F\d{1,2}$/.test(name)) {
            ev.preventDefault();
            ev.stopPropagation();
        }
    }

    gotoKey(name) {
        const goto = this.state.goto;
        const options = this.gotoOptions;
        if (name === "Escape") {
            this.state.goto = null;
        } else if (name === "ArrowDown") {
            goto.index = Math.min(options.length - 1, goto.index + 1);
        } else if (name === "ArrowUp") {
            goto.index = Math.max(0, goto.index - 1);
        } else if (name === "Enter") {
            this.chooseGoto(options[goto.index]);
        } else if (name === "Alt+G" || name === "Alt+O") {
            this.openGoto(name === "Alt+O" ? "odoo" : "tally");
        } else {
            return false;
        }
        return true;
    }

    fmtDate(d) {
        return fmtDate(d);
    }

    /** Keys shown on the right-hand button bar for the current screen. */
    get buttons() {
        const kind = this.current.kind;
        const common = [
            { key: "Alt+G", label: "Go To" },
            { key: "Alt+O", label: "Odoo Apps" },
            { key: "Esc", label: "Back" },
            { key: "Ctrl+Q", label: "Quit Tally mode" },
        ];
        if (kind === "voucher") {
            const vts = (this.info?.voucher_types || []).map((v) => ({ key: v.hotkey, label: v.label }));
            return [
                { key: "F2", label: "Date" },
                ...vts,
                { key: "Ctrl+H", label: "Change Mode" },
                { key: "Alt+C", label: "Create Master" },
                { key: "Ctrl+A", label: "Accept" },
                ...common,
            ];
        }
        if (kind === "gateway") {
            return [...(this.info?.voucher_types || []).map((v) => ({ key: v.hotkey, label: v.label })), ...common];
        }
        return [
            { key: "F2", label: "Period" },
            { key: "Alt+F1", label: "Detailed" },
            { key: "Alt+E", label: "Export to Excel" },
            { key: "Enter", label: "Open" },
            ...common,
        ];
    }
}

registry.category("actions").add("tally_mode.gateway", TallyApp);
