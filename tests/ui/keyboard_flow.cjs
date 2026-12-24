const { boot, sleep } = require("./boot.cjs");
const BASE = "http://127.0.0.1:8069";

let cookie = "";
async function rpc(model, method, args, kwargs = {}) {
    if (!cookie) {
        const r = await fetch(BASE + "/web/session/authenticate", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", params: { db: "t2", login: "admin", password: "admin" } }) });
        cookie = r.headers.get("set-cookie").split(";")[0];
    }
    const r = await fetch(BASE + "/web/dataset/call_kw", { method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie },
        body: JSON.stringify({ jsonrpc: "2.0", params: { model, method, args, kwargs } }) });
    const j = await r.json();
    if (j.error) throw new Error(JSON.stringify(j.error.data.message));
    return j.result;
}

function luhn(body) {
    let total = 0;
    [...body].reverse().forEach((c, i) => { let d = +c; if (i % 2 === 0) { d *= 2; if (d > 9) d -= 9; } total += d; });
    return body + ((10 - (total % 10)) % 10);
}

(async () => {
    const stamp = String(Date.now()).slice(-8);
    const imeis = [1, 2, 3, 4].map((i) => luhn(`35${stamp}${String(i).padStart(4, "0")}`));
    const [categ] = await rpc("product.category", "create", [[{ name: `Brand ${stamp}`, imei_tracking: true }]]);
    await rpc("product.product", "create", [[{ name: `Phone ${stamp}`, type: "consu", categ_id: categ, list_price: 15000, standard_price: 13000, warranty_months: 12 }]]);
    await rpc("res.partner", "create", [[{ name: `Distributor ${stamp}`, supplier_rank: 1 }, { name: `Retailer ${stamp}`, customer_rank: 1 }]]);

    const { dom, errors } = await boot("/odoo/action-tally_mode.action_tally_gateway");
    const w = dom.window, doc = w.document;
    const waitFor = async (sel, ms = 8000) => { for (let t = 0; t < ms; t += 100) { const el = doc.querySelector(sel); if (el) return el; await sleep(100); } throw new Error("timeout waiting for " + sel + "\n" + doc.querySelector(".o_tally_app")?.textContent.slice(0, 600)); };
    const key = async (k, mods = {}) => { const el = doc.activeElement || doc.body; el.dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...mods })); await sleep(250); };
    const type = async (text) => { const el = doc.activeElement; el.value = text; el.dispatchEvent(new w.Event("input", { bubbles: true })); await sleep(350); };
    const screenText = () => doc.querySelector(".o_tally_screen").textContent.replace(/\s+/g, " ");
    const log = (...a) => console.log(...a);
    const dump = (label) => log("DUMP", label, "focus=", doc.activeElement?.dataset?.field || doc.activeElement?.tagName,
        JSON.stringify([...doc.querySelectorAll("[data-field]")].map((i) => [i.dataset.field, i.value])),
        "pick:", [...doc.querySelectorAll(".o_tally_side .o_tally_option")].slice(0, 4).map((o) => o.textContent).join(" | "),
        "msg:", doc.querySelector(".o_tally_message")?.textContent || "");
    const check = (cond, msg) => { log(cond ? "PASS" : "FAIL", msg); if (!cond) process.exitCode = 1; };

    await waitFor(".o_tally_gateway");
    check(true, "Gateway opens");

    // Trial balance
    await key("T");
    await waitFor(".o_tally_report_table");
    check(screenText().includes("Grand Total"), "T opens Trial Balance");
    await key("Escape");
    await waitFor(".o_tally_gateway");
    check(true, "Esc goes back to Gateway");

    // Purchase (F9) with 2 IMEIs
    await key("F9");
    await waitFor(".o_tally_voucher");
    check(doc.querySelector(".o_tally_vtype_name").textContent === "Purchase", "F9 opens Purchase voucher");
    await type("DIST-INV-77"); await key("Enter");
    dump("before party");
    await type(`Distributor ${stamp}`); await sleep(400); dump("typed party"); await key("Enter"); dump("after party");
    check(doc.activeElement.dataset.field && doc.activeElement.dataset.field.startsWith("item"), "after party, cursor goes to the item (single godown)");
    await type(`Phone ${stamp}`); await sleep(400); dump("typed item"); await key("Enter"); dump("after item");
    await type("2"); dump("typed qty"); await key("Enter"); dump("after qty");
    await waitFor(".o_tally_popup");
    check(screenText().includes("IMEI allocation"), "IMEI popup opens after quantity");
    await type(imeis[0]); await key("Enter"); await sleep(300);
    await type(imeis[1]); await key("Enter"); await sleep(300); // IMEI 2 of first phone
    await type(imeis[2]); await key("Enter"); await sleep(300);
    await key("Enter"); await sleep(300); // no IMEI 2 for second phone
    check(!doc.querySelector(".o_tally_popup"), "IMEI popup closes when all are scanned");
    check(doc.activeElement.dataset.field === "rate:0", "cursor on rate");
    await type("13000"); await key("Enter");
    await sleep(400); await key("Enter"); // End of List on the new row
    check(doc.activeElement.dataset.field === "narration", "End of List goes to narration");
    await type("December stock"); await key("Enter");
    await key("A", { ctrlKey: true }); await sleep(1500);
    check(screenText().includes("saved"), "Ctrl+A saves the purchase: " + (doc.querySelector(".o_tally_saved, .o_tally_message")?.textContent || ""));

    // Sales (F8) of one handset
    await key("F8"); await sleep(400);
    check(doc.querySelector(".o_tally_vtype_name").textContent === "Sales", "F8 switches to Sales");
    await key("Enter");
    await type(`Retailer ${stamp}`); await sleep(400); await key("Enter");
    await type(`Phone ${stamp}`); await sleep(400); await key("Enter");
    await type("1"); await key("Enter");
    await waitFor(".o_tally_popup");
    await type(imeis[1]); await key("Enter"); await sleep(500); // scanning IMEI 2 finds the phone
    check(!doc.querySelector(".o_tally_popup"), "sale finds the handset by its IMEI 2");
    await type("15000"); await key("Enter"); await sleep(300);
    await key("Enter"); await key("Enter");
    await key("A", { ctrlKey: true }); await sleep(2000);
    const saleMsg = doc.querySelector(".o_tally_saved, .o_tally_message")?.textContent || "";
    check(saleMsg.includes("saved"), "Ctrl+A saves the sale: " + saleMsg);

    // Receipt (F6) against the invoice
    await key("F6"); await sleep(500);
    await key("Enter"); // ref
    await key("Enter"); // account (cash/bank default)
    await type(`Retailer ${stamp}`); await sleep(500); await key("Enter");
    await type("10000"); await key("Enter"); await sleep(700);
    check(screenText().includes("Bill-wise Details"), "party amount opens the bill-wise popup");
    await key("Enter"); await sleep(200); // Agst Ref
    await key("Enter"); await sleep(200); // first bill
    await key("Enter"); await sleep(300); // amount
    check(!doc.querySelector(".o_tally_popup"), "bill-wise popup closes when allocated");
    await key("Enter"); await sleep(300); // End of List
    await key("A", { ctrlKey: true }); await sleep(1500);
    const rcptMsg = doc.querySelector(".o_tally_saved, .o_tally_message")?.textContent || "";
    check(rcptMsg.includes("saved"), "Ctrl+A saves the receipt: " + rcptMsg);

    // Journal (F7): Dr expense, Cr cash, Dr/Cr typed as d / c
    await key("F7"); await sleep(500);
    await key("Enter"); // ref
    await type("d"); await sleep(300); // Dr
    await type("Expenses"); await sleep(500); await key("Enter");
    await type("250"); await key("Enter"); await sleep(400);
    dump("journal second row");
    await key("Enter"); await sleep(200); // Dr/Cr of 2nd row already Cr
    await type("Cash"); await sleep(500); await key("Enter");
    await key("Enter"); await sleep(300); // amount prefilled 250
    await key("A", { ctrlKey: true }); await sleep(1500);
    const jvMsg = doc.querySelector(".o_tally_saved, .o_tally_message")?.textContent || "";
    check(jvMsg.includes("saved"), "Ctrl+A saves the journal: " + jvMsg);

    // Credit Note (Alt+F6): the retailer returns the phone
    await key("F6", { altKey: true }); await sleep(500);
    check(doc.querySelector(".o_tally_vtype_name").textContent === "Credit Note", "Alt+F6 opens Credit Note");
    await key("Enter");
    await type(`Retailer ${stamp}`); await sleep(500); await key("Enter");
    await type(`Phone ${stamp}`); await sleep(500); await key("Enter");
    await type("1"); await key("Enter");
    await waitFor(".o_tally_popup");
    await type(imeis[0]); await key("Enter"); await sleep(600);
    check(!doc.querySelector(".o_tally_popup"), "credit note accepts the sold IMEI");
    await type("15000"); await key("Enter"); await sleep(300);
    await key("Enter"); await key("Enter");
    await key("A", { ctrlKey: true }); await sleep(2000);
    const cnMsg = doc.querySelector(".o_tally_saved, .o_tally_message")?.textContent || "";
    check(cnMsg.includes("saved"), "Ctrl+A saves the credit note: " + cnMsg);

    // Esc with nothing typed leaves the voucher screen
    // Esc to Gateway, Day Book
    await key("Escape"); await sleep(300);
    await waitFor(".o_tally_gateway");
    await key("D"); await waitFor(".o_tally_report_table"); await sleep(500);
    const day = screenText();
    check(["Purchase", "Sales", "Receipt", "Journal", "Credit Note"].every((t) => day.includes(t)), "Day Book lists all five vouchers");
    await key("Enter"); await sleep(800);
    check(screenText().includes("alter this voucher"), "Enter on a Day Book row opens the voucher");
    await key("Escape"); await key("Escape"); await sleep(300);

    // Balance Sheet drill
    await key("B"); await waitFor(".o_tally_two_sides"); await sleep(500);
    check(screenText().includes("Current Assets"), "Balance Sheet shows Current Assets");
    await key("Escape"); await sleep(300);
    await key("P"); await waitFor(".o_tally_two_sides"); await sleep(500);
    check(screenText().includes("Sales Accounts"), "Profit & Loss shows Sales Accounts");
    await key("Escape"); await sleep(300);

    // Stock summary -> item -> IMEI
    await key("S"); await waitFor(".o_tally_report_table"); await sleep(600);
    check(screenText().includes(`Phone ${stamp}`), "Stock Summary lists the phone");
    const rows = [...doc.querySelectorAll(".o_tally_report_table tbody tr")];
    const idx = rows.findIndex((r) => r.textContent.includes(`Phone ${stamp}`));
    for (let i = 0; i < idx; i++) await key("ArrowDown");
    await key("Enter"); await sleep(800);
    check(screenText().includes(imeis[2]), "item drill shows the IMEI still in stock");
    await key("Enter"); await sleep(800);
    check(screenText().includes("History") || screenText().includes("In stock at"), "Enter on an IMEI opens IMEI Enquiry");
    for (let i = 0; i < 3; i++) await key("Escape");

    // F2 period on Trial Balance
    await key("T"); await waitFor(".o_tally_report_table"); await sleep(400);
    await key("F2"); await sleep(300);
    check(!!doc.querySelector(".o_tally_period_popup"), "F2 opens the period popup");
    await type("1-4-2026"); await key("Enter"); await sleep(200);
    await type("31-3-2027"); await key("Enter"); await sleep(800);
    check(screenText().includes("01-Apr-26 to 31-Mar-27"), "period changes to the financial year");
    await key("F1", { altKey: true }); await sleep(300);
    check(screenText().includes("Opening"), "Alt+F1 shows the detailed columns");
    await key("Escape"); await sleep(300);

    // Go To
    await key("G", { altKey: true }); await sleep(300);
    await type("ledger"); await sleep(200);
    check(doc.querySelectorAll(".o_tally_goto .o_tally_option").length > 0, "Alt+G Go To filters destinations");
    await key("Escape");

    console.log("JS errors:", errors.filter((e) => !/non-secure context/.test(e)).slice(0, 5).join("\n---\n") || "none");
    w.close();
    process.exit(process.exitCode || 0);
})().catch((e) => { console.log("CRASH", e.stack || e); process.exit(1); });
