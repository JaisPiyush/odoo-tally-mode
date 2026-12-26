# How TallyPrime accounting and inventory work

Dec 24, 2026 · @Piyush Jaiswal

## Overview

TallyPrime is a keyboard-first, voucher-driven ledger: you set up a few masters (groups, ledgers, stock items), then every business event is one voucher, and every report is computed live from those vouchers. There is no posting step, no draft state by default and no separate Save dialog: Ctrl+A (or Enter past the last field) writes the voucher, and the Day Book, ledgers, stock and Balance Sheet change at that moment.

The mental model has four layers:

| Layer | What it holds | Where you reach it |
| --- | --- | --- |
| Company | Books start date, currency, features switched on (F11) | Company menu (Alt+K), F3 to switch |
| Masters | Groups, ledgers, voucher types, cost centres, stock groups/categories, units, godowns, stock items | Gateway > Create / Alter / Chart of Accounts, or Alt+G |
| Vouchers | Every transaction, accounting or inventory, each of a voucher type | Gateway > Vouchers, F4–F9 and Alt/Ctrl variants |
| Reports | Day Book, ledgers, Trial Balance, P&L, Balance Sheet, Stock Summary, outstandings | Gateway > Reports, Display More Reports, Alt+G |

This doc describes the current TallyPrime line (release 6.x/7.x era) for Indian GST companies. Shortcuts are TallyPrime’s; where Tally.ERP 9 used a different key, the shortcut table near the end says so. Anything I couldn’t confirm in Tally’s own help is listed under Unconfirmed items.

## Navigation and keyboard UX

Every screen in TallyPrime has the same three-part frame, and every action in it has a key, so a trained operator never touches the mouse.

| Part of the screen | What it holds | Keys |
| --- | --- | --- |
| Top menu bar | Company (K), Data (Y), Exchange (Z), Go To (G), Import (O), Export (E), Share (M), Print (P), Help (F1) | Alt + the letter |
| Centre panel | Gateway of Tally, or the voucher, master or report you opened | Arrows, Enter, Esc |
| Right button bar | Context buttons for the current screen: F2 Date, F3 Company, F4–F10 voucher types, F11 Features, F12 Configure, plus screen-specific Alt/Ctrl actions | The F-key or Alt/Ctrl combination shown on the button |

### Gateway of Tally

The Gateway is the home screen. Tally’s release notes describe it as four groups:

- **Masters:** Create, Alter, Chart of Accounts.
- **Transactions (called Vouchers in the 1.0 notes):** Vouchers, Day Book.
- **Utilities:** Banking.
- **Reports:** Balance Sheet, Profit & Loss A/c, Stock Summary, Ratio Analysis, then Display More Reports for everything else.

Each menu item has one highlighted letter; pressing that letter opens it, so `C` from the Gateway opens Create and `V` opens Vouchers.

### Go To and Switch To

- **Go To (Alt+G):** a search box over every report, master screen and voucher type. Type a few letters (“led vou”, “stock sum”) and Enter. The new screen opens on top of what you were doing, and Esc brings you back to it, half-typed voucher included.
- **Switch To (Ctrl+G):** the same search, but it moves you to the new screen instead of layering it.
- Both are new in TallyPrime; Tally.ERP 9 had only menu paths and fixed hotkeys.

### Moving through a form

| Action | Key | Behaviour |
| --- | --- | --- |
| Next / previous field | Enter or Tab / Shift+Tab | Enter accepts the field and moves on; blank optional fields are skipped |
| Accept the whole screen | Ctrl+A | Saves a voucher or master from any field, no matter how many fields remain |
| Back out | Esc | Clears the current field first; on an empty field it closes the screen and returns to the previous one |
| Create a master on the fly | Alt+C | Opens the creation form for the list you are in (ledger, item, unit, godown), then drops the new master back into the field |
| Alter the selected master | Ctrl+Enter | Opens that ledger or item for alteration from inside the voucher |
| Add a detail you didn’t configure | Ctrl+I (More Details) | Adds one-off fields to this voucher or master without changing F12 |
| Change voucher mode | Ctrl+H | Item Invoice, Accounting Invoice or As Voucher |
| Configure this screen | F12 | Shows and hides fields and sub-screens for this voucher type or report |
| Change date | F2 | Voucher date, or report period |
| Calculator | Ctrl+N (Alt+C in an amount field) | Calculator panel at the bottom; the result can be dropped into the field |

### Lists of values and auto-complete

Any field that takes a master shows a list of valid choices in a panel as soon as the cursor lands on it. Typing filters the list as you go; Enter takes the highlighted entry. The list is grouped (for example ledgers under their groups) and can be expanded or collapsed. The first line of most lists is an action such as Create or End of List, so pressing Enter on an empty line closes a table of entries. A wrong or unknown name cannot be typed in: you either pick from the list or press Alt+C to create the master first.

### How screens flow

Screens stack. A voucher can open a party sub-screen, which can open a ledger creation form, which can open a group creation form; each Esc or Ctrl+A closes one layer and returns the cursor to the field that called it. Reports stack the same way when you drill down (Enter on a line), and Esc climbs back up one level at a time.

## Company creation, features and configuration

A company is a set of books with its own data folder; creating one takes a single form, and F11 then decides which modules exist in it.

### Creating a company (Alt+K > Create)

| Field | Default and behaviour |
| --- | --- |
| Company Name, Mailing Name | Mailing Name copies the name and prints on invoices |
| Address, State, Country, contacts | Print on every invoice and report; State drives GST place-of-supply logic |
| Financial year beginning from | Prefilled from the computer’s locale (1 April in India) |
| Books beginning from | Prefilled from the financial year; set it to the first date you will enter |
| Base Currency | From the country; F12 adds symbol, decimals and amount-in-words options |
| Security (F12) | User access control with an administrator login, TallyVault encryption, Edit Log |

Ctrl+A creates the company and lands you straight on the F11 Company Features screen. The company also gets the 28 predefined groups, two ledgers (Cash and Profit & Loss A/c) and the predefined voucher types automatically.

### F11 Company Features

F11 is the switchboard: a feature that is off simply doesn’t appear in any form or report. Options marked “more” show only after you set Show more features to Yes.

| Area | Option | Default |
| --- | --- | --- |
| Accounting | Maintain Accounts | Yes |
| Accounting | Enable Bill-wise entry | Yes |
| Accounting | Enable Cost Centres (more) | No |
| Accounting | Enable Interest Calculation (more) | No |
| Inventory | Maintain Inventory | Yes |
| Inventory | Integrate Accounts with Inventory | No |
| Inventory | Enable multiple Price Levels (more) | No |
| Inventory | Enable Batches, Maintain Expiry Date for Batches (more) | No |
| Inventory | Enable Job Order Processing, Enable Cost Tracking (all) | No |
| Inventory | Discount column; separate Actual and Billed Quantity columns (more) | No |
| Taxation | Enable GST, Enable TDS | No |
| Taxation | TCS (more); VAT, Excise, Service Tax (all) | No |
| Online Access | Browser access for reports; Tally.NET remote access | Yes / No |
| Payroll | Maintain Payroll, Payroll Statutory (more) | No |
| Others | Multiple addresses, Mark modified vouchers (more) | No |

Two switches change how the books behave rather than what you see. **Integrate Accounts with Inventory** decides whether closing stock in the Balance Sheet and P&L comes from the stock registers (Yes) or from a figure you type into the Stock-in-hand ledger (No). **Enable Bill-wise entry** turns on bill references for parties.

### F12 configuration

F12 is per screen: in a sales voucher it shows options for that voucher type only (dispatch details, order details, common sales ledger, Dr/Cr instead of By/To, negative-stock warning, show current balances). In a report it shows display options for that report. In TallyPrime 1.0 these were reorganised into layers, and the options that change report numbers moved to Basis of Values (Ctrl+B), while presentation moved to Change View (Ctrl+H).

## Accounting masters

Tally’s chart of accounts is a tree of groups with ledgers as leaves; the group a ledger sits under decides where it lands in the Balance Sheet or P&L and which fields its form shows.

### Groups

Every company starts with 28 predefined groups: 15 primary and 13 sub-groups. Predefined groups can be renamed but not deleted; you add your own under any of them.

| Primary group | Statement | Predefined sub-groups |
| --- | --- | --- |
| Capital Account | Balance Sheet | Reserves & Surplus |
| Loans (Liability) | Balance Sheet | Bank OD A/c, Secured Loans, Unsecured Loans |
| Current Liabilities | Balance Sheet | Duties & Taxes, Provisions, Sundry Creditors |
| Fixed Assets | Balance Sheet |  |
| Investments | Balance Sheet |  |
| Current Assets | Balance Sheet | Bank Accounts, Cash-in-hand, Deposits (Asset), Loans & Advances (Asset), Stock-in-hand, Sundry Debtors |
| Branch/Divisions | Balance Sheet |  |
| Misc. Expenses (ASSET) | Balance Sheet |  |
| Suspense A/c | Balance Sheet |  |
| Sales Accounts | P&L (trading part) |  |
| Purchase Accounts | P&L (trading part) |  |
| Direct Incomes | P&L (gross profit) |  |
| Direct Expenses | P&L (gross profit) |  |
| Indirect Incomes | P&L (net profit) |  |
| Indirect Expenses | P&L (net profit) |  |

A group you create under Primary asks for its **nature** (Assets, Liabilities, Income or Expenses) and, for income and expenses, whether it affects gross profit. A group created under any other group inherits its parent’s nature. Group options:

- **Group behaves like a sub-ledger:** reports show the group as one line instead of its ledgers.
- **Nett Debit/Credit Balances for Reporting:** shows only the net balance instead of separate debit and credit totals.
- **Used for calculation:** ledgers under it can be percentage-based (taxes, discounts).
- **Method to allocate when used in purchase invoice:** Not Applicable, Appropriate by Qty or Appropriate by Value, which spreads freight-type charges into item cost.

A group can’t be deleted while it has ledgers or sub-groups.

### Ledgers

Two ledgers exist from day one: **Cash** (under Cash-in-hand) and **Profit & Loss A/c** (under Primary, carries last year’s result, can’t be deleted). Everything else you create, from Gateway > Create > Ledger, from Alt+G, from the Chart of Accounts, or with Alt+C inside a voucher.

The ledger form is short and changes with the group:

| Field | Appears for | Purpose |
| --- | --- | --- |
| Name, Alias, Under | All | Alias lets the same ledger be found by a code or short name |
| Maintain balances bill-by-bill | Parties, and other groups when F11 bill-wise is on | Turns on bill references (New Ref, Agst Ref) for this ledger |
| Default credit period | Bill-wise ledgers | Days, or w/m/y; sets due dates on new bills |
| Check for credit days during voucher entry | Bill-wise ledgers | Warns when the party is past its credit period |
| Specify credit limit | Parties, when F12 Provide Credit Limits is on | Warns or blocks when a sale would exceed it |
| Cost centres are applicable | Income and expense ledgers, when F11 cost centres is on | Asks for a cost-centre split on every entry |
| Inventory values are affected | Sales, purchase and similar ledgers | Yes means the voucher needs stock items |
| Mailing details, bank details | Parties, banks | Print on invoices and cheques |
| GST registration type and GSTIN/UIN | Parties | Regular, Composition, Consumer or Unregistered; drives B2B/B2C treatment |
| GST applicability, type of supply, HSN/SAC, rate | Sales, purchase, income and expense ledgers | Defaults the tax on vouchers that use this ledger |
| Type of duty/tax, tax type, percentage | Ledgers under Duties & Taxes | For example GST, IGST/CGST/SGST/Cess |
| Opening balance, Dr or Cr | All except P&L | Balance as on Books beginning from; for bill-wise ledgers Enter opens a bill-by-bill breakup |

Ledger opening balances are what make the opening Trial Balance; if debits and credits don’t match, Tally shows the gap as Difference in opening balances in the Balance Sheet.

### Voucher types

A voucher type is a master too. TallyPrime ships with 24 predefined types: Attendance, Contra, Credit Note, Debit Note, Delivery Note, Job Work In Order, Job Work Out Order, Journal, Material In, Material Out, Memorandum, Payment, Payroll, Physical Stock, Purchase, Purchase Order, Receipt, Receipt Note, Rejections In, Rejections Out, Reversing Journal, Sales, Sales Order and Stock Journal. Some, such as Sales Order and Delivery Note, ask to be activated the first time you open them.

You can create your own type under any predefined one, for example “Sales Export” under Sales or “Petty Cash Payment” under Payment. A type carries:

| Setting | Choices |
| --- | --- |
| Abbreviation, Activate | Short code; inactive types prompt to activate on use |
| Method of numbering | Automatic, Automatic (Manual Override), Manual, Multi-User Auto, None |
| Numbering details | Starting number, width, prefill with zero, prefix and suffix with effective dates, periodic restart (for example monthly) |
| Prevent duplicates | Manual and Manual Override only; only before the first voucher of the type |
| Effective dates | Lets a voucher carry a later effective date for ageing |
| Optional by default | New vouchers of this type open as optional |
| Narration | One common narration, or one per ledger line |
| Print after saving, Use for POS, send by WhatsApp after saving | Per type |
| Voucher classes | Presets that pre-fill ledgers, tax rates or godown rules |

With Automatic numbering, deleting or inserting a voucher renumbers the rest by default; you can choose Retain Original Voucher No. instead, which leaves gaps. Multi-User Auto shows “1 \<Auto>” while you type and assigns the real number at save, so two people can enter the same type at once.

**Voucher classes** are the main speed tool for repeat entries: a class on a sales type can pre-select the sales ledger and fix the GST rate, and a Stock Journal class can mirror source items into a destination godown so a transfer only needs the destination.

## Accounting vouchers

Every accounting voucher is a balanced Dr/Cr entry underneath; the voucher types differ only in which ledgers they allow, which side they assume, and how much of the entry they fill in for you.

### The voucher types and their keys

| Voucher | Key | Use | Default entry |
| --- | --- | --- | --- |
| Contra | F4 | Cash deposit, withdrawal, bank-to-bank transfer | Cash/bank only on both sides |
| Payment | F5 | Money out: expenses, supplier payments | Cr cash/bank, Dr expense or party |
| Receipt | F6 | Money in: customer receipts, other income | Dr cash/bank, Cr party or income |
| Journal | F7 | Adjustments, depreciation, provisions, non-cash entries | Any ledgers (cash/bank usually excluded by convention) |
| Sales | F8 | Invoices to customers | Dr party (or cash), Cr sales, Cr output tax |
| Purchase | F9 | Supplier bills | Dr purchase, Dr input tax, Cr party (or cash) |
| Credit Note | Alt+F6 | Sales return, price reduction to customer | Dr sales (return), Cr party |
| Debit Note | Alt+F5 | Purchase return, price reduction from supplier | Dr party, Cr purchase (return) |
| Memorandum | F10 > Memorandum | Provisional entry with no effect on books until converted |  |
| Reversing Journal | F10 > Reversing Journal | Accrual that reverses itself after an Applicable Upto date | Seen only in scenarios |

F10 (Other Vouchers) in the voucher screen lists every voucher type, including the ones without their own key and your own custom types.

### Single entry, double entry, By/To and Dr/Cr

Payment, Receipt and Contra open in **single entry mode** by default: you pick the cash or bank ledger once in the Account field at the top, then list any number of Particulars lines with amounts below it, and Tally puts the other side on each line. Ctrl+H switches to **double entry**, where each line is its own Dr or Cr. Journal is always double entry.

In double entry the sides are labelled By and To (By = debit, To = credit) by default. F12 > Use Cr/Dr instead of To/By relabels them. Tally pre-fills the remaining amount on the next line so the voucher balances: after Dr 10,000 the next Cr line already shows 10,000, and you accept or overwrite it. A voucher can’t be saved while debits and credits differ.

### Sales and Purchase: three modes (Ctrl+H)

| Mode | You see | Use it for |
| --- | --- | --- |
| Item Invoice | Party, then a table of Name of Item, Quantity, Rate, per, Amount, then additional ledgers (tax, freight, discount) | Goods; the default when inventory is on |
| Accounting Invoice | Party, then Particulars (ledgers) and Amount | Services and anything without stock |
| As Voucher | Dr/Cr lines, with stock items under the sales or purchase line’s Inventory Allocation | Full control, or entries mixing several ledgers |

The sales item-invoice flow, in the order the cursor visits it:

1. **Voucher no. and date.** F2 changes the date; an F12 option skips the date field entirely.
2. **Reference no. and date** (if enabled in F12).
3. **Party A/c name.** Cash or bank for cash sales, the customer for credit sales. Alt+C creates a new party.
4. **Dispatch details** and **Order details** sub-screens, if enabled.
5. **Party details** sub-screen: buyer’s mailing name, address, GSTIN, place of supply; Ctrl+A returns.
6. **Sales ledger.** One common ledger for all items, if “Select common Ledger Account for Item Allocation” is on; otherwise each item gets its own.
7. **Item lines.** Name of Item (Alt+C to create), Quantity, Rate (fills from the price list or last rate), per (unit), Amount. Godown and batch allocations open per line when those features are on. A blank Name of Item ends the table.
8. **Additional ledgers** below the items: output GST ledgers, freight, discounts, round-off. Tax ledgers calculate themselves; you usually only press Enter.
9. **Bill-wise details**, if the party is bill-wise (next section).
10. **Narration**, then Ctrl+A.

Purchase runs the same way, with Supplier Invoice No. and Date fields (they should match the supplier’s bill) and Receipt details in place of Dispatch. Freight, insurance and import charges added as extra ledgers can be spread into item cost when their group’s “Method to allocate when used in purchase invoice” is Appropriate by Qty or by Value.

### Credit and Debit notes

Both open from F10 (Other Vouchers) or their own keys. A sales return is a Credit Note in item-invoice mode: pick the party, enter the original invoice number and date, then the returned items, and in bill-wise details choose Agst Ref (the customer hasn’t paid, so the note reduces that bill) or New Ref (the customer has paid, so the note stands as a credit for later). A return of goods increases stock; a price-only note uses accounting-invoice mode and touches no stock.

## Bill-wise, cost centres and the voucher life cycle

A voucher is final the moment you save it; Tally gives you flags (optional, post-dated, memorandum) to hold an entry out of the books, and an Edit Log to record what changed afterwards.

### Bill-wise referencing

When a ledger keeps balances bill-by-bill, every amount posted to it opens a small Bill-wise Details sub-screen. Each line has a Type of Ref, a Name (the bill number), a due date or credit days, and an amount with Dr or Cr.

| Type of Ref | Meaning | Typical use |
| --- | --- | --- |
| New Ref | Opens a new outstanding bill | A sales or purchase invoice; the name defaults to the voucher number if F12 says so |
| Agst Ref | Settles all or part of an existing bill, picked from a list of pending bills | A receipt or payment against an invoice; a credit note against the invoice it corrects |
| Advance | Money received or paid before the invoice, tracked as an advance (shown with GST implications in the GST flow) | Customer advance |
| On Account | An amount not tied to any bill | A lump-sum receipt you’ll match later |

In the pending bills list each line shows the bill name, due date and balance. The order follows a setting (due date ascending, bill date, or balance). With “Preallocate bills” set to No, you type the receipt amount, choose Agst Ref and press Ctrl+A, and Tally knocks off the oldest bills first. Opening bills come in through the party ledger’s opening balance: pressing Enter on a bill-wise opening balance asks for the bill-by-bill breakup that makes up that balance.

Credit control sits on the same data: a default credit period on the party sets due dates, “Check for credit days” warns when you sell to a party who is overdue, and an optional credit limit warns or blocks a sale above the limit.

### Cost centres

With F11 > Enable Cost Centres on and “Cost centres are applicable” set on an income or expense ledger, posting to that ledger opens a Cost Allocations sub-screen: pick a cost centre (and a cost category, if categories are on) and split the amount. A cost centre is a master you create like a ledger. Cost-centre reports then show expenses and income by centre without any extra ledgers.

### Holding an entry out of the books

| Flag | Key | Effect |
| --- | --- | --- |
| Optional | Ctrl+L (toggles back to Regular) | Saved but has no effect on any report; listed in the Optional Vouchers register; used for what-if and scenarios |
| Post-dated | Ctrl+T | Saved but not posted until its date; then it posts automatically. Typical for post-dated cheques |
| Memorandum | Its own voucher type | No effect on books until converted to a regular voucher |
| Reversing Journal | Its own voucher type | Shows only in scenarios; lapses after its Applicable Upto date |

### Altering, inserting, cancelling and deleting

You alter a voucher by drilling to it from any report (Day Book, ledger, stock register) and editing in place; saving again with Ctrl+A replaces it. From the Day Book or any voucher register:

| Action | Key | What happens |
| --- | --- | --- |
| Add voucher | Alt+A | New voucher at the end of that day |
| Insert voucher | Alt+I | New voucher above the selected one; with automatic numbering the later numbers shift up |
| Duplicate voucher | Alt+2 | Copies the selected voucher into a new one, for repeat entries |
| Cancel voucher | Alt+X | Voucher stays with its number but is marked Cancelled and has no values; it appears in the cancelled list |
| Delete voucher | Alt+D | Removes the voucher; with automatic numbering and the default Renumber setting, later vouchers renumber to close the gap |
| Remove line | Ctrl+R | Hides the line from the report only (Ctrl+U or Alt+U brings it back); nothing is deleted |

Deleting or back-dating a voucher can therefore change the numbers of many later vouchers, which is why invoice series that must not change (GST invoices) usually use Retain Original Voucher No. or Cancel instead of Delete. The Edit Log (Alt+Q on a voucher, or Ctrl+O > Edit Log) records creation, alteration and deletion with old and new versions, when Edit Log is on for the company; F11 “Mark modified vouchers” adds who changed what.

### What saving actually does

There is no posting run. When you press Ctrl+A on a regular voucher:

- Each ledger’s balance changes, and the Trial Balance, P&L and Balance Sheet reflect it immediately.
- The bill-wise reference is created or reduced, so outstandings and ageing change.
- Stock items’ quantities and values change in every godown and batch touched (inventory vouchers, and item-invoice sales and purchases).
- If an order or note is referenced, its pending quantity drops.
- The cursor returns to a fresh voucher of the same type, with the same date, ready for the next entry.

## Inventory masters

Inventory has its own small chart: stock items sit under stock groups (and optionally categories), are counted in units, live in godowns, and may be split into batches; each extra layer appears only when its F11 or F12 switch is on.

| Master | What it is | Switch that shows it |
| --- | --- | --- |
| Stock Group | Hierarchy of items, like ledger groups (Primary at the top). Option “Should quantities of items be added” totals quantities in reports when units match | Always, with Maintain Inventory |
| Stock Category | A second, cross-cutting classification (for example brand versus product type) | F12 in item creation: Use Stock Category |
| Unit of Measure | Simple (symbol, formal name, decimal places up to 4, UQC for GST) or Compound (first unit, conversion, second unit, for example Box of 12 Nos) | Always |
| Godown | A storage location; “Main Location” exists by default once godowns are used | Created as needed; godown columns appear once a second godown exists |
| Stock Item | The thing you buy, make or sell | Always |
| Batch | A lot of an item with its own number, manufacturing date and expiry | F11 Enable Batches, then per item Maintain in batches |
| Price Level / Price List | Named price tiers (Wholesale, Retail) with quantity slabs and discounts, effective from a date | F11 Enable multiple Price Levels |
| BOM | Components (and co-products, by-products, scrap) to make one unit of a finished item | Per item: Set Components (BOM) |

### The stock item form

| Field | Notes |
| --- | --- |
| Name, Alias, Part No. | Alias and part number can both be searched in item lists |
| Under (stock group), Category | Category only if enabled |
| Units, Alternate units | Alternate unit with a conversion (1 Box = 12 Nos), set with F12 Use Alternate Units; can’t be changed once used |
| GST details | HSN/SAC, taxability, GST rate, type of supply (goods or services); can also be set at stock group or company level and inherited |
| Costing Method, Market Valuation Method | Shown when F12 “Use Costing and Market Valuation Methods” is on; can differ per item |
| Maintain in batches, Track date of manufacture, Use expiry dates | Batch-level tracking for this item |
| Standard rates | Standard cost and selling price, used by Std. Cost and Std. Price valuation |
| Opening balance | Quantity, Rate, Value (change Value and the Rate recalculates); with godowns or batches, Enter opens a per-godown, per-batch breakup |

### Stock valuation

Tally values closing stock per item, so two items in the same company can use different methods. Changing the method doesn’t touch any voucher; reports simply recompute.

| Costing methods (cost of goods) | Market valuation methods (selling value) |
| --- | --- |
| Avg. Cost, Monthly Avg. Cost | Avg. Price |
| FIFO, FIFO Perpetual | Last Sales Price |
| LIFO Annual, LIFO Perpetual | Std. Price |
| Last Purchase Cost | At Zero Price |
| Std. Cost |  |
| At Zero Cost |  |

Avg. Cost and Avg. Price are what new items use when you don’t choose. The Balance Sheet and Stock Summary can show closing stock under a different method for comparison through Ctrl+B (Basis of Values) or extra columns with Alt+N, without changing the item masters.

### Price levels

With multiple price levels on, you create levels (for example Dealer, Retail), then price lists per stock group or category: an Applicable From date and, per item, quantity slabs (From, Less than), a rate and a discount percent. A party ledger can carry a default price level, and the sales voucher then picks the slab rate as you type the quantity.

### Bill of Materials

A finished item’s BOM lists component items with quantities per unit of manufacture and their godowns, and can include co-products, by-products and scrap with a share of cost. An item can have more than one named BOM.

## Inventory vouchers, orders and tracking numbers

Inventory vouchers move quantities without touching ledgers; orders record promises without moving anything; tracking numbers and order numbers tie the chain together so each unit is counted once.

### Inventory vouchers

| Voucher | Key | What it records | Stock effect | Accounts effect |
| --- | --- | --- | --- | --- |
| Receipt Note (GRN) | Alt+F9 | Goods received before the supplier’s bill | In | None until the purchase invoice |
| Delivery Note | Alt+F8 | Goods dispatched before the sales invoice | Out | None until the sales invoice |
| Rejection Out | Ctrl+F5 | Goods sent back to a supplier against a receipt note | Out | None |
| Rejection In | Ctrl+F6 | Goods returned by a customer against a delivery note | In | None |
| Stock Journal | Alt+F7 | Transfers between godowns; source (consumption) and destination (production) sides | Moves between godowns; a lower destination quantity records the loss | None |
| Manufacturing Journal | Stock Journal in manufacturing mode (Ctrl+H), or Alt+V from a journal’s quantity field | Production of a finished item from its BOM | Components out, finished item in, at a computed effective rate | None, apart from additional cost shares |
| Physical Stock | Ctrl+F7 | Counted quantity per item, godown and batch on a date | Book stock is reset to the count | None directly; valuation changes |
| Material Out / Material In | F10 > Material Out / In | Goods sent to or received back from a job worker | Moves stock to or from a third-party godown | None |

Inventory vouchers use one shape: Name of Item, godown, batch, quantity, rate and amount lines, with the rate pre-filled from the item. The voucher-level fields depend on the type (party for notes, source and destination for stock journals).

### Orders

Sales Order (Ctrl+F8) and Purchase Order (Ctrl+F9) look like an item invoice with a party, an order number, and per-item Due on dates and quantities. They change neither stock nor accounts. They show up in Sales/Purchase Order Outstandings, with views by item, group, ledger or all orders, ageing by order or due date, and a Due Orders view.

### How tracking numbers link the chain

The usual sales chain is Sales Order, Delivery Note, Sales invoice, with Rejection In for returns; purchase mirrors it with Purchase Order, Receipt Note, Purchase invoice and Rejection Out.

1. On the Delivery Note, pick the party, then the Sales Order number: the ordered items fill in. Each item allocation carries an **Order No.** (the linked order, or Not Applicable) and a **Tracking No.** (a new number, by default the note’s own number).
2. On the Sales invoice, Order Details lists pending orders and delivery notes for that party. Pick the Delivery Note’s tracking number and its items and quantities fill in. Because the stock left on the delivery note, the invoice now posts only the accounts.
3. An invoice raised directly against the order, with no delivery note, reduces stock itself. Choosing End of List instead of a tracking number does this.
4. Partial quantities leave the order or note open. You can pre-close a remainder (Pre-Close Quantity with a reason, or Alt+W on the order) so it stops showing as pending.
5. **Sales Bills Pending** and **Purchase Bills Pending** use tracking numbers to show goods delivered but not billed, and billed but not delivered.

An invoice that bills against a tracking number only updates accounts; one that doesn’t is a combined stock-and-accounts entry. If you bill a delivered quantity without picking its tracking number, the stock goes out a second time.

## How accounts and inventory connect

Accounts and inventory are two ledgers kept by the same vouchers: item-invoice sales and purchases write to both at once, inventory vouchers write only to stock, and accounting-only vouchers write only to ledgers.

| Voucher | Ledgers | Stock |
| --- | --- | --- |
| Sales / Purchase, item invoice | Yes | Yes (unless billed against a delivery or receipt note’s tracking number) |
| Sales / Purchase, accounting invoice | Yes | No |
| Credit / Debit Note with items | Yes | Yes (unless tied to a Rejection In/Out) |
| Payment, Receipt, Contra, Journal | Yes | No |
| Receipt Note, Delivery Note, Rejections, Stock Journal, Physical Stock, Material In/Out | No | Yes |
| Sales / Purchase Order | No | No (order registers only) |

Three settings decide how the two sides meet:

- **Inventory values are affected** on a ledger (Yes on sales and purchase ledgers): the voucher asks for stock items when that ledger is used. Set it to No on a service income ledger and the line takes only an amount.
- **Integrate Accounts with Inventory** (F11): with Yes, the Balance Sheet’s closing stock and the P&L’s opening and closing stock come from the stock registers under each item’s valuation method, and you can drill from the Balance Sheet into the Stock Summary. With No, closing stock is whatever you type into a ledger under Stock-in-hand, and the stock registers are a separate memorandum.
- **Stock-in-hand ledgers:** with integration on, their value is computed and can’t be edited; with it off, you enter period-end closing values on them by hand.

Because valuation is computed at report time, changing a costing method, back-dating a purchase or correcting a rate changes cost of goods sold and closing stock for every later period at once. No revaluation entry is needed.

## GST in the voucher flow

GST adds almost no keystrokes to a sales or purchase entry once the masters carry rates: you pick the tax ledgers once below the items and Tally computes every line.

### Where the rate comes from

GST rate and HSN/SAC can be set at the company, accounting group, ledger, stock group, stock item, or a reusable GST Classification, or typed in the voucher with “Specify in Voucher”. When a voucher needs a rate, Tally searches up a fixed chain, configurable under the company’s GST Rate & Other Details:

| Setting | Search order |
| --- | --- |
| Ledger first (default) | Ledger, accounting group, stock item, stock group, company |
| Stock item first | Stock item, stock group, ledger, accounting group, company |

Masters set to “As per Company/Group” inherit from the next level up, so a typical trader sets rates once per stock group.

### What changes on the entry screen

- **Registration (F3):** a company with several GSTINs picks the registration for this voucher (TallyPrime 3.0 and later).
- **Party details:** buyer GSTIN/UIN, registration type and place of supply come from the party ledger and can be edited on the Party Details sub-screen. Place of supply decides the treatment: same state is local (CGST + SGST/UTGST), different state is interstate (IGST).
- **Tax ledgers:** after the item lines you select the output CGST and SGST ledgers (local) or the IGST ledger (interstate), or a voucher class adds them for you. Their amounts calculate from each item’s rate; you don’t type tax.
- **Tax Analysis (Alt+A):** shows the rate-wise and HSN-wise breakup of the voucher; Alt+F5 gives the detailed view. In TallyPrime 2.1 and earlier this was Ctrl+I.
- **GST Portal view (Ctrl+O):** shows how the invoice will look in GSTR-1.
- **Stat adjustments (Alt+J):** a journal mode for GST adjustments such as reversals and set-offs.
- **e-Invoice and e-Way Bill:** when enabled, the invoice can be sent for IRN and e-way bill generation (S), exported for offline generation (X), or cancelled along with the voucher (I).

Purchases mirror this with input tax ledgers, and the Credit Note and Debit Note flows ask for the original invoice number and date so the GST returns can link the note to the invoice. Reverse charge, composition and exempt supplies change ledger and party settings, not the shape of the screen.

## Reports and drill-down

Every Tally report is computed live from vouchers when you open it, so there is nothing to run or refresh; the skill is in reshaping one report (period, view, basis, columns) and drilling from a total down to the voucher behind it.

### The main reports

| Report | Shows | Typical drill |
| --- | --- | --- |
| Day Book | All vouchers for a date or period, in entry order; F4 limits to one voucher type | Enter opens the voucher |
| Ledger (Ledger Vouchers) | Opening balance, every entry with the other side’s ledger, running and closing balance for one ledger | Enter opens the voucher |
| Cash/Bank Book | Ledger vouchers for cash and bank ledgers, with monthly summary views | Month, then ledger vouchers |
| Trial Balance | Group-wise closing balances as of the last voucher date; F5 for ledger-wise; F12 for opening balances, transactions or nett | Group, ledger, voucher |
| Profit & Loss A/c | Trading account to gross profit, then indirect items to net profit, for the period | Group, ledger, voucher; closing stock drills into the Stock Summary when integrated |
| Balance Sheet | Capital and liabilities against assets on a date; Profit & Loss A/c line carries the period result | Group, ledger, voucher; Stock-in-hand to stock |
| Stock Summary | Closing quantity, rate and value by stock group; F12 or Alt+F5 for inward, outward and opening columns | Group, item, monthly item summary, Stock Vouchers, voucher |
| Outstandings | Receivables and Payables by bill (bill no., date, pending amount, due date, overdue days), Ledger and Group outstandings | Party, bill, voucher; F6 for ageing |
| Registers | Sales, Purchase, Journal, Payment and other registers by month | Month, voucher |
| Order Outstandings, Bills Pending | Pending orders; goods delivered not billed and billed not delivered | Order or note, voucher |
| Ratio Analysis, Cash Flow, Funds Flow | Working capital and profitability ratios; sources and uses | Component, group |
| Exception reports (Ctrl+J) | Optional, post-dated and cancelled vouchers, negative ledgers, negative stock, and similar | The listed item |

Everything not on the Gateway sits under Display More Reports (grouped as account books, statements, inventory books, statutory reports and so on) or is one Alt+G search away.

### Drill-down

A single Enter on any line opens what that line is made of, and Esc climbs back:

1. Balance Sheet, line Sundry Debtors.
2. Group summary of Sundry Debtors, line one customer.
3. Ledger vouchers for that customer, line one invoice.
4. The invoice itself, open for alteration; Ctrl+A saves the change and the reports above recompute when you Esc back.

Shift+Enter expands a line in place instead of opening a new level, and Alt+F5 toggles the whole report between condensed and detailed.

### Reshaping a report

| Want | Key |
| --- | --- |
| Change the period or date | F2 (Alt+F2 changes the company period) |
| Change what the report is about (another ledger, group, item, voucher type) | F4 |
| Change what is counted (accounting entries only, include optional vouchers, stock valuation method) | Ctrl+B, Basis of Values |
| Change the presentation (monthly summary, ageing, vertical Balance Sheet) | Ctrl+H, Change View |
| Show or hide fields and sub-totals | F12, Configure |
| Add a comparison column (another period, company, godown, valuation) | Alt+C to add, Alt+A to alter, Alt+D to delete, Alt+N to repeat columns by period |
| Filter by value or text | Ctrl+F (Alt+F12 in TallyPrime 2.1 and earlier) |
| Hide a line from view only | Ctrl+R, then Ctrl+U or Alt+U to restore |
| Save this configured view | Ctrl+L; the saved view shows in Go To |
| Export, e-mail, WhatsApp, print | Ctrl+E, Ctrl+M, Ctrl+Alt+W, Ctrl+P |

Nothing is cached: a voucher altered three levels down changes the Balance Sheet the moment you come back to it.

## Shortcut reference

The core voucher keys (F4 to F9, Alt+F7 to Alt+F9) and F2, F11, F12, Ctrl+A and Esc are the same in both products; most changes are in menus, notes, and report actions.

### Keys that are the same in both

| Action | Key |
| --- | --- |
| Contra, Payment, Receipt, Journal, Sales, Purchase | F4, F5, F6, F7, F8, F9 |
| Stock Journal, Delivery Note, Receipt Note | Alt+F7, Alt+F8, Alt+F9 |
| Rejection In | Ctrl+F6 |
| Change date or period, select company | F2, F3 |
| Company features, configure | F11, F12 |
| Accept screen | Ctrl+A |
| Create master on the fly | Alt+C |
| Mark optional, mark post-dated | Ctrl+L, Ctrl+T |
| Add, insert, duplicate, cancel, delete voucher | Alt+A, Alt+I, Alt+2, Alt+X, Alt+D |
| Narration from previous voucher of same type | Ctrl+R (in a voucher) |

### Keys that changed (TallyPrime vs Tally.ERP 9)

| Action | TallyPrime | Tally.ERP 9 |
| --- | --- | --- |
| Go To / Switch To | Alt+G / Ctrl+G | Not available |
| Help | Ctrl+F1 (F1 opens the Help menu) | Alt+H |
| Credit Note | Alt+F6 | Ctrl+F8 |
| Debit Note | Alt+F5 | Ctrl+F9 |
| Rejection Out | Ctrl+F5 | Alt+F6 |
| Physical Stock | Ctrl+F7 | Alt+F10 |
| Sales Order / Purchase Order | Ctrl+F8 / Ctrl+F9 | No hotkey |
| Change voucher mode | Ctrl+H | Ctrl+V (voucher mode), Alt+I (invoice mode) |
| Change report view | Ctrl+H | F7/F8/F9 or Alt+T, depending on report |
| Detailed / condensed | Alt+F5 (or Alt+F1) | Alt+F1 |
| Filter in reports | Ctrl+F (TallyPrime 3.0+; Alt+F12 before) | Alt+F12 |
| Remove line from report | Ctrl+R | Alt+R |
| Restore last hidden line / all lines | Ctrl+U / Alt+U | Alt+U / Ctrl+U |
| Shut company | Ctrl+F3 | Alt+F1 |
| Print / Export / E-mail current screen | Ctrl+P / Ctrl+E / Ctrl+M | Alt+P / Alt+E / Alt+M |
| Display language / data-entry language | Ctrl+K / Ctrl+W | Alt+G / Alt+K |
| Auto-fill statutory voucher | Ctrl+F | Ctrl+A |
| Company, Data, Exchange, Import, Share menus | Alt+K, Alt+Y, Alt+Z, Alt+O, Alt+M | Not available |
| More Details for this voucher or master | Ctrl+I | Not available |
| Basis of Values, Exception reports | Ctrl+B, Ctrl+J | Not available |
| Edit Log of a voucher or master | Alt+Q | Not available |

Note the swaps that trip ERP 9 users: Alt+G now means Go To (it was language), Alt+M now opens Share (it was e-mail), and Ctrl+U and Alt+U have traded places.

## Why Tally feels fast, and where it hurts

Tally’s speed comes from a handful of design choices that remove decisions from each keystroke; its pain points are mostly the cost of those same choices once a business outgrows one desk.

### The principles behind the speed

| Principle | How it shows up |
| --- | --- |
| Every action has a key | F-keys open voucher types, letters open menu items, Alt/Ctrl keys run every button; the right button bar teaches the keys by showing them |
| Enter moves forward, Esc moves back | One key to advance, one to retreat, on every screen; no tab order to learn |
| Lists, not free text | Every master field is a filtered pick-list, so a typo can’t create a wrong ledger, and two or three letters usually reach the right entry |
| Create where you are | Alt+C makes the missing ledger, item or unit inside the voucher and returns to the same field |
| Defaults everywhere | Same date as the last voucher, the next number, the balancing amount on the next line, last rate for the item, the party’s price level, the tax from the item’s group, narration from the last voucher |
| Hide what you don’t use | F11 and F12 remove whole fields and sub-screens; a trader who never uses batches never sees a batch column |
| No save dialog, no posting | Ctrl+A writes the entry and opens a blank one; the books are current the instant the voucher is saved |
| Reports are views, not jobs | Every report computes on open, drills to the voucher in a few Enters, and accepts edits that flow straight back up |
| One voucher, both books | An item invoice updates the party, sales, tax and stock in one entry |

The result is an interface built for a trained operator doing hundreds of similar entries a day, where muscle memory matters more than discoverability.

### Known pain points

These come from user reviews (Capterra) and from the behaviour described above:

- **Learning curve:** layered menus and hundreds of shortcuts are hard for non-accountants; reviewers describe the interface as dated.
- **Desktop data:** company data sits in a folder on one Windows machine. Remote access through Tally.NET or browser reports depends on that machine staying on, and reviewers call it slow.
- **Multi-user and multi-location:** concurrent users need the multi-user licence, and branch data usually means separate companies kept in sync.
- **Data growth:** large multi-year companies slow down, so many firms split the company by financial year.
- **Rigid reports and print formats:** changes beyond F12 options need TDL development by a partner, which reviewers say is costly.
- **Integrations:** limited native connections; a full GL dump or clean export to other systems is awkward.
- **Renumbering side effects:** deleting or back-dating a voucher renumbers later vouchers under Automatic numbering, which conflicts with fixed GST invoice series unless you choose Retain Original Voucher No. or cancel instead.
- **Hidden switches:** a field missing from a screen is usually an F11 or F12 setting, and new users can’t tell which; Ctrl+I (More Details) and the reorganised F12 in TallyPrime were Tally’s answer.
- **Silent defaults:** pre-filled dates, rates and balancing amounts make wrong entries easy to save with one Enter too many.

## Unconfirmed items

These points come from general knowledge of Tally or from Tally.ERP 9 help, and I couldn’t confirm them in current TallyPrime help pages:

- **Saving with Enter:** that pressing Enter past the last field saves a voucher without a confirmation prompt, and what Esc asks on a half-filled voucher. Ctrl+A saving is confirmed.
- **Gateway labels:** the current release’s group names. The 1.0 release notes say Masters, Vouchers, Utilities, Reports; later builds appear to say Transactions.
- **List layout:** where Create and End of List sit in pick-lists.
- **Advance as a Type of Ref:** Tally’s help describes advances recorded with New Ref or On Account; a separate Advance type is widely described in tutorials and GST advance flows but wasn’t confirmed.
- **Godowns:** that Main Location is created automatically and godown columns appear only once a second godown exists (the godown help page wouldn’t load).
- **Tracking numbers switch:** where tracking numbers are turned on in TallyPrime (F11 in Tally.ERP 9); the Bills Pending report requires them.
- **Default valuation:** that new items default to Avg. Cost and Avg. Price.
- **Stock item fields:** Part No., standard rates, “Should quantities of items be added” on stock groups and UQC on units are as in Tally.ERP 9; current help pages don’t list them.
- **Price-level slab rates:** that the sales voucher picks the slab rate as you type quantity (help confirms party default price levels).
- **Repeat columns key:** the shortcut page lists Alt+N for auto-repeat columns; the reports page mentions Alt+O.
- **Cost centre screen:** field order in the Cost Allocations sub-screen.
- **Material In and Out:** these have no dedicated hotkey and open from F10.

## Sources

TallyHelp (Tally Solutions), pages read on Dec 24, 2026:

- [Keyboard Shortcuts in TallyPrime](https://help.tallysolutions.com/tally-prime/keyboard-shortcuts/keyboard-shortcuts-tally/) (with the Tally.ERP 9 column)
- [TallyPrime 1.0 release notes](https://help.tallysolutions.com/tally-prime/release-notes-tally-prime/release-notes-tally-prime-1/)
- [Set up a company](https://help.tallysolutions.com/set-up-company-tally/) and [Company Features (F11)](https://help.tallysolutions.com/company-features-f11-tally/)
- [Ledgers and Groups](https://help.tallysolutions.com/ledgers-and-groups/), [Groups in TallyPrime](https://help.tallysolutions.com/groups-in-tallyprime/), [Ledgers](https://help.tallysolutions.com/tally-prime/accounts/ledgers/)
- [Set up party ledger](https://help.tallysolutions.com/set-up-party-ledger/), [Set up receivables and payables tracking](https://help.tallysolutions.com/set-up-receivables-and-payables-tracking-in-tallyprime/), [Receivables and payables tracking methods](https://help.tallysolutions.com/receivables-payables-tracking-methods/), [Allocate bills for payments or receipts](https://help.tallysolutions.com/allocate-bills-for-payments-or-receipts/)
- [Voucher types](https://help.tallysolutions.com/tally-prime/accounting/voucher-types-tally/), [Voucher numbering methods](https://help.tallysolutions.com/use-voucher-numbering-methods/)
- [Accounting entries](https://help.tallysolutions.com/tally-prime/accounting-and-inventory/accounting-entry-tally), [Contra entry](https://help.tallysolutions.com/record-contra-entry/), [Sales of goods and services](https://help.tallysolutions.com/sales-of-goods-services/), [Purchase of goods and services](https://help.tallysolutions.com/tally-prime/purchase-process/purchase-goods-and-services-tally/), [Sales return](https://help.tallysolutions.com/tally-prime/sales-process/sales-return-tally/)
- [Day Book](https://help.tallysolutions.com/tally-prime/accounting-financial-reports/day-book-tally/), [Working with reports](https://help.tallysolutions.com/tally-prime/reports-in-tallyprime/working-with-reports/), [Accounting and financial reports](https://help.tallysolutions.com/accounting-financial-reports-tally/), [Trial Balance](https://help.tallysolutions.com/trial-balance-tally/)
- [Manage stock items](https://help.tallysolutions.com/tally-prime/inventory/manage-stock-item-tally/), [Units of measurement](https://help.tallysolutions.com/units-of-measurement/), [Stock valuation methods (TallyPrime)](https://help.tallysolutions.com/tally-prime/inventory/stock-valuation-methods-tallyprime/), [Stock valuation methods (Tally.ERP 9, method list)](https://help.tallysolutions.com/docs/te9rel66/Reports/Display_Inventory_Reports/stock_valuation_methods.htm), [Price lists](https://help.tallysolutions.com/set-up-price-list/)
- [Inventory entries and Stock Journal](https://help.tallysolutions.com/tally-prime/inventory/inventory-entry-tally/), [Manufacturing Journal](https://help.tallysolutions.com/manufacturing-journal/), [Physical Stock](https://help.tallysolutions.com/physical-stock/), [Sales Order](https://help.tallysolutions.com/tally-prime/sales-process/sales-order-tally/)
- [GST sales](https://help.tallysolutions.com/tally/gst-sales-tally/), [GST rate and HSN/SAC setup](https://help.tallysolutions.com/set-up-gst-rate-hsn-sac-details/)

Other sources:

- [Tally Solutions business guide: godowns, batches and expiry](https://tallysolutions.com/business-guides/tallyprime-inventory-management-godown-batch-tracking/)
- [Capterra: TallyPrime user reviews](https://www.capterra.com/p/127762/Tally-ERP-9/reviews) (pain points)
