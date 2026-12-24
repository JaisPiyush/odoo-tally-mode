// Boot Odoo's web client in jsdom against the local server and drive Tally mode with the keyboard.
const { JSDOM, CookieJar, VirtualConsole } = require("jsdom");
const BASE = "http://127.0.0.1:8069";

async function login(jar) {
    const r = await fetch(BASE + "/web/session/authenticate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", params: { db: "t2", login: "admin", password: "admin" } }),
    });
    const cookie = r.headers.get("set-cookie");
    await jar.setCookie(cookie, BASE);
}

let JAR = null;
function polyfill(window) {
    const util = require("util");
    window.TextDecoder = util.TextDecoder;
    window.TextEncoder = util.TextEncoder;
    window.crypto = window.crypto && window.crypto.subtle ? window.crypto : require("crypto").webcrypto;
    window.structuredClone = structuredClone;
    window.fetch = async (url, opts = {}) => {
        const abs = new URL(url, BASE).toString();
        const headers = new Headers(opts.headers || {});
        headers.set("Cookie", await JAR.getCookieString(abs));
        const res = await fetch(abs, { ...opts, headers });
        return res;
    };
    window.Request = Request; window.Response = Response; window.Headers = Headers;
    window.AbortController = AbortController;
    class FakeWorker { constructor() { this.port = { start() {}, postMessage() {}, addEventListener() {} }; } postMessage() {} addEventListener() {} removeEventListener() {} terminate() {} }
    Object.defineProperty(window.navigator, "clipboard", { value: { writeText: async () => {}, readText: async () => "" }, configurable: true });
    window.Worker = FakeWorker; window.SharedWorker = FakeWorker;
    window.BroadcastChannel = class { postMessage() {} close() {} addEventListener() {} removeEventListener() {} };
    window.Notification = class { static permission = "denied"; static requestPermission() { return Promise.resolve("denied"); } };
    const fidb = require("fake-indexeddb");
    window.indexedDB = fidb.indexedDB; window.IDBKeyRange = fidb.IDBKeyRange;
    window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
    window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
    window.matchMedia = window.matchMedia || ((q) => ({ matches: false, media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }));
    window.HTMLElement.prototype.scrollIntoView = function () {};
    window.HTMLCanvasElement.prototype.getContext = () => new Proxy({ filter: "none" }, { get: (t, k) => (k in t ? t[k] : () => ({ data: [], width: 0 })) });
    window.requestIdleCallback = (cb) => setTimeout(() => cb({ timeRemaining: () => 10 }), 1);
    window.cancelIdleCallback = clearTimeout;
    if (!window.CSS) window.CSS = { escape: (s) => s, supports: () => false };
    window.navigator.serviceWorker = undefined;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function boot(path) {
    const jar = new CookieJar();
    JAR = jar;
    await login(jar);
    const errors = [];
    const vc = new VirtualConsole();
    vc.on("error", (e) => errors.push(String(e && e.stack || e)));
    vc.on("jsdomError", (e) => { const m = String(e && (e.stack || e.message) || e); if (!/Could not parse CSS|Not implemented: (window.scrollTo|HTMLMediaElement)/.test(m)) errors.push(m.slice(0, 1500)); });
    vc.on("warn", () => {});
    const dom = await JSDOM.fromURL(BASE + path, {
        cookieJar: jar, runScripts: "dangerously", resources: "usable", pretendToBeVisual: true,
        virtualConsole: vc, beforeParse: polyfill,
    });
    return { dom, errors };
}

process.on("uncaughtException", (e) => console.log("UNCAUGHT", String(e.stack || e).slice(0, 800)));
process.on("unhandledRejection", (e) => console.log("UNHANDLED", String((e && e.stack) || e).slice(0, 800)));
module.exports = { boot, sleep };

if (require.main === module) {
    (async () => {
        const { dom, errors } = await boot("/odoo/action-tally_mode.action_tally_gateway");
        for (let i = 0; i < 40; i++) {
            await sleep(500);
            if (dom.window.document.querySelector(".o_tally_app .o_tally_gateway")) break;
        }
        const doc = dom.window.document;
        console.log("gateway:", !!doc.querySelector(".o_tally_gateway"));
        console.log(doc.querySelector(".o_tally_app")?.textContent.slice(0, 400));
        console.log("errors:", errors.slice(0, 5).join("\n---\n"));
        dom.window.close();
        process.exit(0);
    })();
}
