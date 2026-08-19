"""
analyze.py
==========
Turns the categorized transaction table into the insights shown in the
report: spending by category over time, detected subscriptions, detected
income, suggested cuts, and a per-pay-period savings plan.
"""

import re
import pandas as pd
import numpy as np
import config


# ---------------------------------------------------------------------------
# Spending overview
# ---------------------------------------------------------------------------

def spending_only(df):
    """Real, recurring-ish spending: excludes transfers/credit-card-payments,
    savings/investment transfers, refunds/credits, and anything manually
    flagged as a one-time purchase to exclude (e.g. a house down payment)
    via overrides.csv. For anything marked as a shared household expense,
    only YOUR share counts here (see the 'shared' / 'split_percent' columns
    from overrides.csv) - the full charged amount is still what's shown in
    the transaction ledger and transactions_categorized.csv, this only
    affects totals/averages/subscriptions/cuts/the savings plan, i.e. your
    personal accounting."""
    excluded = df["exclude_from_spending"] if "exclude_from_spending" in df.columns else False
    not_transfer = ~df["category"].isin([config.TRANSFER_CATEGORY, config.SAVINGS_CATEGORY])
    spend = df[not_transfer & (df["amount"] > 0) & (~excluded)].copy()
    if "shared" in spend.columns and "split_percent" in spend.columns:
        shared_mask = spend["shared"].fillna(False).astype(bool)
        if shared_mask.any():
            pct = (spend["split_percent"].fillna(config.DEFAULT_SPLIT_PERCENT).astype(float)
                   .clip(lower=0, upper=100) / 100.0)
            spend.loc[shared_mask, "amount"] = (spend.loc[shared_mask, "amount"] * pct.loc[shared_mask]).round(2)
    return spend


def excluded_transactions(df):
    """Transactions manually flagged exclude_from_spending=True, shown separately
    in the report for transparency (they're real money, just not 'monthly spending')."""
    if "exclude_from_spending" not in df.columns:
        return df.iloc[0:0]
    return df[df["exclude_from_spending"] == True].sort_values("amount", ascending=False)  # noqa: E712


def investment_summary(investment_df):
    """Summarizes investment/brokerage-account activity (main.py sets this
    dataframe aside from everything else, before it ever reaches Sort
    Transactions/All Transactions/Reconcile Refunds) into the handful of
    numbers Savings Projections needs - never individual rows.

    total_in/total_out/net are a straightforward sum of every row's amount
    (positive = money that showed up as investment activity, negative =
    money that left the account), not a precise ledger: a Fidelity-style
    statement only keeps rows already confidently classified as a real
    contribution or withdrawal (see parsers.py), but a thinner export
    (Betterment) may also include activity that's genuinely ambiguous
    (could be new money, could be an internal trade of cash already
    counted) - included here anyway, since the alternative is silently
    under-reporting real investment activity, and this is meant as a
    starting point for the Starting Balance slider, not a certified
    balance."""
    if investment_df is None or investment_df.empty:
        return None
    d = investment_df.sort_values("date")
    total_in = float(d.loc[d["amount"] > 0, "amount"].sum())
    total_out = float(d.loc[d["amount"] < 0, "amount"].abs().sum())
    net = total_in - total_out
    days = max((d["date"].max() - d["date"].min()).days, 1)
    months = max(days / 30.44, 1 / 30.44)
    return {
        "total_in": round(total_in, 2),
        "total_out": round(total_out, 2),
        "net": round(net, 2),
        "monthly_rate": round(net / months, 2),
        "months_covered": round(months, 2),
        "date_min": d["date"].min().date().isoformat(),
        "date_max": d["date"].max().date().isoformat(),
        "accounts": sorted(d["account"].dropna().unique().tolist()),
        "n_transactions": int(len(d)),
    }


def category_averages(df):
    """Returns (totals, monthly_avg, n_months) - total spend, average monthly
    spend, and the number of months of history the average is based on, per
    category."""
    totals = category_totals(df)
    n_months = months_covered(df)
    monthly_avg = (totals / n_months).round(2) if n_months else totals * 0
    return totals, monthly_avg, n_months


def review_queue(df, allowlist=None):
    """Transactions worth a human's eyes: anything still Uncategorized, plus
    any single large transaction (>= config.LARGE_TRANSACTION_REVIEW_THRESHOLD)
    that hasn't already been manually corrected. Sorted by amount so the
    biggest/most-impactful items (like a down payment) surface first.

    `allowlist`: entries from recurring.py - a correctly-categorized
    recurring bill (a mortgage payment, etc.) that would otherwise be
    >= the threshold every single time it charges. Any transaction whose
    normalized merchant + amount matches an allowlist entry is skipped here,
    every run, so it doesn't come back to the review queue forever after
    you've told the game (via the Sorter's "🔁 This is a normal recurring
    bill" action) that it's expected."""
    spend = df[~df["category"].isin([config.TRANSFER_CATEGORY, config.SAVINGS_CATEGORY]) & (df["amount"] > 0)].copy()
    if "is_manual_override" in spend.columns:
        spend = spend[~spend["is_manual_override"]]
    is_uncategorized = spend["category"] == config.FALLBACK_CATEGORY
    is_large = spend["amount"] >= config.LARGE_TRANSACTION_REVIEW_THRESHOLD
    queue = spend[is_uncategorized | is_large].copy()

    if allowlist and not queue.empty:
        queue["_merchant"] = queue["description"].apply(normalize_merchant)

        def _is_allowlisted(row):
            for entry in allowlist:
                amt = entry.get("amount", 0)
                if amt <= 0 or row["_merchant"] != entry.get("merchant"):
                    continue
                tol = amt * config.RECURRING_BILL_AMOUNT_TOLERANCE
                if abs(row["amount"] - amt) <= tol:
                    return True
            return False

        queue = queue[~queue.apply(_is_allowlisted, axis=1)].drop(columns=["_merchant"])

    return queue.sort_values("amount", ascending=False)


def monthly_category_summary(df):
    spend = spending_only(df).copy()
    spend["month"] = spend["date"].dt.to_period("M").astype(str)
    pivot = spend.pivot_table(
        index="month", columns="category", values="amount", aggfunc="sum", fill_value=0
    )
    return pivot.sort_index()


def category_totals(df):
    spend = spending_only(df)
    totals = spend.groupby("category")["amount"].sum().sort_values(ascending=False)
    return totals


def monthly_totals(df):
    spend = spending_only(df).copy()
    spend["month"] = spend["date"].dt.to_period("M").astype(str)
    return spend.groupby("month")["amount"].sum().sort_index()


# ---------------------------------------------------------------------------
# Merchant name normalization (used by both subscription + income detection)
# ---------------------------------------------------------------------------

def normalize_merchant(description):
    s = description.upper()
    s = re.sub(r"\d{4,}", "", s)          # long digit runs (card/txn ids)
    s = re.sub(r"[#*].*", "", s)          # trailing store #/ref codes
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()[:40]


# ---------------------------------------------------------------------------
# Subscription detection
# ---------------------------------------------------------------------------

def _interval_label(days):
    for (lo, hi), label in config.SUBSCRIPTION_INTERVAL_WINDOWS.items():
        if lo <= days <= hi:
            return label
    return None


_PERIODS_PER_YEAR = {"Weekly": 52, "Monthly": 12, "Quarterly": 4, "Annual": 1}


def _split_into_eras(rows):
    """rows: list of (date, amount, account, source_file) sorted by date
    ascending. Splits into contiguous "price eras" - runs where the amount
    stays within SUBSCRIPTION_AMOUNT_TOLERANCE of the era's running median -
    so a genuine price change starts a new era instead of either getting
    silently dropped (the old behavior) or corrupting a single blended
    average."""
    eras = []
    current = []
    for row in rows:
        amt = row[1]
        if current:
            cur_amts = [r[1] for r in current]
            med = float(np.median(cur_amts))
            if med <= 0 or abs(amt - med) > med * config.SUBSCRIPTION_AMOUNT_TOLERANCE:
                eras.append(current)
                current = []
        current.append(row)
    if current:
        eras.append(current)
    return eras


def _era_record(merchant, category, rows):
    """rows: one price era's (date, amount, account, source_file) tuples.
    Returns a dict describing that era, or None if it doesn't look like a
    real subscription cadence (too few charges in this era, or no regular
    interval between them)."""
    if len(rows) < config.SUBSCRIPTION_MIN_OCCURRENCES:
        return None
    dates = sorted(r[0] for r in rows)
    amounts = [r[1] for r in rows]
    gaps = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
    if not gaps:
        return None
    median_gap = float(np.median(gaps))
    label = _interval_label(median_gap)
    if label is None:
        return None
    median_amt = float(np.median(amounts))
    if median_amt <= 0:
        return None
    accounts = sorted(set(r[2] for r in rows if r[2]))
    source_files = sorted(set(r[3] for r in rows if r[3]))
    return {
        "merchant": merchant,
        "category": category,
        "amount": round(median_amt, 2),
        "frequency": label,
        "occurrences": len(rows),
        "est_annual_cost": round(median_amt * _PERIODS_PER_YEAR[label], 2),
        "first_charge": min(dates).date().isoformat(),
        "last_charge": max(dates).date().isoformat(),
        "account": ", ".join(accounts),
        "source_file": ", ".join(source_files),
    }


def _collapse_adjacent_eras(era_records):
    """era_records: sorted by first_charge. Merges consecutive eras whose
    amounts are within tolerance of each other into one - tidies up the
    displayed price history when merging two differently-named merchants
    happens to leave two back-to-back eras at the same price."""
    if not era_records:
        return era_records
    collapsed = [dict(era_records[0])]
    for r in era_records[1:]:
        prev = collapsed[-1]
        if prev["amount"] > 0 and abs(r["amount"] - prev["amount"]) <= prev["amount"] * config.SUBSCRIPTION_AMOUNT_TOLERANCE:
            prev["last_charge"] = max(prev["last_charge"], r["last_charge"])
            prev["occurrences"] += r["occurrences"]
        else:
            collapsed.append(dict(r))
    return collapsed


def _combine_era_records(display_name, era_records):
    """era_records: full _era_record() dicts for one merchant (or several
    merged merchants), any order. Builds the single dict the rest of the
    app (report.py, suggest_cuts) consumes - using the MOST RECENT era for
    the "current" amount/frequency/cost, so a price increase is reflected
    right away instead of getting blended into a stale average, while
    occurrences/accounts/source_files/price_history cover the full history."""
    era_records = sorted(era_records, key=lambda r: r["first_charge"])
    latest = era_records[-1]
    first_amount = era_records[0]["amount"]
    total_occurrences = sum(r["occurrences"] for r in era_records)
    accounts = sorted(set(a for r in era_records for a in r["account"].split(", ") if a))
    source_files = sorted(set(s for r in era_records for s in r["source_file"].split(", ") if s))
    return {
        "merchant": display_name,
        "category": latest["category"],
        "amount": latest["amount"],
        "frequency": latest["frequency"],
        "occurrences": total_occurrences,
        "est_annual_cost": latest["est_annual_cost"],
        "last_charge": latest["last_charge"],
        "account": ", ".join(accounts),
        "source_file": ", ".join(source_files),
        "price_history": [
            {"amount": r["amount"], "first_charge": r["first_charge"],
             "last_charge": r["last_charge"], "occurrences": r["occurrences"]}
            for r in _collapse_adjacent_eras(era_records)
        ],
        "price_increased": len(era_records) > 1 and latest["amount"] > first_amount,
        "merged_from": sorted(set(r["merchant"] for r in era_records)),
    }


def detect_subscriptions(df, groups=None):
    """groups: optional list of merchant-name groups (see groups.py) - two
    or more detected merchants the player has manually identified from the
    Money Leaks screen as the same real subscription (e.g. after a billing
    descriptor changed along with a price increase), combined here into one
    entry with a combined price history."""
    # Rent/mortgage is a recurring essential obligation, not a "subscription"
    # in the cancel-if-unused sense - exclude it from this detector even
    # though it technically repeats at a regular interval.
    spend = spending_only(df).copy()
    spend = spend[spend["category"] != "Housing"]
    spend["merchant"] = spend["description"].apply(normalize_merchant)

    per_merchant_eras = {}
    for merchant, group in spend.groupby("merchant"):
        if len(group) < config.SUBSCRIPTION_MIN_OCCURRENCES:
            continue
        group = group.sort_values("date")
        rows = list(zip(group["date"], group["amount"], group["account"], group["source_file"]))
        category = group["category"].iloc[0]
        eras = [r for r in (_era_record(merchant, category, era_rows)
                             for era_rows in _split_into_eras(rows)) if r is not None]
        if eras:
            per_merchant_eras[merchant] = eras

    used = set()
    results = []
    for grp in (groups or []):
        present = [m for m in grp if m in per_merchant_eras and m not in used]
        if len(present) < 2:
            continue  # not enough of this saved group currently detected to merge
        used.update(present)
        all_eras = [era for m in present for era in per_merchant_eras[m]]
        display_name = " / ".join(sorted(set(present)))
        results.append(_combine_era_records(display_name, all_eras))

    for merchant, eras in per_merchant_eras.items():
        if merchant not in used:
            results.append(_combine_era_records(merchant, eras))

    results.sort(key=lambda r: -r["est_annual_cost"])
    return pd.DataFrame(results)



# ---------------------------------------------------------------------------
# Income detection
# ---------------------------------------------------------------------------

def detect_income(df, pay_frequency=None):
    pay_frequency = pay_frequency or config.PAY_FREQUENCY
    expected_gap = config.PAY_FREQUENCY_DAYS.get(pay_frequency, 14)
    tolerance_days = max(3, round(expected_gap * 0.25))

    if config.MANUAL_NET_INCOME_PER_PAY_PERIOD is not None:
        return {
            "source": "manual override (config.py)",
            "per_period_amount": config.MANUAL_NET_INCOME_PER_PAY_PERIOD,
            "pay_frequency": pay_frequency,
            "occurrences": None,
            "confidence": "manual",
        }

    bank = df[(df["account_type"] == "bank") & (df["amount"] < 0)].copy()
    if bank.empty:
        return None
    bank["deposit"] = -bank["amount"]
    bank["merchant"] = bank["description"].apply(normalize_merchant)

    candidates = []
    # Group first by merchant text, then also allow grouping by amount alone
    # (many payroll deposit descriptions vary run-to-run).
    for key, group in bank.groupby("merchant"):
        if len(group) < 2:
            continue
        candidates.append(group)

    # Fallback grouping purely by rounded amount, in case merchant text
    # isn't consistent (e.g. payroll provider changes reference numbers).
    bank["amt_bucket"] = (bank["deposit"] / 25).round() * 25
    for key, group in bank.groupby("amt_bucket"):
        if len(group) >= 2:
            candidates.append(group)

    best = None
    for group in candidates:
        group = group.sort_values("date")
        gaps = group["date"].diff().dt.days.dropna()
        if gaps.empty:
            continue
        median_gap = float(gaps.median())
        if abs(median_gap - expected_gap) > tolerance_days:
            continue
        amt = float(group["deposit"].median())
        score = len(group)  # prefer more occurrences
        if best is None or score > best[0]:
            best = (score, amt, len(group))

    if best is None:
        return None

    _, amt, occurrences = best
    return {
        "source": "auto-detected from bank CSV",
        "per_period_amount": round(amt, 2),
        "pay_frequency": pay_frequency,
        "occurrences": occurrences,
        "confidence": "high" if occurrences >= 3 else "low",
    }


# ---------------------------------------------------------------------------
# Savings plan + cut suggestions
# ---------------------------------------------------------------------------

def months_covered(df):
    spend = spending_only(df)
    if spend.empty:
        return 0
    span_days = (spend["date"].max() - spend["date"].min()).days
    return max(span_days / 30.44, 1 / 30.44)


def suggest_cuts(df, subscriptions_df):
    totals = category_totals(df)
    n_months = months_covered(df)
    monthly_avg = (totals / n_months).round(2)

    cuts = []

    # 1. Every detected subscription is a direct, concrete cut candidate.
    if subscriptions_df is not None and not subscriptions_df.empty:
        for _, row in subscriptions_df.iterrows():
            monthly_equiv = row["est_annual_cost"] / 12
            is_essential = row["category"] in config.ESSENTIAL_CATEGORIES
            if is_essential:
                note = (f"Charges ~${row['amount']:.2f} {row['frequency'].lower()}. "
                        f"This is a recurring essential bill ({row['category']}) - "
                        f"not necessarily cuttable, but worth shopping around for a better rate/plan.")
            else:
                note = (f"Charges ~${row['amount']:.2f} {row['frequency'].lower()}. "
                        f"Cancel if unused, or check for a cheaper plan/shared plan.")
            cuts.append({
                "type": "Recurring essential bill" if is_essential else "Subscription",
                "item": row["merchant"],
                "monthly_cost": round(monthly_equiv, 2),
                "annual_cost": row["est_annual_cost"],
                "note": note,
            })

    # 2. Discretionary categories that are large relative to overall spend.
    total_monthly_spend = monthly_avg.sum()
    for cat in config.CUT_PRIORITY_CATEGORIES:
        if cat not in monthly_avg.index:
            continue
        amt = monthly_avg[cat]
        if amt <= 0 or total_monthly_spend <= 0:
            continue
        share = amt / total_monthly_spend
        if share >= 0.08:  # category eating >=8% of monthly spend
            cuts.append({
                "type": "Discretionary category",
                "item": cat,
                "monthly_cost": round(amt, 2),
                "annual_cost": round(amt * 12, 2),
                "note": f"~{share*100:.0f}% of your monthly spending. "
                        f"Consider a monthly cap for this category.",
            })

    cuts.sort(key=lambda c: -c["monthly_cost"])
    return cuts


def build_savings_plan(df, income_info):
    totals = category_totals(df)
    n_months = months_covered(df)
    monthly_avg = totals / n_months

    essential_monthly = monthly_avg[monthly_avg.index.isin(config.ESSENTIAL_CATEGORIES)].sum()
    discretionary_monthly = monthly_avg[~monthly_avg.index.isin(config.ESSENTIAL_CATEGORIES)].sum()
    total_monthly_spend = essential_monthly + discretionary_monthly

    plan = {
        "essential_monthly": round(essential_monthly, 2),
        "discretionary_monthly": round(discretionary_monthly, 2),
        "total_monthly_spend": round(total_monthly_spend, 2),
        "income_info": income_info,
    }

    if income_info is None:
        plan["status"] = "no_income_detected"
        return plan

    freq = income_info["pay_frequency"]
    periods_per_month = 30.44 / config.PAY_FREQUENCY_DAYS.get(freq, 14)
    monthly_income = income_info["per_period_amount"] * periods_per_month

    monthly_leftover = monthly_income - total_monthly_spend
    target_savings_monthly = monthly_income * config.SAVINGS_RATE_TARGET

    recommended_monthly = min(max(monthly_leftover, 0), max(target_savings_monthly, 0)) \
        if monthly_leftover < target_savings_monthly else target_savings_monthly
    # If they already have more leftover than the target rate, recommend at
    # least the target rate (they can afford it) but never more than what's
    # actually left over.
    recommended_monthly = min(target_savings_monthly, monthly_leftover) if monthly_leftover > 0 else 0

    per_period_amount = recommended_monthly / periods_per_month

    plan.update({
        "status": "ok",
        "monthly_income": round(monthly_income, 2),
        "monthly_leftover": round(monthly_leftover, 2),
        "target_savings_rate": config.SAVINGS_RATE_TARGET,
        "target_savings_monthly": round(target_savings_monthly, 2),
        "recommended_savings_monthly": round(recommended_monthly, 2),
        "recommended_savings_per_period": round(per_period_amount, 2),
        "periods_per_month": round(periods_per_month, 2),
    })
    return plan
