# More Monies

Analyzes your bank/credit card CSV exports locally and turns them into a
retro arcade-style game: sort transactions into category folders, set a
budget per category, browse every transaction, watch an interactive
spending chart, and play with a savings-projection slider. **Nothing
leaves your machine** — there are no network calls anywhere in this code,
and the local server it runs only ever listens on `127.0.0.1` (your own
machine, not your network).

## What it currently reads

Auto-detects these export formats by their column headers (column *order*
doesn't matter — only which columns are present, so a reordered export
from the same issuer still matches):
- Amex/Capital-One-style: `Transaction Date, Posted Date, Card No., Description, Category, Debit, Credit`
  — separate Debit/Credit columns; `debit - credit` gives the right sign
  (positive = spend, negative = refund/credit) regardless of which column
  has the value on a given row.
- Chase-style: `Transaction Date, Post Date, Description, Category, Type, Amount, Memo`
- Discover-style: `Trans. Date, Post Date, Description, Amount, Category`
- Bank/checking statement: `Date, Description, Amount, Running Bal.` (with a summary preamble above it)
- Cash App activity report: `Date, Transaction ID, Transaction Type, Currency, Amount, Fee, Net Amount, Asset Type, Asset Price, Asset Amount, Status, Notes, Name of sender/receiver, Account`
  — see "Cash App and other connected accounts" below for how this avoids
  double-counting spending if you also import the bank account it's linked to.
- Fidelity "Account History" export: `Run Date, Account, Action, Symbol, Description, Type, Price ($), Quantity, Commission ($), Fees ($), Accrued Interest ($), Amount ($), Settlement Date`
- Betterment activity export: `Date, Account, Description, Amount, Security, Status`
  — see "Investment accounts" below for how these two are handled
  differently from a card/bank statement.

If a future export from a new institution doesn't match, the tool will
print a warning and skip that file rather than fail silently or guess
wrong. To add support for a new format, add a `parse_*` function in
`parsers.py` following the existing examples. If a Capital One (or any
other) export still isn't recognized, the column names themselves are
probably different from what's listed above — open the CSV, copy its
exact header row, and share it so exact support can be added.

## One-time setup (Windows, cmd.exe)

1. Install Python 3.10+ from python.org if you don't already have it
   (check "Add python.exe to PATH" during install).
2. Open `cmd.exe`, navigate to this folder, and install the one required
   package (matplotlib is no longer needed — the game renders its own
   charts in the browser):

   ```
   cd path\to\spending_analyzer
   pip install pandas
   ```

## Running it

1. Put your CSV exports in the `statements` folder (a few sample ones are
   already there from your upload — replace/add to them with your full
   export history for a real analysis; more months = better subscription
   and income detection).
2. Run:

   ```
   python main.py
   ```

3. Your browser should open automatically to something like
   `http://127.0.0.1:8765/spending_report.html` — that's More Monies,
   served locally by a tiny built-in server so autosave works (see below).
   If it doesn't open automatically, copy the printed URL into your browser.
4. Leave the `cmd.exe` window open while you play — that's what's running
   the local server. Press **Ctrl+C** in it when you're done.

To point it at a different folder of CSVs instead of `statements`:
```
python main.py "C:\path\to\your\exports"
```

### Playing without the server (double-clicking the HTML file)

You can still just double-click `output\spending_report.html` to browse
it — everything works except autosave (the Settings screen will show
"not connected"). Use the **Export overrides.csv** / **Export budgets.json**
buttons there instead, and drop those files into this folder next to
`main.py` before re-running.

## The game

- **🗂️ Sort Transactions** — anything Uncategorized, or any single charge
  at/above `LARGE_TRANSACTION_REVIEW_THRESHOLD` (config.py, default $500 —
  this is where a one-off purchase like a house down payment usually
  shows up), lands in a queue. Each row is tagged with *why* it's there -
  **❓ Uncategorized** or **💰 Large charge** - since a big recurring bill
  that's already correctly categorized still shows up here (it's still
  worth a first glance), and looks different from something that actually
  needs a category. **Drag a transaction straight onto a category folder**
  to file it (works with touch too), or tap it first to set flags before
  assigning:
  - tick **"one-time purchase"** if it's not recurring spending (a down
    payment, a wedding, moving costs, etc. — excludes it from monthly
    averages and the savings plan so it doesn't get counted as if it
    repeats every month);
  - tick **"shared household expense"** for anything split with a
    partner/roommate and set your share % (defaults to 50) — only your
    share counts toward your totals/budgets/projections from then on, the
    full charged amount is still what's shown in the ledger;
  - tick **"cancelled trip"** with an optional note, for a trip expense
    that fell through (purely a notation — doesn't change any totals);
  - tap the category folder it belongs in to file it. If a large charge is
    *already* correctly categorized and is a normal recurring bill (rent,
    a mortgage, a Zelle payment to a landlord, etc.), use **"🔁 This is a
    normal recurring bill"** instead of a folder — it and every future
    charge like it (same merchant, similar amount) stops showing up here
    for good, instead of coming back every single month.

  If the same thing shows up over and over (the same recurring bill,
  logged separately each month with a different confirmation number in
  the description), each of those rows gets a **🔁 &times;N** badge -
  tap the badge (or tap a row normally first, then tap **"Select all N
  like this one"** in the panel) to select every copy at once and set the
  flags/category once for all of them, instead of tapping through each
  individually.

  For any other mix of transactions - not duplicates, just several you
  want to file the same way - tap **"☑️ Select Multiple"** above the
  list, tap each one you want (a checkbox appears), then tap a folder to
  sort them all together in one action. Tap it again (or finish sorting)
  to go back to the normal one-at-a-time flow.

  Tap **"✏️ Edit Folders"** below the folder grid (or from Settings) to
  rearrange it - move your most-used categories to the top with the
  &#9650;/&#9660; buttons, or move ones you rarely need into the
  "Other…" dropdown and back. Saved to `category_layout.json`; a brand
  new category (yours or a default one you haven't touched) always lands
  in "Other…" until you pin it.

  Every action here autosaves instantly.
- **📒 All Transactions** — every transaction, searchable, sortable, and
  filterable by category, with an inline category dropdown (including
  "➕ Add new category…") and three flag toggles on every row: 🧾 one-time,
  🤝 shared (asks for your share %), ✈️ cancelled trip (optional note) —
  same effect as setting them in the Sorter, just retroactively on any
  transaction, not only the ones that showed up in the review queue.
- **🎯 Set Budgets** — a slider (and a type-in box) per category, with a
  live progress meter against your actual monthly average. Autosaves to
  `budgets.json`.
- **📊 View Spending** — an interactive month-by-month stacked bar chart
  (tap a bar to see the category breakdown for that month) plus a
  category leaderboard — tap a category to expand its last 12 months, then
  tap **"🧾 View N Transactions"** to drill into the individual
  transactions behind that total (newest first, capped at 20 with a link
  to see the rest in All Transactions). Tapping any one of them jumps
  straight to it in All Transactions, ready to edit.
- **🌱 Savings Projections** — sliders for monthly contribution, expected
  annual return, years, and starting balance, with a live compound-growth
  chart. Defaults the monthly-save slider to your recommended savings
  amount, but you can drag it to whatever you want to model.
- **🕵️ Money Leaks** — detected subscriptions and suggested cuts (a
  snapshot from your last `python main.py` run — re-run after a lot of
  re-sorting to refresh it). If a subscription's price changes under the
  *same* billing name, it's split out into a price history automatically
  (with a "▲ price up" badge and today's real price used for the annual
  cost) — no action needed. If a subscription's billing name itself
  changed (a new payment processor, a rebrand) so it shows up as two
  separate entries, tap **🔗 Merge Subscriptions**, select both, and merge
  them into one combined price history; saved to
  `subscription_groups.json`. **🔓 Ungroup** on a merged entry undoes it
  (takes effect next `python main.py` run).
- **🔄 Reconcile Refunds** — finds charges that were later credited back
  (a cancelled trip, a returned item) by looking for a charge and a later
  credit within about 4 months of each other for a similar amount, and
  presents each possible pair for you to confirm — drag the credit card
  onto its charge card, or tap **✅ Confirm Match**. Confirmed pairs are
  both excluded from spending/budgets/projections together, since they net
  out to $0 (the charge doesn't just sit there looking like real spending
  you never got back). This is a heuristic suggestion, not automatic — a
  pair only affects your numbers once you confirm it. If a suggested pair
  isn't actually related (two unrelated transactions that just happen to
  be a similar amount), tap **✕ Not a Match** — that exact pair is saved
  to `dismissed_reconciliations.json` and won't be suggested again.
- **⚙️ Settings** — autosave connection status, the manual export
  fallback buttons, and **➕ Add Category** to register a new category
  without needing a transaction to assign it to.

Any screen with a category picker also has an **"➕ Add new category…"**
option — type a name and it's saved to `custom_categories.json` and
available everywhere from then on.

Coins in the top bar are just for fun (sorting a transaction or setting a
budget earns some) — they're stored in your browser only and don't affect
your actual data.

## Output files (in `output\`)

- `spending_report.html` — the game itself, a single self-contained file
- `transactions_categorized.csv` — every transaction with its assigned
  category; open in Excel to spot-check
- `category_summary.csv` — total spend per category

## Your saved corrections and budgets (next to `main.py`)

- `overrides.csv` — every category correction, one-time-purchase flag,
  shared-expense split, and cancelled-trip note you've made, autosaved as
  you play (or exported manually — see above). Plain 11-column CSV,
  editable by hand if you want.
- `budgets.json` — your per-category monthly budgets, same deal. A plain
  `{"Category": amount}` object.
- `subscription_groups.json` — any subscriptions you've manually merged in
  Money Leaks. A JSON list of merchant-name groups.
- `custom_categories.json` — any categories you've added yourself. A plain
  JSON list of names.
- `recurring_bills.json` — recurring bills you've told the Sorter to stop
  flagging (the "🔁 This is a normal recurring bill" action). A JSON list
  of `{merchant, amount, label}` entries.
- `dismissed_reconciliations.json` — pairs you've told Reconcile Refunds
  aren't actually related. A JSON list of transaction-identity pairs.
- `category_layout.json` — your customized Sort Transactions folder order
  (the "✏️ Edit Folders" screen). A plain `{"pinned": [...], "other": [...]}`
  object.

All seven are re-applied automatically every time you run `python main.py`,
and all are yours to back up, edit by hand, or delete if you want to start
over.

**Updating to a newer version of this tool:** copy these files from your
old `spending_analyzer` folder into the new one before your first
`python main.py` run there. They're the same plain CSV/JSON either way -
new versions add columns/fields with safe defaults rather than requiring a
different format, so older saved files keep working as new features get
added. Your `statements/` CSVs carry over the same way.

## Customizing how it categorizes / calculates things

Everything tunable lives in `config.py` with comments explaining each
setting:
- `CATEGORY_MAP` / `KEYWORD_RULES` — how transactions get categorized.
  If something lands in "Uncategorized" or the wrong bucket, add a keyword
  rule for that merchant.
- `PAY_FREQUENCY` — how often you're paid (affects the savings-per-period
  number).
- `MANUAL_NET_INCOME_PER_PAY_PERIOD` — if auto-detection of your paycheck
  from the bank CSV doesn't find a confident match (common with limited
  transaction history), set your take-home pay here directly.
- `ESSENTIAL_CATEGORIES` — which categories count as "needs" vs "wants"
  for the savings-plan math.
- `SAVINGS_RATE_TARGET` — the % of income the plan aims to save (defaults
  to 20%, a common general guideline — adjust to your own goal).
- `SUBSCRIPTION_*` settings — how aggressively recurring charges get
  flagged as subscriptions.
- `SORTER_PRIMARY_CATEGORIES` — the folders shown by default in Sort
  Transactions (the rest of the categories are one tap away via "Other…").
- `CATEGORY_ICONS` — the emoji shown next to each category.
- `SAVINGS_CATEGORY` — the category name (default "Savings/Investments")
  treated as money set aside rather than spent - see below.

## Tracing subscriptions back to a card (to cancel them)

The **Money Leaks** screen's subscriptions list shows exactly which
account/card and which statement file each recurring charge was found on,
so you know exactly where to go cancel it.

## Cash App and other connected accounts

If you import both a bank account and a linked wallet/app it funds (Cash
App, Venmo, etc.), the same dollar can show up twice: once as "money sent
to Cash App" on your bank statement, and again as whatever you actually
spent it on once it's there. Counted as spending both times, it looks
like double what you actually spent.

This is handled automatically, the same way a credit-card payment already
is (see below): the bank-side transfer out ("CASH APP\*ADD CASH...",
matched by the `cash app` keyword rule in `config.py`) is categorized as
Transfer/Payment and excluded from spending. Cash App's own record of that
same money arriving is *also* excluded, automatically, since Cash App
reports it as a credit rather than a charge. Only what you actually spend
through Cash App - a real purchase, a payment to someone - counts, once.

A payment to another person (splitting a bill, paying someone back) is
left Uncategorized rather than guessed at, since whether that's really
"spending" depends on what it was for - it'll land in Sort Transactions to
categorize, mark as a shared expense, or exclude, whichever fits. If your
bank labels a Cash App transfer with different wording than `cash app`,
check Sort Transactions for the exact text and add a line for it to
`KEYWORD_RULES` in `config.py`, right next to the existing one - same idea
as the Venmo/Zelle rules already there.

## Investment accounts

A brokerage or 401k export (Fidelity, Betterment) is a full trade-level
activity log, not a spending statement - most of it (buying/selling a
fund, dividends, interest, market-value swings, fees) happens *inside*
the account and isn't spending, new savings, or a decision to make. So
none of it is treated as a transaction at all: investment activity is
set aside from everything else the moment it's read, before Sort
Transactions, All Transactions, or Reconcile Refunds ever see it - it
never needs sorting, never shows up in a search, never gets suggested as
a reconciliation match. Only its *totals* feed the game, on the Savings
Projections screen.

- Fidelity's export has its own `Action` column that says clearly what
  each row is; only rows confidently identified as a contribution (a
  401k contribution, a payroll-deducted ESPP credit) or a withdrawal
  count toward the total - trades, dividends, interest, market-value
  changes, and fees are excluded from the total, not just from sorting,
  since none of them are real money moving in or out.
- Betterment's export doesn't separate "new money" from "internal trade"
  as clearly (a "Trade Activity" row could be either) - rather than
  guess wrong, or ask you to sort something that was never meant to be
  sorted, those rows are still counted toward the total (the alternative
  is silently under-reporting your real investment activity), just
  without pretending to know which specific type they are.
- One file can contain several sub-accounts (a 401k next to a personal
  brokerage, or separate custodial accounts) - each is tracked under its
  actual account name from the statement, not just the filename.
- Investment activity never feeds income detection, regardless of how
  regular/paycheck-like a contribution looks (`account_type` is
  `investment`, not `bank` - detect_income() only ever looks at `bank`).

**Savings Projections** shows a "💼 From your investment statements" card
with the total in/out and a $/mo average, and the **Starting Balance
slider defaults to that net total** instead of $0 - a real starting
point instead of nothing. It's still not a substitute for your real
current balance, though: neither Fidelity's nor Betterment's activity
export includes a running total or your investment *growth*, so if you
know your real balance is different (it almost certainly is, once
growth is counted), just drag the slider to it. Auto-deriving a real
rate of return from partial transaction history was left out on purpose
too - it's a genuinely fiddly calculation to get right and easy to get
subtly wrong in a way that looks confidently correct. The Expected
Annual Return slider is yours to set.

## Music

Drop `menu_theme.mp3` (plays on the main menu) and/or `game_theme.mp3`
(plays on every other screen) into a `music` folder next to `main.py`,
and `python main.py` copies whichever ones it finds into `output\` and
wires them up automatically - missing either (or both) is fine, the game
just plays without that track. Browsers won't autoplay audio until you've
actually clicked/tapped something on the page once (a standard browser
policy, not a bug), so the very first tap on a fresh load starts it. The
🔊/🔇 button in the top bar mutes/unmutes (remembered in this browser only
- it's a local preference, not something that needs autosaving); it's
hidden automatically if no music files were found at generation time.

## How the numbers are calculated (so you can sanity-check them)

- **Spending totals** exclude credit-card payments made from your bank
  account and "payment received" lines on card statements — those are
  the same money moving between your own accounts, not new spending, so
  counting both would double-count.
- **"Savings/Investments"** transactions (a brokerage transfer, a 401k
  contribution, buying crypto, etc.) are excluded from spending totals the
  same way — putting money away isn't spending it, and counting it as
  spending would make saving more look like spending more, working
  against the point of the tool. It still shows up normally in the
  transaction ledger, just not in spending/budget/projection math.
- **Income** is auto-detected by finding deposits in your bank CSV that
  repeat at roughly your stated pay frequency with a similar amount. This
  needs several months of history in your bank CSV to be confident. If it
  says "low confidence" or isn't detected, add more history or set
  `MANUAL_NET_INCOME_PER_PAY_PERIOD` in `config.py`.
- **Subscriptions** are merchants charging a similar amount at a regular
  interval (weekly/monthly/quarterly/annual).
- **Savings target** = 20% of estimated monthly take-home income (adjustable),
  capped at whatever is actually left over after your current spending —
  it won't recommend saving money you don't have.
- Most of the game (spending totals, the chart, budgets, projections)
  recomputes live in your browser as you sort/budget, so it's always
  current. Income detection and the subscriptions/cuts scan are the
  exception — those are a snapshot from your last `python main.py` run.

This is a rule-based, heuristic tool, not a licensed financial advisor —
treat its budgets, cut suggestions, and projections as a starting point
to review, not a final answer.
