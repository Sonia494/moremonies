"""
parsers.py
==========
Reads raw CSV exports from different banks/card issuers and converts each
one into a common table (a pandas DataFrame) with these columns:

    date          - transaction date (datetime)
    description   - merchant / transaction description (str)
    amount        - POSITIVE = money out (spending), NEGATIVE = money in
                    (income/refund/deposit). This sign convention is used
                    consistently everywhere else in the program.
    raw_category  - category as reported by the issuer, if any ('' if none)
    account       - which account this came from (derived from filename)
    account_type  - 'card', 'bank', or 'investment'
    source_file   - original filename, for traceability

Formats are auto-detected from the header row, so you can drop in new
exports later without editing anything, AS LONG AS the header matches one
of the known signatures below. If your bank uses a format that doesn't
match, add a new `parse_*` function following the existing examples and
register its header signature in `FORMAT_SIGNATURES`.
"""

import csv
import os
import re
import pandas as pd

import config


NORMALIZED_COLUMNS = [
    "date", "description", "amount", "raw_category",
    "account", "account_type", "source_file",
]


def _account_name_from_filename(path):
    """Derive a human-readable account label from the filename."""
    base = os.path.splitext(os.path.basename(path))[0]
    # strip common noise like trailing batch codes, dates
    base = re.sub(r"[_\-]?\d{4}[_\-]?\d{2}[_\-]?\d{2}", "", base)
    base = re.sub(r"[_\-]?4C$", "", base, flags=re.IGNORECASE)
    base = base.replace("_", " ").replace("-", " ").strip()
    return base if base else os.path.basename(path)


def _read_header_row(path, max_scan_lines=15):
    """
    Some exports (e.g. bank statements) have a preamble of summary lines
    before the actual transaction table starts. Scan the first N lines to
    find the row that looks like a real header, and return (header_index,
    header_fields).
    """
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        rows = []
        for i, row in enumerate(reader):
            rows.append(row)
            if i >= max_scan_lines:
                break

    # Pulled from FORMAT_SIGNATURES (defined below, once the module has
    # finished loading) rather than a separate hardcoded list here, so a
    # new format only ever needs adding in one place.
    known_headers = [signature for signature, _ in FORMAT_SIGNATURES]

    for i, row in enumerate(rows):
        normalized = [c.strip().lower() for c in row]
        for known in known_headers:
            # Order-independent: some issuers (Capital One in particular)
            # export the same columns in a different order, or with Debit/
            # Credit swapped, depending on the export tool/date. Matching by
            # the *set* of column names (not their sequence) is more robust
            # to that than requiring an exact left-to-right match.
            if set(normalized) == set(known):
                return i, row
    return None, None


def _parse_amount(val):
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace("$", "")
    if s == "" or s.lower() == "nan":
        return None
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1]
    try:
        num = float(s)
    except ValueError:
        return None
    return -num if neg else num


def parse_amex_style(path, header_idx):
    """Columns: Transaction Date, Posted Date, Card No., Description, Category, Debit, Credit

    This is also the format Capital One's own CSV export uses (same column
    set, sometimes in a different order or with Debit/Credit swapped left-
    to-right - _read_header_row()/parse_file() match by column-name SET, not
    position, so that doesn't matter). Debit/Credit are separate columns
    here rather than one signed Amount column; debit - credit gives the
    correct sign (positive = money out/spend, negative = money in/refund)
    regardless of which of the two columns actually has a value on a given
    row."""
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["Transaction Date"], errors="coerce")
    out["description"] = df["Description"].fillna("").astype(str).str.strip()
    debit = df["Debit"].apply(_parse_amount).fillna(0)
    credit = df["Credit"].apply(_parse_amount).fillna(0)
    out["amount"] = debit - credit  # positive = spend, negative = credit/refund
    out["raw_category"] = df["Category"].fillna("").astype(str).str.strip()
    out["account"] = _account_name_from_filename(path)
    out["account_type"] = "card"
    out["source_file"] = os.path.basename(path)
    return out


def parse_chase_style(path, header_idx):
    """Columns: Transaction Date, Post Date, Description, Category, Type, Amount, Memo"""
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["Transaction Date"], errors="coerce")
    out["description"] = df["Description"].fillna("").astype(str).str.strip()
    amt = df["Amount"].apply(_parse_amount)
    out["amount"] = -amt  # Chase: negative = spend -> flip so positive = spend
    out["raw_category"] = df["Category"].fillna("").astype(str).str.strip()
    out["account"] = _account_name_from_filename(path)
    out["account_type"] = "card"
    out["source_file"] = os.path.basename(path)
    return out


def parse_discover_style(path, header_idx):
    """Columns: Trans. Date, Post Date, Description, Amount, Category"""
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["Trans. Date"], errors="coerce")
    out["description"] = df["Description"].fillna("").astype(str).str.strip()
    out["amount"] = df["Amount"].apply(_parse_amount)  # already positive = spend
    out["raw_category"] = df["Category"].fillna("").astype(str).str.strip()
    out["account"] = _account_name_from_filename(path)
    out["account_type"] = "card"
    out["source_file"] = os.path.basename(path)
    return out


def parse_bank_statement_style(path, header_idx):
    """Columns: Date, Description, Amount, Running Bal. (with a preamble above)

    Some issuers leave the Description field unquoted in this export, so a
    literal comma inside a merchant name (e.g. "SOME STORE, LLC") produces a
    row with more than 4 fields and breaks pandas' C parser. We read the
    file with csv.reader instead and, for any row with extra fields, merge
    the surplus back into the Description column (fields 1 .. -2), keeping
    the first field as Date and the last two as Amount / Running Bal.
    """
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        rows = list(reader)

    rows = rows[header_idx:]
    header, data_rows = rows[0], rows[1:]
    n_cols = len(header)

    fixed_rows = []
    for row in data_rows:
        if not row or all(c.strip() == "" for c in row):
            continue
        if len(row) == n_cols:
            fixed_rows.append(row)
        elif len(row) > n_cols:
            # collapse the extra comma-split pieces back into Description
            extra = len(row) - n_cols
            merged_description = ",".join(row[1:2 + extra])
            fixed_row = [row[0], merged_description] + row[2 + extra:]
            fixed_rows.append(fixed_row)
        else:
            # short row (e.g. trailing blank) - pad and let downstream
            # NaN/dropna handling deal with it
            fixed_rows.append(row + [""] * (n_cols - len(row)))

    df = pd.DataFrame(fixed_rows, columns=[c.strip() for c in header])
    df.columns = [c.strip() for c in df.columns]
    df = df[df["Date"].astype(str).str.strip().str.lower() != "date"]
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["Date"], errors="coerce")
    out["description"] = df["Description"].fillna("").astype(str).str.strip()
    amt = df["Amount"].apply(_parse_amount)
    out["amount"] = -amt  # bank: positive = deposit -> flip so positive = spend
    out["raw_category"] = ""  # bank exports usually have no category
    out["account"] = _account_name_from_filename(path)
    out["account_type"] = "bank"
    out["source_file"] = os.path.basename(path)
    # drop the synthetic "beginning balance" row (no real amount)
    out = out[out["amount"].notna()]
    return out


def parse_cashapp_style(path, header_idx):
    """Columns: Date, Transaction ID, Transaction Type, Currency, Amount, Fee,
    Net Amount, Asset Type, Asset Price, Asset Amount, Status, Notes,
    Name of sender/receiver, Account

    Cash App's "Net Amount" already folds in any fee, and its sign
    convention matches Chase's (negative = money out/spend), so
    `-Net Amount` gives our positive-means-spend convention directly.

    On preventing double-counted spending when Cash App is connected to a
    bank account also being imported: transferring money FROM your bank
    INTO Cash App ("Add Cash" or similar) shows up here with a POSITIVE
    Net Amount (money coming in); after the sign flip that's negative in
    our convention, so it's automatically excluded from spending totals by
    the same amount > 0 filter that excludes any refund or credit - no
    special handling needed on this side. The other half of that same
    transfer - your bank statement's matching outgoing withdrawal to Cash
    App - is what actually needs excluding, and IS handled: see the
    "cash app" keyword rule in config.py (KEYWORD_RULES), which categorizes
    that bank-side line as Transfer/Payment the same way a Venmo/Zelle
    transfer or a credit-card payment already is. Together, the sign-based
    exclusion here and that keyword rule there mean the same transferred
    dollar is never counted as spending twice - once as "money sent to
    Cash App" and again as whatever you actually bought with it.

    Non-financial rows (login alerts, etc. - Net Amount $0.00) are dropped.
    A payment to/from another person (a friend, a bill split) is left
    Uncategorized rather than guessed at, since whether that's really
    "spending" varies - it'll show up in the Sort Transactions review queue
    to be categorized, marked shared, or excluded as a one-time transfer,
    whichever fits.
    """
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Cash App's date format includes a trailing timezone abbreviation
    # (EDT/EST) that pandas can't reliably parse on its own - strip it,
    # since every row in one export is in the same local timezone anyway.
    date_str = df["Date"].astype(str).str.replace(r"\s+[A-Z]{2,4}$", "", regex=True)

    out = pd.DataFrame()
    out["date"] = pd.to_datetime(date_str, errors="coerce")
    net = df["Net Amount"].apply(_parse_amount)
    out["amount"] = -net  # Cash App: negative = money out -> flip so positive = spend

    sender = df["Name of sender/receiver"].fillna("").astype(str).str.strip() if "Name of sender/receiver" in df.columns else ""
    notes = df["Notes"].fillna("").astype(str).str.strip() if "Notes" in df.columns else ""
    ttype = df["Transaction Type"].fillna("").astype(str).str.strip() if "Transaction Type" in df.columns else ""
    description = sender.where(sender != "", notes.where(notes != "", ttype)) if isinstance(sender, pd.Series) else ttype
    out["description"] = description.replace("", "Cash App transaction") if isinstance(description, pd.Series) else "Cash App transaction"

    out["raw_category"] = ttype if isinstance(ttype, pd.Series) else ""
    out["account"] = _account_name_from_filename(path)
    out["account_type"] = "card"
    out["source_file"] = os.path.basename(path)

    # Drop non-financial rows (login alerts, referral notices, etc.) - zero
    # real cash impact.
    out = out[net.notna() & (net != 0)]
    return out


def _fidelity_classify_action(action):
    """Fidelity's "Action" column is free text but consistently describes
    what happened - classify it into the only two things this tool cares
    about (money genuinely entering or leaving the account), or None for
    everything else (a trade, a dividend, interest, a market-value
    fluctuation, a fee) - which isn't imported at all, see
    parse_fidelity_style()'s docstring."""
    a = str(action).lower()
    if "contribution" in a:
        return "Investment Contribution"
    if "journaled" in a and "credit" in a:
        # e.g. "JOURNALED SPP PURCHASE CREDIT" - payroll-deducted ESPP money
        # landing as cash immediately before being used to buy the stock;
        # the buy itself (a separate "YOU BOUGHT..." row) is the internal
        # half and isn't imported, this credit is the real new money.
        return "Investment Contribution"
    if "withdraw" in a or "distribution" in a:
        return "Investment Withdrawal"
    return None


def parse_fidelity_style(path, header_idx):
    """Columns: Run Date, Account, Action, Symbol, Description, Type,
    Price ($), Quantity, Commission ($), Fees ($), Accrued Interest ($),
    Amount ($), Settlement Date

    A Fidelity "Account History" export is a full trade-level activity log,
    not just money in/out - most of it (buying/selling a fund, dividends,
    interest on the cash sweep, market-value changes, recordkeeping fees)
    happens *inside* the account and was never spending or new savings, so
    importing it as-is would flood Sort Transactions with noise there's
    nothing meaningful to categorize. Only rows _fidelity_classify_action()
    recognizes as a real contribution or withdrawal are kept; everything
    else is intentionally dropped here, not just excluded downstream.

    One file can (and for a typical Fidelity export, does) contain several
    distinct accounts (e.g. a 401k next to a personal brokerage account) -
    the "Account" column, not the filename, is used as this tool's
    `account` for each row so they stay distinguishable.
    """
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    kind = df["Action"].apply(_fidelity_classify_action)
    keep = kind.notna()
    d = df[keep]
    k = kind[keep]

    out = pd.DataFrame()
    out["date"] = pd.to_datetime(d["Run Date"], errors="coerce")
    out["amount"] = d["Amount ($)"].apply(_parse_amount)
    desc = d["Description"].fillna("").astype(str).str.strip()
    action_text = d["Action"].fillna("").astype(str).str.strip()
    has_desc = (desc != "") & (desc.str.lower() != "no description")
    out["description"] = desc.where(has_desc, action_text)
    out["raw_category"] = k.values
    out["account"] = d["Account"].fillna("").astype(str).str.strip()
    out["account_type"] = config.INVESTMENT_ACCOUNT_TYPE
    out["source_file"] = os.path.basename(path)
    return out


def _betterment_classify_description(description):
    """Betterment's "Description" column is a short label - recognize the
    ones that clearly mean money crossed the boundary in or out of the
    account. Anything else (including "Trade Activity", which is buying/
    selling *within* the account and usually follows a separate deposit
    that funded it) is left unclassified on purpose rather than guessed at:
    those rows are still imported, just as Uncategorized, so they land in
    Sort Transactions for a real decision instead of being silently
    excluded or silently counted wrong."""
    d = str(description).lower()
    if "deposit" in d or "transfer in" in d:
        return "Investment Contribution"
    if "withdraw" in d or "transfer out" in d:
        return "Investment Withdrawal"
    return None


def parse_betterment_style(path, header_idx):
    """Columns: Date, Account, Description, Amount, Security, Status

    Unlike Fidelity's export, Betterment's activity report doesn't clearly
    separate "money in/out" from "internal trade" in every case - see
    _betterment_classify_description(). Everything is imported (nothing is
    dropped here, unlike parse_fidelity_style), so the description keeps
    the security traded (e.g. "Trade Activity - MUB") for context.

    One file can contain several sub-accounts (e.g. separate custodial/gift
    accounts) - the "Account" column is used as this tool's `account`, same
    reasoning as the Fidelity parser above.
    """
    df = pd.read_csv(path, skiprows=header_idx, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    kind = df["Description"].apply(_betterment_classify_description)

    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["Date"], errors="coerce")
    out["amount"] = df["Amount"].apply(_parse_amount)
    desc = df["Description"].fillna("").astype(str).str.strip()
    if "Security" in df.columns:
        sec = df["Security"].fillna("").astype(str).str.strip()
        desc = desc + sec.apply(lambda s: (" - " + s) if s else "")
    out["description"] = desc
    out["raw_category"] = kind.fillna("")
    out["account"] = df["Account"].fillna("").astype(str).str.strip()
    out["account_type"] = config.INVESTMENT_ACCOUNT_TYPE
    out["source_file"] = os.path.basename(path)
    return out


FORMAT_SIGNATURES = [
    (["transaction date", "posted date", "card no.", "description", "category", "debit", "credit"], parse_amex_style),
    (["transaction date", "post date", "description", "category", "type", "amount", "memo"], parse_chase_style),
    (["trans. date", "post date", "description", "amount", "category"], parse_discover_style),
    (["date", "description", "amount", "running bal."], parse_bank_statement_style),
    (["date", "transaction id", "transaction type", "currency", "amount", "fee", "net amount",
      "asset type", "asset price", "asset amount", "status", "notes",
      "name of sender/receiver", "account"], parse_cashapp_style),
    (["run date", "account", "action", "symbol", "description", "type", "price ($)", "quantity",
      "commission ($)", "fees ($)", "accrued interest ($)", "amount ($)", "settlement date"], parse_fidelity_style),
    (["date", "account", "description", "amount", "security", "status"], parse_betterment_style),
]


def parse_file(path):
    """Detect format and parse a single CSV file. Returns a normalized DataFrame,
    or None (with a printed warning) if the format isn't recognized."""
    header_idx, header_row = _read_header_row(path)
    if header_idx is None:
        print(f"  [!] Could not recognize format of {os.path.basename(path)} - skipping. "
              f"See parsers.py to add support for this format.")
        return None

    normalized_header = [c.strip().lower() for c in header_row]
    for signature, parser_fn in FORMAT_SIGNATURES:
        if set(normalized_header) == set(signature):
            df = parser_fn(path, header_idx)
            df = df.dropna(subset=["date", "amount"])
            return df[NORMALIZED_COLUMNS]

    print(f"  [!] Unrecognized header in {os.path.basename(path)} - skipping.")
    return None


def load_all(folder):
    """Parse every .csv in `folder` and concatenate into one DataFrame."""
    frames = []
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".csv"):
            continue
        path = os.path.join(folder, fname)
        print(f"Reading {fname} ...")
        df = parse_file(path)
        if df is not None and len(df) > 0:
            print(f"  -> {len(df)} transactions from '{df['account'].iloc[0]}' "
                  f"({df['account_type'].iloc[0]})")
            frames.append(df)

    if not frames:
        return pd.DataFrame(columns=NORMALIZED_COLUMNS)

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values("date").reset_index(drop=True)
    return combined
