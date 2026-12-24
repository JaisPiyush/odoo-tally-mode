// Opens the Stock Tally screens (Delta Stock, Stock Adjustment Record, Pending Adjustments,
// the Resolve popup) in Odoo's real web client and checks they render and work.
// Needs a running server on localhost:8069 with database t2 (admin/admin), tally_store installed.
const { boot, sleep } = require("./boot.cjs");
const BASE = "http://127.0.0.1:8069";

let cookie = "";
async function rpc(model, method, args, kwargs = {}) {
    if (!cookie) {
        const r = await fetch(BASE + "/web/session/authenticate", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", params: { db: "t2", login: "admin", password: "admin" } }),
        });
        cookie = r.headers.get("set-cookie").split(";")[0];
    }
    const r = await fetch(BASE + "/web/dataset/call_kw", {
        method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie },
        body: JSON.stringify({ jsonrpc: "2.0", params: { model, method, args, kwargs } }),
    });
    const j = await r.json();
    if (j.error) throw new Error(model + "." + method + ": " + JSON.stringify(j.error.data && j.error.data.message || j.error));
    return j.result;
}

let failures = 0;
function check(label, ok, extra = "") {
    console.log((ok ? "ok   " : "FAIL ") + label + (extra ? "  " + extra : ""));
    if (!ok) failures++;
}

async function waitFor(doc, selector, tries = 40) {
    for (let i = 0; i < tries; i++) {
        const el = doc.querySelector(selector);
        if (el) return el;
        await sleep(250);
    }
    return null;
}

const NOISE = /non-secure context|scrollTo is not a function/;
async function page(path, selector) {
    const { dom, errors: raw } = await boot(path);
    const errors = { get length() { return raw.filter((e) => !NOISE.test(e)).length; },
                     get 0() { return raw.filter((e) => !NOISE.test(e))[0]; } };
    const el = await waitFor(dom.window.document, selector);
    await sleep(500);
    return { dom, doc: dom.window.document, el, errors };
}

(async () => {
    // Data: an accessory with stock in the main godown, counted one short.
    const wh = (await rpc("stock.warehouse", "search_read", [[]], { fields: ["id", "lot_stock_id"], limit: 1 }))[0];
    const product = await rpc("product.product", "create", [{ name: "UI Charger " + Date.now(), is_storable: true, type: "consu" }]);
    const quant = await rpc("stock.quant", "create", [{ product_id: product, location_id: wh.lot_stock_id[0], inventory_quantity: 5 }],
        { context: { inventory_mode: true } });
    await rpc("stock.quant", "action_apply_inventory", [[quant]]);
    const today = new Date().toISOString().slice(0, 10);
    const report = await rpc("stock.delta.report", "create", [{ date_from: today, date_to: today }]);
    const count = await rpc("stock.count", "create", [{ warehouse_id: wh.id }]);
    await rpc("stock.count.line", "create", [{ count_id: count, product_id: product, counted_qty: 4 }]);

    // 1. Delta Stock report form
    let p = await page(`/odoo/action-stock_delta.action_stock_delta_report/${report}`, ".o_form_view .o_field_one2many tbody tr.o_data_row");
    let text = p.doc.querySelector(".o_form_view") && p.doc.querySelector(".o_form_view").textContent || "";
    check("delta report form shows the item", text.includes("UI Charger"));
    // Odoo folds extra header buttons into a "more" menu when space is short
    const more = p.doc.querySelector(".o_statusbar_buttons .dropdown-toggle, .o_statusbar_buttons button.o-dropdown");
    if (more) { more.click(); await sleep(800); }
    const labels = [...p.doc.querySelectorAll(".o_statusbar_buttons button, .o-dropdown--menu button, .o-dropdown--menu .dropdown-item")]
        .map((b) => b.textContent.trim()).filter(Boolean);
    check("delta report form has its buttons", ["Refresh", "Open as List", "Export to Excel", "New Stock Adjustment Record"].every((b) => labels.includes(b)), labels.join(" | "));
    check("no client errors (report form)", !p.errors.length, p.errors[0] || "");
    p.dom.window.close();

    // 2. Lines as a list with search panel and group by
    p = await page(`/odoo/action-stock_delta.action_stock_delta_report_line?active_id=${report}`, ".o_list_view");
    text = p.doc.body.textContent;
    check("delta lines list renders", !!p.el && text.includes("Adjusted Closing"));
    check("no client errors (lines list)", !p.errors.length, p.errors[0] || "");
    p.dom.window.close();

    // 3. Stock Adjustment Record form, draft, with the computer stock shown
    p = await page(`/odoo/action-stock_delta.action_stock_count/${count}`, ".o_form_view .o_field_one2many tbody tr.o_data_row");
    text = p.doc.querySelector(".o_form_view").textContent;
    check("count form shows computer 5, actual 4, difference -1", /5\.00/.test(text) && /4\.00/.test(text) && /-1\.00/.test(text));
    const confirmBtn = [...p.doc.querySelectorAll(".o_form_view button")].find((b) => b.textContent.includes("Confirm Differences"));
    check("count form has Confirm Differences", !!confirmBtn);
    check("no client errors (count form)", !p.errors.length, p.errors[0] || "");
    p.dom.window.close();

    await rpc("stock.count", "action_confirm", [[count]]);
    const pending = await rpc("stock.count.pending", "search_read", [[["count_id", "=", count]]], { fields: ["id", "state", "difference"] });
    check("one pending item of -1", pending.length === 1 && pending[0].difference === -1);

    // 4. Pending list, then the pending form and its Resolve popup
    p = await page(`/odoo/action-stock_delta.action_stock_count_pending`, ".o_list_view tbody tr.o_data_row");
    check("pending list renders with the open item", !!p.el && p.doc.body.textContent.includes("UI Charger"));
    check("no client errors (pending list)", !p.errors.length, p.errors[0] || "");
    p.dom.window.close();

    p = await page(`/odoo/action-stock_delta.action_stock_count_pending/${pending[0].id}`, ".o_form_view");
    const resolve = [...p.doc.querySelectorAll(".o_form_view .o_statusbar_buttons button")].find((b) => b.textContent.includes("Resolve"));
    check("pending form has Resolve", !!resolve);
    resolve && resolve.click();
    const dialog = await waitFor(p.doc, ".modal .o_form_view");
    check("Resolve popup opens", !!dialog);
    if (dialog) {
        const found = [...p.doc.querySelectorAll(".modal .o_radio_item")].find((r) => r.textContent.includes("Found"));
        const radio = found && found.querySelector("input");
        check("Found is preselected for a shortage", !!(radio && radio.checked));
        const apply = [...p.doc.querySelectorAll(".modal footer button, .modal .modal-footer button")].find((b) => b.textContent.trim() === "Resolve");
        apply && apply.click();
        await sleep(2500);
    }
    check("no client errors (resolve)", !p.errors.length, p.errors[0] || "");
    p.dom.window.close();
    const after = await rpc("stock.count.pending", "read", [[pending[0].id], ["state"]]);
    check("item resolved from the popup", after[0].state === "closed", after[0].state);

    console.log(failures ? `${failures} check(s) failed` : "all checks passed");
    process.exit(failures ? 1 : 0);
})().catch((e) => { console.log("ERROR", e.stack || e); process.exit(1); });
