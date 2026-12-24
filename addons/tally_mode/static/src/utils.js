/**
 * Small helpers shared by the Tally-mode screens.
 */

const amountFormat = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
});

/** 1,23,456.00 (Indian grouping). Empty string for zero when blankZero is set. */
export function fmt(value, blankZero = false) {
    const n = Number(value) || 0;
    if (blankZero && Math.abs(n) < 0.005) {
        return "";
    }
    return amountFormat.format(n);
}

/** Tally shows balances as an amount with Dr or Cr. */
export function fmtDrCr(value) {
    const n = Number(value) || 0;
    if (Math.abs(n) < 0.005) {
        return "";
    }
    return `${amountFormat.format(Math.abs(n))} ${n > 0 ? "Dr" : "Cr"}`;
}

export function fmtQty(value) {
    const n = Number(value) || 0;
    return Number.isInteger(n) ? String(n) : n.toFixed(2);
}

/** "2026-12-24" -> "24-Dec-26", Tally's date style. */
export function fmtDate(iso) {
    if (!iso) {
        return "";
    }
    const [y, m, d] = iso.slice(0, 10).split("-");
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return `${d}-${months[Number(m) - 1]}-${y.slice(2)}`;
}

/**
 * Parse a date typed the Tally way: "24", "24-12", "24-12-26", "24/12/2026" or ISO.
 * Missing parts come from the reference date (ISO string).
 */
export function parseDate(text, reference) {
    const ref = (reference || new Date().toISOString()).slice(0, 10).split("-").map(Number);
    const raw = (text || "").trim();
    if (!raw) {
        return null;
    }
    if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
        return raw;
    }
    const parts = raw.split(/[-/. ]+/);
    let [d, m, y] = [Number(parts[0]), parts[1], parts[2]];
    const months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
    if (m === undefined) {
        m = ref[1];
    } else if (isNaN(Number(m))) {
        m = months.indexOf(m.slice(0, 3).toLowerCase()) + 1;
    } else {
        m = Number(m);
    }
    if (y === undefined) {
        y = ref[0];
    } else {
        y = Number(y);
        if (y < 100) {
            y += 2000;
        }
    }
    if (!d || !m || m < 1 || m > 12 || d < 1 || d > 31) {
        return null;
    }
    const date = new Date(Date.UTC(y, m - 1, d));
    if (date.getUTCMonth() !== m - 1) {
        return null;
    }
    return date.toISOString().slice(0, 10);
}

/** Parse an amount typed with commas, or a simple product like 2*1500. */
export function parseAmount(text) {
    const raw = String(text ?? "").replace(/,/g, "").trim();
    if (!raw) {
        return 0;
    }
    if (/^[\d.]+\s*[*x]\s*[\d.]+$/i.test(raw)) {
        const [a, b] = raw.split(/[*x]/i).map(Number);
        return a * b;
    }
    const n = Number(raw);
    return isNaN(n) ? NaN : n;
}

/**
 * The key name Tally mode uses: "F8", "Alt+F6", "Ctrl+A", "Enter", "Escape", "a".
 */
export function keyName(ev) {
    let key = ev.key;
    if (key === " ") {
        key = "Space";
    }
    // On a Mac, Alt+letter types a symbol (Alt+G gives "©"): use the physical key instead.
    if (ev.altKey && ev.code && /^Key[A-Z]$/.test(ev.code)) {
        key = ev.code.slice(3);
    }
    if (key && key.length === 1) {
        key = key.toUpperCase();
    }
    const mods = [];
    if (ev.ctrlKey || ev.metaKey) {
        mods.push("Ctrl");
    }
    if (ev.altKey) {
        mods.push("Alt");
    }
    if (ev.shiftKey && key && key.length > 1 && !["Shift"].includes(key)) {
        mods.push("Shift");
    }
    return [...mods, key].join("+");
}
