import { Component, proxy, t, useProps } from "@odoo/owl";
import { MASTERS } from "./masters";

/**
 * Gateway of Tally: single-letter menus, Up/Down and Enter, Esc to step out of a sub-menu.
 */
export class GatewayScreen extends Component {
    static template = "tally_mode.GatewayScreen";
    props = useProps({ app: t.object(), screen: t.object() });

    setup() {
        this.app = this.props.app;
        this.app.activeScreen = this;
        this.state = proxy({ menu: "main", index: 0 });
    }

    get menus() {
        const app = this.app;
        return {
            main: {
                title: "Gateway of Tally",
                sections: [
                    {
                        title: "Masters",
                        items: [
                            { letter: "C", label: "Create", run: () => this.openMenu("create") },
                            { letter: "A", label: "Alter", run: () => this.openMenu("alter") },
                        ],
                    },
                    {
                        title: "Transactions",
                        items: [
                            { letter: "V", label: "Vouchers", run: () => app.openVoucher("sales") },
                            { letter: "D", label: "Day Book", run: () => app.push({ kind: "daybook" }) },
                        ],
                    },
                    {
                        title: "Reports",
                        items: [
                            { letter: "B", label: "Balance Sheet", run: () => app.push({ kind: "bs" }) },
                            { letter: "P", label: "Profit & Loss A/c", run: () => app.push({ kind: "pl" }) },
                            { letter: "T", label: "Trial Balance", run: () => app.push({ kind: "tree", node: "" }) },
                            { letter: "S", label: "Stock Summary", run: () => app.push({ kind: "stock" }) },
                            { letter: "O", label: "Outstandings", run: () => this.openMenu("outstanding") },
                            { letter: "I", label: "IMEI Enquiry", run: () => app.push({ kind: "imei" }) },
                        ],
                    },
                    {
                        title: "",
                        items: [
                            { letter: "J", label: "Jump to Odoo Apps", run: () => app.openOdooApps() },
                            { letter: "Q", label: "Quit", run: () => app.quitTally() },
                        ],
                    },
                ],
            },
            create: {
                title: "Create",
                sections: [
                    {
                        title: "Masters",
                        items: MASTERS.filter((m) => !m.alterOnly).map((m) => ({
                            letter: m.letter,
                            label: m.label,
                            run: () => app.openMaster(m, "create"),
                        })),
                    },
                ],
            },
            alter: {
                title: "Alter",
                sections: [
                    {
                        title: "Masters",
                        items: MASTERS.map((m) => ({
                            letter: m.letter,
                            label: m.label,
                            run: () => app.openMaster(m, "alter"),
                        })),
                    },
                ],
            },
            outstanding: {
                title: "Outstandings",
                sections: [
                    {
                        title: "",
                        items: [
                            { letter: "R", label: "Receivables", run: () => app.push({ kind: "outstanding", outKind: "receivable" }) },
                            { letter: "P", label: "Payables", run: () => app.push({ kind: "outstanding", outKind: "payable" }) },
                        ],
                    },
                ],
            },
        };
    }

    get menu() {
        return this.menus[this.state.menu];
    }

    get flatItems() {
        return this.menu.sections.flatMap((s) => s.items);
    }

    openMenu(name) {
        this.state.menu = name;
        this.state.index = 0;
    }

    isActive(item) {
        return this.flatItems[this.state.index]?.label === item.label;
    }

    run(item) {
        item.run();
    }

    onKey(name) {
        const items = this.flatItems;
        if (name === "ArrowDown") {
            this.state.index = (this.state.index + 1) % items.length;
            return true;
        }
        if (name === "ArrowUp") {
            this.state.index = (this.state.index - 1 + items.length) % items.length;
            return true;
        }
        if (name === "Enter") {
            this.run(items[this.state.index]);
            return true;
        }
        if (name === "Escape") {
            if (this.state.menu !== "main") {
                this.openMenu("main");
                return true;
            }
            return true; // Esc on the Gateway does nothing (Ctrl+Q quits), as in Tally
        }
        const item = name.length === 1 ? items.find((i) => i.letter === name) : null;
        if (item) {
            this.state.index = items.indexOf(item);
            this.run(item);
            return true;
        }
        return false;
    }
}
