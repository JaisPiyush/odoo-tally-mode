// Jumping from Tally mode to Odoo's normal apps and back, by keyboard.
//   node odoo_apps_jump.cjs   (server on localhost:8069, database t2, admin/admin)
const { boot, sleep } = require("./boot.cjs");

(async () => {
    const { dom, errors } = await boot("/odoo/action-tally_mode.action_tally_gateway");
    const w = dom.window, doc = w.document;
    const waitFor = async (fn, what, ms = 10000) => {
        for (let t = 0; t < ms; t += 100) { const v = fn(); if (v) return v; await sleep(100); }
        throw new Error("timeout waiting for " + what);
    };
    const $ = (sel) => doc.querySelector(sel);
    const key = async (k, mods = {}) => {
        const el = doc.activeElement || doc.body;
        el.dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...mods }));
        await sleep(300);
    };
    const type = async (text) => { const el = doc.activeElement; el.value = text; el.dispatchEvent(new w.Event("input", { bubbles: true })); await sleep(350); };
    const options = () => [...doc.querySelectorAll(".o_tally_goto .o_tally_option")].map((o) => o.textContent.trim());
    const check = (cond, msg) => { console.log(cond ? "PASS" : "FAIL", msg); if (!cond) process.exitCode = 1; };
    const inTally = () => !!$(".o_tally_gateway");
    // Odoo's normal screen, with its menu bar: returns the address it opened.
    const odooApp = () => !$(".o_tally_app") && $(".o_main_navbar") && $(".o_action_manager .o_action") && w.location.pathname;

    try {
        await waitFor(inTally, "gateway");
        check(doc.querySelector(".o_tally_buttons").textContent.includes("Odoo Apps"), "button bar shows Alt+O Odoo Apps");
        check(doc.querySelector(".o_tally_gateway").textContent.includes("Jump to Odoo Apps"), "Gateway lists J: Jump to Odoo Apps");

        // Alt+O lists the apps
        await key("o", { altKey: true, code: "KeyO" });
        await waitFor(() => $(".o_tally_goto"), "Odoo Apps popup");
        check($(".o_tally_goto .o_tally_popup_title").textContent === "Odoo Apps", "Alt+O opens Odoo Apps");
        const apps = options();
        check(["Inventory", "Sales", "Point of Sale"].every((a) => apps.includes(a)), "apps listed: " + apps.join(", "));
        check(!apps.includes("Tally"), "Tally itself is not in the list");

        // Typing searches sub-menus too
        await type("delta");
        check(options().some((o) => o === "Inventory / Stock Tally / Delta Stock"), "typing 'delta' finds Inventory / Stock Tally / Delta Stock: " + options().join(" | "));
        await key("Escape");
        check(!$(".o_tally_goto"), "Esc closes the popup");

        // Mac: Alt+O types "ø"; the physical key still counts
        await key("ø", { altKey: true, code: "KeyO" });
        check(!!$(".o_tally_goto"), "Alt+O works with a Mac keyboard's symbol");
        await key("Escape");

        // Go To also offers Odoo apps
        await key("g", { altKey: true, code: "KeyG" });
        await type("inventory");
        check(options().includes("Odoo: Inventory"), "Go To finds Odoo: Inventory");
        await key("Escape");

        // J on the Gateway, pick Sales with Enter
        await key("J");
        await waitFor(() => $(".o_tally_goto"), "popup from J");
        await type("sales");
        check(options()[0] === "Sales", "first match is Sales: " + options()[0]);
        await key("Enter");
        const brand = await waitFor(odooApp, "Odoo app after Enter");
        check(brand.startsWith("/odoo/sales"), "Enter opens Sales with Odoo's menu bar: " + brand);
        check(!!$(".o_tally_systray_button"), "the menu bar shows the Tally button");

        // Alt+Shift+T comes back
        doc.body.dispatchEvent(new w.KeyboardEvent("keydown", { key: "T", code: "KeyT", altKey: true, shiftKey: true, bubbles: true, cancelable: true }));
        await waitFor(inTally, "Gateway after Alt+Shift+T");
        check(true, "Alt+Shift+T goes back to the Gateway of Tally");

        // Deep menu straight from Tally mode, then the Tally button
        await key("o", { altKey: true, code: "KeyO" });
        await type("delta stock");
        await key("Enter");
        const brand2 = await waitFor(odooApp, "Inventory after Delta Stock");
        await sleep(800);
        const shown = ($(".o_control_panel")?.textContent || $(".o_action_manager").textContent).replace(/\s+/g, " ");
        check(!!$(".o_main_navbar") && /Delta Stock/.test(shown), "Delta Stock opens with Odoo's menu bar: " + brand2 + " " + shown.slice(0, 80));
        $(".o_tally_systray_button").click();
        await waitFor(inTally, "Gateway after clicking Tally");
        check(true, "the Tally button goes back to the Gateway");
    } catch (e) {
        console.log("FAIL", e.message);
        process.exitCode = 1;
    }
    const real = errors.filter((e) => !/ResizeObserver|Could not parse|non-secure context/.test(e));
    check(real.length === 0, "no browser errors" + (real.length ? ": " + real.slice(0, 3).join("\n---\n") : ""));
    dom.window.close();
    process.exit();
})();
