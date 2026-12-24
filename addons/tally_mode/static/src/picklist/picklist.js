import { Component, onPatched, signal, t, useProps } from "@odoo/owl";

/** Tally's "List of ..." panel on the right of the screen. Display only: the screen drives it. */
export class PickList extends Component {
    static template = "tally_mode.PickList";
    props = useProps({
        title: t.string(),
        options: t.array(),
        index: t.number(),
        canCreate: t.boolean().optional(false),
        onChoose: t.function().optional(() => () => {}),
    });
    list = signal.ref();

    setup() {
        onPatched(() => this.scrollToActive());
    }

    scrollToActive() {
        const list = this.list();
        const active = list && list.querySelector(".o_tally_active");
        if (active && active.scrollIntoView) {
            active.scrollIntoView({ block: "nearest" });
        }
    }
}
