"""
config.py
=========
All the "knobs" for the spending analyzer live here. Edit this file freely —
you don't need to touch any other file to change how things are categorized
or what financial assumptions the tool uses.

Nothing in this file (or this program) sends data anywhere. Everything runs
on your machine against the CSV files in the `statements/` folder.
"""

# ---------------------------------------------------------------------------
# PAY FREQUENCY
# ---------------------------------------------------------------------------
# How often you're paid. Used to (a) help detect paychecks in your bank CSV
# and (b) express savings targets "per pay period".
# One of: "weekly", "biweekly", "semimonthly", "monthly"
PAY_FREQUENCY = "biweekly"

PAY_FREQUENCY_DAYS = {
    "weekly": 7,
    "biweekly": 14,
    "semimonthly": 15,   # approximate, semimonthly isn't evenly spaced
    "monthly": 30,
}

# The tool tries to auto-detect your paycheck by finding recurring deposits
# in your bank (checking) CSV that repeat at roughly your pay frequency.
# If it can't find a confident match (e.g. not enough history, irregular
# income), set your take-home pay per pay period here manually and it will
# be used instead. Leave as None to rely entirely on auto-detection.
MANUAL_NET_INCOME_PER_PAY_PERIOD = None

# ---------------------------------------------------------------------------
# CATEGORY NORMALIZATION
# ---------------------------------------------------------------------------
# Your card issuers already tag most transactions with their own category
# names (e.g. "Phone/Cable", "Travel/ Entertainment"). This maps those
# issuer-specific labels to a single consistent set of categories so spending
# from different cards/banks can be compared apples-to-apples.
#
# Left side: lowercased issuer category text (as it appears in your CSVs)
# Right side: normalized category used everywhere in the report
CATEGORY_MAP = {
    "phone/cable": "Utilities",
    "utilities": "Utilities",
    "health care": "Health",
    "healthcare": "Health",
    "medical": "Health",
    "merchandise": "Shopping",
    "shopping": "Shopping",
    "travel/ entertainment": "Entertainment",
    "travel/entertainment": "Entertainment",
    "entertainment": "Entertainment",
    "travel": "Travel",
    "restaurants": "Dining",
    "dining": "Dining",
    "food & drink": "Dining",
    "groceries": "Groceries",
    "grocery": "Groceries",
    "gas": "Transportation",
    "gasoline": "Transportation",
    "automotive": "Transportation",
    "transportation": "Transportation",
    "home": "Home",
    "home improvement": "Home",
    "insurance": "Insurance",
    "education": "Education",
    "personal care": "Personal Care",
    "professional services": "Professional Services",
    "fees & adjustments": "Fees",
    "fees": "Fees",
    "bills & utilities": "Utilities",
    "payments and credits": "Transfer/Payment",
    "payment/credit": "Transfer/Payment",
    "payments": "Transfer/Payment",
    # Cash App's own "Transaction Type" column (parsers.py sets this as
    # raw_category) uses these exact values for moving money to/from your
    # bank - matched here as a precise fallback alongside the "add cash" /
    # "cash out" keyword rules below, since Cash App's free-text Notes for
    # these don't always literally contain those words.
    "add cash": "Transfer/Payment",
    "cash out": "Transfer/Payment",
    # Investment-statement parsers (parsers.py's parse_fidelity_style /
    # parse_betterment_style) set raw_category to one of these two exact
    # values for a row they're confident represents money genuinely
    # crossing the boundary in or out of the account (a contribution or a
    # withdrawal) - everything else in those statements (trades, dividend
    # reinvestment, interest, market-value changes, fees) isn't imported at
    # all, since none of it is spending or new money.
    "investment contribution": "Savings/Investments",
    "investment withdrawal": "Savings/Investments",
}

# Fallback: if there's no usable issuer category (common for bank/checking
# CSVs), match against the transaction description instead. First match in
# this list wins, so put more-specific keywords above general ones. All
# matching is case-insensitive substring matching.
KEYWORD_RULES = [
    ("netflix", "Subscriptions"),
    ("spotify", "Subscriptions"),
    ("hulu", "Subscriptions"),
    ("disney+", "Subscriptions"),
    ("amazon prime", "Subscriptions"),
    ("google one", "Subscriptions"),
    ("google *", "Subscriptions"),
    ("apple.com/bill", "Subscriptions"),
    ("icloud", "Subscriptions"),
    ("hbo", "Subscriptions"),
    ("youtube premium", "Subscriptions"),
    ("audible", "Subscriptions"),
    ("gym", "Health"),
    ("fitness", "Health"),
    ("pharmacy", "Health"),
    ("cvs", "Health"),
    ("walgreens", "Health"),
    ("doctor", "Health"),
    ("clinic", "Health"),
    ("behavioral hea", "Health"),
    ("dental", "Health"),
    ("grubhub", "Dining"),
    ("doordash", "Dining"),
    ("ubereats", "Dining"),
    ("uber eats", "Dining"),
    ("postmates", "Dining"),
    ("starbucks", "Dining"),
    ("restaurant", "Dining"),
    ("cafe", "Dining"),
    ("coffee", "Dining"),
    ("mcdonald", "Dining"),
    ("chipotle", "Dining"),
    ("whole foods", "Groceries"),
    ("trader joe", "Groceries"),
    ("safeway", "Groceries"),
    ("kroger", "Groceries"),
    ("grocery", "Groceries"),
    ("aldi", "Groceries"),
    ("costco", "Groceries"),
    ("uber", "Transportation"),
    ("lyft", "Transportation"),
    ("septa", "Transportation"),
    ("mta", "Transportation"),
    ("transit", "Transportation"),
    ("parking", "Transportation"),
    # --- Gas ---------------------------------------------------------------
    ("shell", "Gas"),
    ("exxon", "Gas"),
    ("chevron", "Gas"),
    ("bp gas", "Gas"),
    ("mobil", "Gas"),
    ("sunoco", "Gas"),
    ("speedway", "Gas"),
    ("circle k", "Gas"),
    ("arco", "Gas"),
    ("valero", "Gas"),
    ("marathon petro", "Gas"),
    ("gas station", "Gas"),
    ("wawa fuel", "Gas"),
    # --- Car repair / maintenance -------------------------------------------
    ("jiffy lube", "Car Repair"),
    ("midas", "Car Repair"),
    ("pep boys", "Car Repair"),
    ("firestone", "Car Repair"),
    ("meineke", "Car Repair"),
    ("valvoline", "Car Repair"),
    ("auto repair", "Car Repair"),
    ("mechanic", "Car Repair"),
    ("tire", "Car Repair"),
    ("car wash", "Car Repair"),
    # --- Car ownership costs (loan, registration, etc.) ---------------------
    ("dmv", "Car"),
    ("auto loan", "Car"),
    ("car payment", "Car"),
    ("vehicle registration", "Car"),
    # --- Car insurance (only catches an explicit mention - GEICO/Progressive/
    # State Farm etc. also sell home/life policies, so those stay in the
    # generic "Insurance" rule below; reassign manually when you know it's
    # the auto policy) ---------------------------------------------------
    ("car insurance", "Car Insurance"),
    ("auto insurance", "Car Insurance"),
    ("amazon mktpl", "Shopping"),
    ("amazon", "Shopping"),
    ("target", "Shopping"),
    ("walmart", "Shopping"),
    ("best buy", "Shopping"),
    ("xfinity", "Utilities"),
    ("comcast", "Utilities"),
    ("verizon", "Utilities"),
    ("at&t", "Utilities"),
    ("t-mobile", "Utilities"),
    ("electric", "Utilities"),
    ("water bill", "Utilities"),
    ("gas bill", "Utilities"),
    ("rent", "Housing"),
    ("mortgage", "Housing"),
    ("apartments", "Housing"),
    ("insurance", "Insurance"),
    ("geico", "Insurance"),
    ("progressive", "Insurance"),
    ("state farm", "Insurance"),
    ("paypal", "Shopping"),
    ("venmo", "Transfer/Payment"),
    ("zelle", "Transfer/Payment"),
    # "cash app" here matches your BANK statement's line for loading money
    # into Cash App (e.g. "CASH APP*ADD CASH DES:..."), NOT your Cash App
    # export's own rows - see parsers.py's parse_cashapp_style() for why
    # that side doesn't need this rule. Without this, that transfer would
    # get counted as real spending once here AND again when you actually
    # spend it via Cash App/Cash Card - a double-count, the same failure
    # mode a credit-card payment has without its own rule below. If your
    # bank uses different wording for this (check the Review screen for the
    # exact text), adjust or add a line for it here.
    ("cash app", "Transfer/Payment"),
    # "Add Cash" (bank -> Cash App) already gets excluded automatically by
    # its sign after parsing (see parsers.py), so this keyword is really
    # just for a cleaner category label in the ledger rather than a
    # functional necessity. "Cash Out" (Cash App -> bank) is the opposite
    # case and DOES need this: its sign after parsing looks identical to
    # real spending unless explicitly excluded here.
    ("add cash", "Transfer/Payment"),
    ("cash out", "Transfer/Payment"),
    ("credit card payment", "Transfer/Payment"),
    ("card payment - thank you", "Transfer/Payment"),
    ("internet payment - thank you", "Transfer/Payment"),
    ("autopay", "Transfer/Payment"),
    # --- Savings / investment transfers -------------------------------------
    ("betterment", "Savings/Investments"),
    ("wealthfront", "Savings/Investments"),
    ("vanguard", "Savings/Investments"),
    ("fidelity", "Savings/Investments"),
    ("schwab", "Savings/Investments"),
    ("robinhood", "Savings/Investments"),
    ("acorns", "Savings/Investments"),
    ("coinbase", "Savings/Investments"),
    ("401k", "Savings/Investments"),
    ("ira contribution", "Savings/Investments"),
    ("brokerage", "Savings/Investments"),
    # --- Credit-card payments made FROM the bank/checking account ---------
    # These show up on the *bank* statement (not the card statement) as ACH
    # transfer lines, using each issuer's own transfer code. They're money
    # moving to pay off a card, not new spending, so without a rule here
    # they fall through to "Uncategorized" and get flagged as false
    # "large purchases" once they cross LARGE_TRANSACTION_REVIEW_THRESHOLD.
    # Add a line here for any other card you pay from this same bank
    # account - check overrides.csv or the Review table for the exact
    # wording your bank uses if a payment still isn't being caught.
    ("capital one des:crcardpmt", "Transfer/Payment"),   # Capital One card - autopay
    ("capital one des:online pmt", "Transfer/Payment"),  # Capital One card - manual one-time payment
    ("discover des:e-payment", "Transfer/Payment"),      # Discover card payment
    ("atm withdrawal", "Cash Withdrawal"),
    ("interest payment", "Interest/Fees"),
    ("late fee", "Interest/Fees"),
    ("service fee", "Interest/Fees"),
    ("overdraft", "Interest/Fees"),
]

FALLBACK_CATEGORY = "Uncategorized"

# The full list of categories offered in the report's "fix this transaction"
# dropdown. Built automatically from everything above, plus a few extra
# categories people commonly want for one-time/large purchases. Add your own
# here if you want them selectable without typing a custom name.
EXTRA_SELECTABLE_CATEGORIES = [
    "Home Purchase / Down Payment",
    "Home Improvement",
    "Moving Expenses",
    "Wedding",
    "Vehicle Purchase",
    "Gift Given",
    "Charitable Donation",
    "Taxes",
    "Childcare",
    "Pet Care",
]
ALL_CATEGORIES = sorted(set(
    list(CATEGORY_MAP.values())
    + [c for _, c in KEYWORD_RULES]
    + EXTRA_SELECTABLE_CATEGORIES
    + [FALLBACK_CATEGORY]
))

# ---------------------------------------------------------------------------
# TRANSACTION REVIEW / MANUAL CORRECTIONS
# ---------------------------------------------------------------------------
# The report includes an editable review table for Uncategorized transactions
# and any single transaction at or above this amount (large one-off purchases
# - e.g. a house down payment - are the main reason "monthly average" numbers
# get thrown off, since they get averaged in as if they repeat every month).
# From that table you can reassign a category and/or mark a transaction as a
# one-time purchase to exclude from spending totals, then download an
# `overrides.csv` file. Drop it in this same folder (next to main.py) and
# re-run the tool - your corrections are re-applied automatically every run.
LARGE_TRANSACTION_REVIEW_THRESHOLD = 500.00
OVERRIDES_FILENAME = "overrides.csv"

# ---------------------------------------------------------------------------
# RECURRING BILLS (More Monies game)
# ---------------------------------------------------------------------------
# A correctly-categorized recurring bill (a mortgage/rent payment, etc.) is
# still >= LARGE_TRANSACTION_REVIEW_THRESHOLD every time it charges, so
# without this it would reappear in Sort Transactions forever. The Sorter's
# "🔁 This is a normal recurring bill" action adds an entry here (merchant +
# a representative amount) so every current and future matching charge is
# skipped from the review queue - saved to RECURRING_ALLOWLIST_FILENAME,
# next to main.py.
RECURRING_BILL_AMOUNT_TOLERANCE = 0.10
RECURRING_ALLOWLIST_FILENAME = "recurring_bills.json"

# ---------------------------------------------------------------------------
# DISMISSED RECONCILIATIONS (More Monies game)
# ---------------------------------------------------------------------------
# The Reconcile Refunds screen's "✕ Not a match" action - a suggested
# charge/credit pair that isn't actually the same transaction - is saved
# here (as the pair of transactions, identified the same way overrides.csv
# identifies a row) so that specific pair never gets suggested again, next
# to main.py.
DISMISSED_RECONCILIATIONS_FILENAME = "dismissed_reconciliations.json"

# ---------------------------------------------------------------------------
# SHARED EXPENSES (More Monies game)
# ---------------------------------------------------------------------------
# When a transaction is marked "shared" (a household/partner expense), only
# your share of it - this percentage by default - counts toward your
# personal spending totals, budgets, and savings projections. Editable per
# transaction in the game; this is just the starting suggestion.
DEFAULT_SPLIT_PERCENT = 50.0

# ---------------------------------------------------------------------------
# TRANSFERS / PAYMENTS TO EXCLUDE FROM SPENDING TOTALS
# ---------------------------------------------------------------------------
# Credit-card payments made from your checking account, and the matching
# "payment received" line on the card statement, are the SAME money moving
# between your own accounts, not new spending. If both are counted, spending
# gets double-counted. Anything categorized as "Transfer/Payment" (see
# CATEGORY_MAP / KEYWORD_RULES above) is excluded from spending totals and
# shown separately in the report instead.
TRANSFER_CATEGORY = "Transfer/Payment"

# Money moved into savings or investments (a brokerage transfer, a 401k/IRA
# contribution, buying crypto, etc.) isn't spending either - counting it as
# spending would make saving MORE look like spending MORE, which is
# backwards. Anything categorized as "Savings/Investments" is excluded from
# spending totals the same way Transfer/Payment is, while still showing up
# normally in the transaction ledger.
SAVINGS_CATEGORY = "Savings/Investments"

# account_type used for true investment accounts (a 401k/brokerage/robo-
# advisor statement - parsers.py's parse_fidelity_style/parse_betterment_
# style) - kept distinct from "bank" specifically so a recurring 401k
# contribution never gets scanned by detect_income() as if it were a
# paycheck (detect_income only looks at account_type == "bank").
INVESTMENT_ACCOUNT_TYPE = "investment"

# ---------------------------------------------------------------------------
# ESSENTIAL VS DISCRETIONARY
# ---------------------------------------------------------------------------
# Used to separate "needs" from "wants" in the savings-plan calculation.
# Anything not listed here is treated as discretionary by default.
ESSENTIAL_CATEGORIES = {
    "Housing", "Utilities", "Groceries", "Health", "Insurance",
    "Transportation", "Education", "Interest/Fees",
    "Gas", "Car", "Car Insurance",
}

# ---------------------------------------------------------------------------
# SUBSCRIPTION DETECTION
# ---------------------------------------------------------------------------
# A merchant is flagged as a likely subscription if it charges a similar
# amount repeatedly at a roughly regular interval.
SUBSCRIPTION_MIN_OCCURRENCES = 2      # must appear at least this many times
SUBSCRIPTION_AMOUNT_TOLERANCE = 0.10  # amounts within +/-10% count as "same"
SUBSCRIPTION_INTERVAL_WINDOWS = {     # (min_days, max_days): label
    (5, 9): "Weekly",
    (25, 35): "Monthly",
    (85, 95): "Quarterly",
    (355, 375): "Annual",
}

# ---------------------------------------------------------------------------
# SAVINGS PLAN
# ---------------------------------------------------------------------------
# General rule-of-thumb target: save this fraction of take-home (net) income.
# 20% is a commonly cited default (from the "50/30/20" budgeting guideline)
# -- adjust to your own goals. This is a heuristic, not financial advice.
SAVINGS_RATE_TARGET = 0.20

# Discretionary categories flagged first when suggesting cuts, ordered by
# how "cuttable" they typically are (most -> least). Categories not listed
# are still considered, just after these.
CUT_PRIORITY_CATEGORIES = [
    "Subscriptions", "Dining", "Entertainment", "Shopping",
    "Personal Care", "Travel",
]

# ---------------------------------------------------------------------------
# BUDGETS (More Monies game)
# ---------------------------------------------------------------------------
# Your per-category monthly budgets live in BUDGETS_FILENAME, next to
# main.py - not here. This file only holds the *starting suggestion* used
# the very first time a category shows up with no saved budget yet (see
# budgets.default_budgets): it's set to that category's monthly average,
# rounded up to a friendly number, so nothing reads as "over budget" until
# you actually tighten it in the Set Budgets screen.
BUDGETS_FILENAME = "budgets.json"

# ---------------------------------------------------------------------------
# SAVINGS PROJECTIONS (More Monies game)
# ---------------------------------------------------------------------------
# Starting values for the "Savings Goals & Projections" screen's sliders.
# Nothing here is a return guarantee - it's just where the sliders start;
# the player can drag them to whatever they want to model.
DEFAULT_ANNUAL_RETURN_RATE = 0.06   # 6%/yr, a commonly-cited long-run average
PROJECTION_YEARS_DEFAULT = 10

# ---------------------------------------------------------------------------
# CATEGORY ICONS (More Monies game)
# ---------------------------------------------------------------------------
# A small emoji per category, used for the folder icons in the Transaction
# Sorter minigame and throughout the report. Anything not listed here (e.g.
# a custom category you typed into the review dropdown) just gets FALLBACK_ICON.
CATEGORY_ICONS = {
    "Utilities": "💡",
    "Health": "🩺",
    "Shopping": "🛍️",
    "Entertainment": "🎮",
    "Travel": "✈️",
    "Dining": "🍔",
    "Groceries": "🛒",
    "Transportation": "🚗",
    "Home": "🏠",
    "Insurance": "🛡️",
    "Education": "🎓",
    "Personal Care": "💇",
    "Professional Services": "💼",
    "Fees": "🧾",
    "Transfer/Payment": "🔁",
    "Subscriptions": "📺",
    "Housing": "🏡",
    "Cash Withdrawal": "💵",
    "Interest/Fees": "📉",
    "Uncategorized": "❓",
    "Home Purchase / Down Payment": "🔑",
    "Home Improvement": "🔨",
    "Moving Expenses": "📦",
    "Wedding": "💍",
    "Vehicle Purchase": "🚙",
    "Gift Given": "🎁",
    "Charitable Donation": "❤️",
    "Taxes": "🧾",
    "Childcare": "🧸",
    "Pet Care": "🐾",
    "Car": "🚘",
    "Car Repair": "🔧",
    "Gas": "⛽",
    "Car Insurance": "🛡️",
    "Savings/Investments": "📈",
}
FALLBACK_ICON = "📁"

# The folder tiles shown by default in the Transaction Sorter minigame (the
# rest of ALL_CATEGORIES is still reachable via the "Other..." folder there).
# Keep this reasonably short - it's meant to cover the categories you'll
# assign most often, not the full list.
SORTER_PRIMARY_CATEGORIES = [
    "Dining", "Groceries", "Gas", "Car", "Car Repair", "Car Insurance",
    "Transportation", "Shopping", "Entertainment", "Subscriptions",
    "Utilities", "Health", "Housing", "Personal Care", "Travel", "Insurance",
    "Savings/Investments", "Fees",
]

# ---------------------------------------------------------------------------
# CUSTOM CATEGORIES (More Monies game)
# ---------------------------------------------------------------------------
# Categories you've added yourself from inside the game (the "+ Add new
# category" option) are saved here, next to main.py, as a plain JSON list -
# open it in a text editor any time. They're merged into the category list
# on every run.
CUSTOM_CATEGORIES_FILENAME = "custom_categories.json"

# ---------------------------------------------------------------------------
# SORT TRANSACTIONS FOLDER LAYOUT (More Monies game)
# ---------------------------------------------------------------------------
# Your customized folder order in the Sorter - which categories show up as
# quick-tap tiles vs in the "Other…" dropdown, and in what order - saved
# here, next to main.py, once you've rearranged anything via "✏️ Edit
# Folders". Falls back to SORTER_PRIMARY_CATEGORIES above until then.
CATEGORY_LAYOUT_FILENAME = "category_layout.json"

# ---------------------------------------------------------------------------
# MUSIC (More Monies game)
# ---------------------------------------------------------------------------
# Optional background music files, looked for in a "music" folder next to
# main.py and copied into output/ alongside the report if present (missing
# entirely is fine - the game just plays without music). MENU_MUSIC_FILENAME
# plays on the main menu, GAME_MUSIC_FILENAME plays on every other screen.
MENU_MUSIC_FILENAME = "menu_theme.mp3"
GAME_MUSIC_FILENAME = "game_theme.mp3"

# ---------------------------------------------------------------------------
# SUBSCRIPTION GROUPING (More Monies game)
# ---------------------------------------------------------------------------
# When a subscription's billing descriptor changes (a new payment processor,
# a rebrand, etc.) it can show up as two separate merchants even though it's
# really the same subscription with a price change. The Money Leaks screen
# lets you manually merge two detected subscriptions together; that grouping
# is saved here, next to main.py, as a JSON list of merchant-name groups.
SUBSCRIPTION_GROUPS_FILENAME = "subscription_groups.json"
