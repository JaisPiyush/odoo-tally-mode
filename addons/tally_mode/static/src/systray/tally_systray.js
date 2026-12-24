import { Component, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

/**
 * "Tally" button in Odoo's own menu bar, shown to Tally-mode users. Click it or press
 * Alt+Shift+T (Ctrl+Shift+T on a Mac) on any Odoo screen to go back to the Gateway of Tally.
 */
export class TallySystray extends Component {
    static template = "tally_mode.Systray";

    setup() {
        this.action = useService("action");
        this.visible = false;
        onWillStart(async () => {
            this.visible = await user.hasGroup("tally_mode.group_tally_user");
        });
        // Works on any Odoo screen, also when the menu bar is folded away on a small screen.
        useHotkey(
            "alt+shift+t",
            () => {
                if (this.visible) {
                    this.openTally();
                }
            },
            { global: true }
        );
    }

    async openTally() {
        await this.action.doAction("tally_mode.action_tally_gateway", { clearBreadcrumbs: true });
    }
}

registry.category("systray").add("tally_mode.systray", { Component: TallySystray }, { sequence: 50 });
