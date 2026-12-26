import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class JtcStoreHome extends Component {
    static template = "jtc_store.Home";
    props = useProps(standardActionServiceProps);
}

registry.category("actions").add("jtc_store.home", JtcStoreHome);
