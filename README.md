# Odoo Tally Mode

TallyPrime's way of working (Gateway, single-letter menus, F-key vouchers, Enter to move on,
Ctrl+A to accept, Esc to go back, drill-down reports) on top of standard **Odoo 20 Community**
with the free **Cybrosys accounting kit**, for a phone distribution store.

Tally mode is only a keyboard-first screen layer. Everything it saves is an ordinary Odoo
record: sale and purchase orders, deliveries and receipts with the exact IMEIs, invoices,
bills, credit notes and journal entries. Odoo's own screens, the accounting kit's reports and
future upgrades keep working on the same data. Godowns are Odoo warehouses, stock groups are
product categories, price levels are price lists, IMEIs are Odoo serial numbers.

> **Now:** the store database runs **Jtc Store**, a new app that is first in the
> menu and opens after sign-in. The Tally-mode app is uninstalled and no longer part of
> `tally_store`; its code stays in `addons/tally_mode`, so the sections below about Tally mode
> describe that code, not what a fresh database installs.

## What's in the repo

| Path | What it is |
|---|---|
| `addons/jtc_store` | **Jtc Store**, the default app: TallyPrime-style menus over Odoo and the accounting kit |
| `addons/tally_mode` | The Tally-mode app: screens, voucher engine, reports, Excel export, voucher lock, hidden ledgers |
| `addons/phone_trade` | IMEI 1 / IMEI 2 on Odoo serial numbers, Luhn check, duplicate check, warranty dates |
| `addons/stock_delta` | Stock tally in the Inventory app: Delta Stock report, Stock Adjustment Records, pending differences and their resolutions |
| `addons/tally_backup` | Daily full backups (database + filestore) to Cloudflare R2, with retention and checkpoints |
| `addons/tally_store` | One module that installs everything the store needs (Indian accounting, inventory, sales, purchase, POS, accounting kit, the two add-ons above) |
| `vendor/` | Cybrosys `base_accounting_kit` 20.0.4 and `qifparse`, copied so the image builds offline (see `vendor/VENDORED.md`) |
| `Dockerfile`, `docker-compose.yml`, `config/odoo.conf` | Odoo 20 + PostgreSQL 16 |
| `scripts/` | `new-db.sh` (fresh store database), `create-admin.sh` (first admin), `restore-backup.sh`, `test.sh` (server tests) |
| `tests/ui` | Keyboard test that drives Tally mode in Odoo's real web client |

## Run it

```bash
docker compose build
scripts/new-db.sh store                                  # database "store" on the Indian chart (GST taxes), tally_store installed
scripts/create-admin.sh store owner@yourstore.in "Owner Name"   # first admin; asks for the password twice
docker compose up -d
```

Open http://localhost:8069 and sign in with the admin you just created; Jtc Store opens.
`new-db.sh` also leaves Odoo's
default `admin` / `admin` login: archive it (Settings → Users) once your own admin works.

## Users (no email needed)

The store has no outgoing mail server, so Odoo never sends invitation or password emails:

- `scripts/create-admin.sh <database> <login> ["Full Name"]` creates the first administrator (all
  Settings, Accounting, Inventory, Sales, Purchase, POS and Tally Mode admin rights). Run it again
  with the same login to reset that admin's password. The password is typed at a prompt, never on
  the command line.
- After that, an admin adds staff in Settings → Users → New and types the user's password in the
  **Password** field on the form. Give staff the *Tally Mode / User* role (enter vouchers, can't alter
  past ones); *Tally Mode / Administrator* can alter vouchers dated before today.
- To reset a staff password, type a new one in the same field and save.
- Once a mail server is set up, set the system parameter `tally_store.send_invite_emails` to `True`
  to go back to Odoo's invitation emails.

Before hosting it anywhere reachable: set a strong `admin_passwd` in `config/odoo.conf`, put
Nginx with HTTPS in front (`proxy_mode` is already on), set `list_db = False` once the database
exists, and back up the `db-data` and `odoo-data` volumes. The `./addons` bind mount in
`docker-compose.yml` is for development; remove it in production so the image's copy is used.

## Backups (Cloudflare R2)

Once a day (02:00 India time by default) Odoo makes a full backup: the PostgreSQL dump plus the
filestore (attachments), in Odoo's own backup .zip format. Set it up in Settings → General
Settings → **Backups (Cloudflare R2)**:

| Setting | Meaning |
|---|---|
| R2 Account ID, Bucket, Access Key ID, Secret Access Key | From Cloudflare: R2 → Manage API tokens (an Object Read & Write token for this bucket) |
| Daily folder (default `daily`) | Where each day's backup goes, as `YYYYMMDD.zip` |
| Keep daily backups for (default 7 days) | After each new backup is uploaded, older daily backups are deleted. The newest is never deleted |
| Checkpoint folder (default `checkpoints`) | Long-term copies, also `YYYYMMDD.zip`, never deleted |
| Checkpoint every (e.g. 10 days, 15 days, 1 month, 3 months) | When this much time has passed since the newest checkpoint, that day's backup is also copied here |
| Date backups by | Time zone used for the date in the file name |

**Test connection** checks the bucket, **Back up now** runs one at once, and **Change backup time**
opens the scheduled action. The last run and its result show on the same page. Deleting old
daily backups only happens after the new one is safely uploaded, and only files named
`YYYYMMDD.zip` directly in the daily folder are ever deleted. Large backups upload in parts.

To restore, download a `.zip` from R2 and run `scripts/restore-backup.sh <new-database> <file.zip>`
(the restored copy has its backup schedule switched off), or use Odoo's database manager → Restore.

## Keys

| Where | Key | Does |
|---|---|---|
| Anywhere | Alt+G | Go To: type to find any report, voucher or master (Odoo's apps and menus are listed too, as "Odoo: …") |
| | Alt+O | Odoo Apps: Inventory, Sales, Point of Sale, Accounting, Settings… Type to search their menus too ("delta" finds Inventory / Stock Tally / Delta Stock); Enter opens it with Odoo's normal menu bar |
| | Esc | Back one screen |
| | Ctrl+Q | Leave Tally mode (back to Odoo) |
| | F4 F5 F6 F7 F8 F9 | Contra, Payment, Receipt, Journal, Sales, Purchase |
| | Alt+F6 / Alt+F5 | Credit Note / Debit Note |
| Gateway | C A V D B P T S O I J Q | Create, Alter, Vouchers, Day Book, Balance Sheet, Profit & Loss, Trial Balance, Stock Summary, Outstandings, IMEI Enquiry, Jump to Odoo Apps, Quit |
| Voucher | Enter | Accept the field and move on (Backspace on an empty field steps back) |
| | Up / Down | Move in the list of values on the right |
| | Alt+C | Create the master you are choosing (party, ledger, item, godown) in a popup |
| | F2 | Change the voucher date |
| | Ctrl+H | Item Invoice / Accounting Invoice mode (Sales, Purchase, Credit Note, Debit Note) |
| | Ctrl+A | Accept (save) the voucher and open a fresh one |
| | Esc | Close a popup, or quit the voucher (asks Y/N if anything was typed) |
| Reports | Enter | Drill down: group → ledger → party → voucher; on a voucher, alter it in Odoo |
| | F2 | Change the period |
| | Alt+F1 | Detailed view (opening, debit, credit) |
| | Alt+E | Export to Excel |
| Odoo's own screens | Alt+Shift+T | Back to the Gateway of Tally (Ctrl+Shift+T on a Mac). The **Tally** button in the menu bar does the same |

Some browser keys (Ctrl+W, Ctrl+T, Ctrl+N) can't be captured in a normal tab. Install Odoo as
a browser app or run it in a kiosk window for daily use.

## How vouchers are stored

| Tally voucher | Odoo records |
|---|---|
| Purchase (F9) with items | Purchase order → receipt with the IMEIs scanned (IMEI 2 optional) → vendor bill, posted |
| Sales (F8) with items | Sales order → delivery of the exact IMEIs scanned → customer invoice, posted |
| Credit Note (Alt+F6) with items | Return receipt from the customer with the IMEIs → customer credit note |
| Debit Note (Alt+F5) with items | Return to the supplier with the IMEIs → vendor credit note |
| Credit / Debit Note in Accounting Invoice mode | Credit note on ledgers only (brand schemes, price drops). A credit note picked against a Sundry Creditor is recorded as a vendor credit note |
| Receipt (F6), Payment (F5), Contra (F4) | Journal entry in the Receipt / Payment / Contra journal, cash or bank on one side |
| Journal (F7) | Journal entry in the Miscellaneous journal |

Bill-wise details (Agst Ref, New Ref, Advance, On Account) split the party's line per bill and
reconcile it with the chosen open invoice or bill, so the bills show as paid in Odoo too.
Each voucher type keeps its own numbering. IMEIs are checked as they are scanned: 15 digits,
Luhn check digit, not already in the database, and in stock in the chosen godown for a sale.

## Controls

- **Voucher lock:** users who aren't *Tally Mode / Administrator* can't alter, cancel, delete or
  reset to draft a voucher dated before today, and can't post a new back-dated voucher. Both
  switches are in Invoicing settings under *Tally Mode*. The lock applies in Odoo's own screens too.
- **Hidden ledgers:** on a user's form, tab *Hidden Ledgers*, pick accounts and parties. They then
  never show for that user: not in lists, searches, pick lists or Tally reports.
- **Excel export:** Alt+E on any report downloads it as .xlsx for the CA.

## Reports

Balance Sheet, Profit & Loss A/c, Trial Balance with group drill-down (Tally's primary groups,
derived from Odoo's account types, with Sundry Debtors and Creditors showing each party as a
ledger), Ledger vouchers, Day Book, Bills Receivable and Payable, Stock Summary with drill into
the IMEIs in stock, and IMEI Enquiry (where a handset came from, where it went, warranty end).
The Cybrosys kit's own reports (General Ledger, Partner Ledger, Ageing, Cash Book, Bank Book)
stay available in Odoo's Invoicing menu.

## Stock tally (Inventory → Stock Tally)

**Delta Stock** is a date-range report per godown. It lists every item that moved in the period with
Opening, Inward, Outward, Closing, Sold (net of sales returns), Purchased (net of purchase returns),
**Pending Adjustment** and **Adjusted Closing** (closing + pending). *Sold only* lists the items that had
sales or sales returns; *Purchase only* the items that had purchases or purchase returns. Closing is
always the true closing. Items with an open pending adjustment are listed too (untick *Also list items
with pending adjustments* to hide the ones that didn't move). **Open as List** gives Odoo's search,
filters (with pending, shortage, excess, handsets, sold, purchased, negative closing) and group by
(godown, stock group, item); **Export to Excel** downloads the sheet. Moves between shelves of the same
godown don't count; moves between godowns show as other inward and outward.

A **Stock Adjustment Record** (SAR) is a count of one godown, in pieces per item (phones too: no
IMEI scanning at count time). Enter only the items that differ (**Count Selected Items** on the report
prefills the computer stock, so you only edit what's different). Difference = actual − computer, with
the computer stock taken at the count time from validated moves. Receipts and deliveries planned up to
the count time but not validated are listed on the record, because they cause false differences.
Confirming the record opens one **pending item** per difference and changes nothing in stock on hand.

Pending items close only by a resolution, and every resolution is kept as history:

| Resolution | When | Stock |
|---|---|---|
| Found | A shortage turned up (e.g. it was in another cabinet) | No change |
| Explained by an entry | A late or corrected receipt, delivery or return explains it (link the transfer, or write a note) | No change |
| Written off | A shortage is lost | Scraps it to *Stock Count Write-off*, dated that day; with real-time valuation the value goes to the stock loss account in Inventory settings. Inventory admins only |
| Accepted excess | An excess is real stock | Positive inventory adjustment. Inventory admins only |
| Wrong godown | A shortage in one godown and an excess of the same item in another | One internal transfer between the two |
| Item swap | A shortage of one item and an excess of another in one godown (e.g. 128GB sold as 256GB) | With the corrected entry linked: no change. Without: both adjusted at once. Inventory admins only |

IMEIs come in only when a resolution really moves phones. For handsets going out (write-off, wrong
godown, swap) you can pick the IMEIs in the Resolve popup; if you leave it empty, the handsets received
longest ago in that godown are taken. For handsets coming in (accepted excess, swap) you scan one IMEI
per extra piece; a new IMEI is created, one already in stock elsewhere is refused (use Wrong godown).

Part of a difference can be resolved and the rest left pending. Counting the same item in the same
godown again replaces its older open items ("Replaced by recount"), so nothing is counted twice.
Open items older than the number of days set in Inventory settings (*Stock Tally*, default 7) are
flagged as overdue. The Pending Adjustment column of a past period shows what was open at the end of
that period.

## Tests

```bash
scripts/test.sh                    # Python tests: IMEI checks, every voucher type, lock, hidden ledgers, reports, Excel, stock tally
```

The keyboard test needs a running server with a database `t2` (admin/admin):

```bash
cd tests/ui && npm install && npm test
node stock_delta_screens.cjs       # Stock Tally screens: report, SAR, pending list, Resolve popup
node odoo_apps_jump.cjs            # Alt+O / Go To / J to Odoo's apps and menus, and back with Alt+Shift+T or the Tally button
```

It enters a purchase with two IMEIs, a sale found by IMEI 2, a receipt against the invoice
(bill-wise), a journal and a credit note, all by keyboard, then walks the Day Book, Balance
Sheet, Profit & Loss, Stock Summary → IMEIs → IMEI Enquiry, the F2 period and Go To.

## Not built yet

- POS customizations: POS works with Odoo's own serial-number prompt; the store's specific POS
  changes still need to be listed.
- Moving masters, opening balances and stock from Tally (the import script in the build plan).
- A Tally-style invoice print layout (Odoo's standard GST invoice prints today).
- GST returns and e-invoicing are out of scope: the CA files from the Excel exports.
