"""
categorize.py
==============
Assigns a normalized category to every transaction, using (in order):
  1. Your manual corrections, from overrides.csv (see load_overrides below)
  2. The issuer's own category, mapped through config.CATEGORY_MAP
  3. Keyword matching against the description, via config.KEYWORD_RULES
  4. config.FALLBACK_CATEGORY ("Uncategorized")
"""

import csv
import os

import config


def _normalize_from_raw_category(raw_category):
    if not isinstance(raw_category, str) or not raw_category.strip():
        return None
    key = raw_category.strip().lower()
    return config.CATEGORY_MAP.get(key)


def _normalize_from_description(description):
    if not isinstance(description, str):
        return None
    desc = description.lower()
    for keyword, category in config.KEYWORD_RULES:
        if keyword in desc:
            return category
    return None


_HIGH_CONFIDENCE_RAW_CATEGORIES = {
    "investment contribution": config.SAVINGS_CATEGORY,
    "investment withdrawal": config.SAVINGS_CATEGORY,
}


def categorize_row(raw_category, description):
    # A parser can set raw_category to one of these two exact values when
    # it's deliberately, specifically confident about what a row is (see
    # parsers.py's parse_fidelity_style/parse_betterment_style - "this row
    # is definitely money crossing the boundary in or out of an investment
    # account"). That's a stronger signal than an issuer's generic category
    # bucket, so it's checked first, before description keywords - without
    # this, a fund name like "VANGUARD TARGET 2060" would get miscategorized
    # as Shopping, because it happens to contain "target" (matching the
    # keyword rule for the retail store), even though the parser already
    # knows with certainty this is an investment contribution.
    high_confidence = _HIGH_CONFIDENCE_RAW_CATEGORIES.get(str(raw_category).strip().lower())
    if high_confidence:
        return high_confidence
    # Keyword rules are checked first: they're merchant-specific (e.g. "SEPTA"
    # -> Transportation, "NETFLIX" -> Subscriptions) and more precise than an
    # issuer's broad category buckets (e.g. Discover lumps transit and
    # streaming both into "Travel/ Entertainment"). The issuer's own category
    # is the fallback for merchants not covered by a keyword rule.
    return (
        _normalize_from_description(description)
        or _normalize_from_raw_category(raw_category)
        or config.FALLBACK_CATEGORY
    )


def add_categories(df):
    df = df.copy()
    df["category"] = df.apply(
        lambda r: categorize_row(r["raw_category"], r["description"]), axis=1
    )
    # Defaults; overwritten by apply_overrides() if a matching override exists.
    df["exclude_from_spending"] = False
    df["is_manual_override"] = False
    df["shared"] = False
    df["split_percent"] = config.DEFAULT_SPLIT_PERCENT
    df["trip_cancelled"] = False
    df["trip_note"] = ""
    df["reconciled"] = False
    return df


# ---------------------------------------------------------------------------
# Manual overrides (from the report's "review & fix transactions" table)
# ---------------------------------------------------------------------------
# A transaction has no stable ID across exports, so overrides are matched on
# (date, description, amount, source_file) - the same four values shown in
# the review table. If a bank re-exports a file with slightly different
# wording for the same charge, the override just won't match and the row
# will show up for review again rather than silently applying to the wrong
# transaction.

def _override_key(date, description, amount, source_file):
    date_str = date.date().isoformat() if hasattr(date, "date") else str(date)[:10]
    return (date_str, str(description).strip(), round(float(amount), 2), str(source_file).strip())


def override_key(date, description, amount, source_file):
    """Public wrapper around _override_key(), for other modules (server.py)
    that need to build/match a single row's key - e.g. when the More Monies
    game autosaves one sorted transaction at a time."""
    return _override_key(date, description, amount, source_file)


def write_overrides(path, overrides):
    """The inverse of load_overrides(): writes a full overrides dict (keyed
    by override_key()) back out to overrides.csv, atomically. Used by the
    local autosave server so a single sorted transaction in the browser is
    persisted immediately, without you having to download/move a file."""
    fieldnames = ["date", "description", "amount", "source_file", "category",
                  "exclude_from_spending", "shared", "split_percent",
                  "trip_cancelled", "trip_note", "reconciled"]
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for (date_str, description, amount, source_file), val in overrides.items():
            writer.writerow({
                "date": date_str,
                "description": description,
                "amount": amount,
                "source_file": source_file,
                "category": (val.get("category") or ""),
                "exclude_from_spending": "TRUE" if val.get("exclude_from_spending") else "FALSE",
                "shared": "TRUE" if val.get("shared") else "FALSE",
                "split_percent": val.get("split_percent", config.DEFAULT_SPLIT_PERCENT),
                "trip_cancelled": "TRUE" if val.get("trip_cancelled") else "FALSE",
                "trip_note": val.get("trip_note") or "",
                "reconciled": "TRUE" if val.get("reconciled") else "FALSE",
            })
    os.replace(tmp_path, path)


def load_overrides(path):
    """Read overrides.csv (if it exists) into a dict keyed by _override_key().

    Expected columns: date, description, amount, source_file, category,
    exclude_from_spending, shared, split_percent, trip_cancelled, trip_note.
    An older overrides.csv missing the last four columns still loads fine -
    they just default to "not shared" / "not a cancelled trip". Missing
    file / bad rows are skipped quietly (bad rows are printed as a warning)
    so a hand-edited CSV can't crash the run.
    """
    overrides = {}
    if not os.path.isfile(path):
        return overrides

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            try:
                key = _override_key(row["date"], row["description"], row["amount"], row["source_file"])
            except (KeyError, ValueError) as e:
                print(f"  [!] Skipping malformed row {i + 1} in {os.path.basename(path)}: {e}")
                continue
            category = (row.get("category") or "").strip()
            exclude_raw = (row.get("exclude_from_spending") or "").strip().lower()
            shared_raw = (row.get("shared") or "").strip().lower()
            trip_raw = (row.get("trip_cancelled") or "").strip().lower()
            reconciled_raw = (row.get("reconciled") or "").strip().lower()
            try:
                split_percent = float(row.get("split_percent") or config.DEFAULT_SPLIT_PERCENT)
            except (TypeError, ValueError):
                split_percent = config.DEFAULT_SPLIT_PERCENT
            overrides[key] = {
                "category": category if category else None,
                "exclude_from_spending": exclude_raw in ("true", "1", "yes", "y"),
                "shared": shared_raw in ("true", "1", "yes", "y"),
                "split_percent": split_percent,
                "trip_cancelled": trip_raw in ("true", "1", "yes", "y"),
                "trip_note": (row.get("trip_note") or "").strip(),
                "reconciled": reconciled_raw in ("true", "1", "yes", "y"),
            }
    return overrides


def apply_overrides(df, overrides):
    """Apply a dict from load_overrides() onto df in place (returns a copy)."""
    if not overrides:
        return df
    df = df.copy()
    for idx, row in df.iterrows():
        key = _override_key(row["date"], row["description"], row["amount"], row["source_file"])
        match = overrides.get(key)
        if match is None:
            continue
        if match["category"]:
            df.at[idx, "category"] = match["category"]
            df.at[idx, "is_manual_override"] = True
        df.at[idx, "exclude_from_spending"] = match["exclude_from_spending"]
        df.at[idx, "shared"] = match["shared"]
        df.at[idx, "split_percent"] = match["split_percent"]
        df.at[idx, "trip_cancelled"] = match["trip_cancelled"]
        df.at[idx, "trip_note"] = match["trip_note"]
        df.at[idx, "reconciled"] = match["reconciled"]
    return df
