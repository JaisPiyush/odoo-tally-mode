/**
 * Odoo's normal apps (Inventory, Sales, Point of Sale, Settings...) as places to jump to from
 * Tally mode. Uses the menus Odoo already loaded for this user, so an app or menu the user
 * may not open never shows up here.
 */

export const TALLY_APP_XMLID = "tally_mode.menu_tally_root";

/**
 * @param {object} menuService Odoo's "menu" service
 * @returns {{ apps: object[], all: object[] }} apps: one entry per app; all: apps followed by
 *   every sub-menu that opens a screen, labelled with its path ("Inventory / Stock Tally / ...").
 */
export function odooDestinations(menuService) {
    const apps = [];
    const subMenus = [];
    for (const app of menuService.getApps()) {
        if (!app || app.xmlid === TALLY_APP_XMLID) {
            continue;
        }
        apps.push({ label: app.name, menu: app, isApp: true });
        const walk = (menu, path) => {
            for (const childId of menu.children || []) {
                const child = menuService.getMenu(childId);
                if (!child) {
                    continue;
                }
                const childPath = [...path, child.name];
                if (child.actionID) {
                    subMenus.push({ label: childPath.join(" / "), menu: child, isApp: false });
                }
                walk(child, childPath);
            }
        };
        walk(app, [app.name]);
    }
    return { apps, all: [...apps, ...subMenus] };
}

/** Empty query: the apps alone. Otherwise every app and menu whose path contains the words typed. */
export function filterOdooDestinations(menuService, query) {
    const { apps, all } = odooDestinations(menuService);
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) {
        return apps;
    }
    return all.filter((d) => {
        const label = d.label.toLowerCase();
        return words.every((w) => label.includes(w));
    });
}
