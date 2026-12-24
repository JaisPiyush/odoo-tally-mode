# Vendored third-party code

Copied so the Docker image builds offline and stays pinned.

| Path | Source | Version | Licence |
|---|---|---|---|
| addons/base_accounting_kit | github.com/CybroOdoo/CybroAddons, branch 20.0, commit b2492ff | 20.0.4.0.0 | LGPL-3 |
| addons/base_account_budget | same commit | 20.0 | LGPL-3 |
| python/qifparse | PyPI qifparse 0.5 | 0.5 | GPL |

Trimmed: `i18n/`, `doc/` and the Apps-store images under `static/description/`
were removed to keep the repo small. Code, data and views are untouched.

To update the kit, re-copy the two module folders from a newer CybroAddons 20.0
commit, apply the same trim, and update this table.
