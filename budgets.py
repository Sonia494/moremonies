"""
budgets.py
==========
Your per-category monthly budgets for the More Monies game, saved to
BUDGETS_FILENAME (budgets.json, next to main.py) as a plain
{"Category": monthly_amount} object - open it in a text editor any time.

Nothing here is uploaded anywhere; it's read/written on your machine only.
"""

import json
import os

import config


def load_budgets(path):
    """Read budgets.json (if it exists) into a plain dict. Missing file or
    a malformed file is treated as "no saved budgets yet" rather than a
    crash - the game will just fall back to default_budgets()."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"  [!] Couldn't read {os.path.basename(path)}, ignoring it: {e}")
        return {}
    if not isinstance(data, dict):
        return {}
    clean = {}
    for cat, amt in data.items():
        try:
            clean[str(cat)] = round(float(amt), 2)
        except (TypeError, ValueError):
            continue
    return clean


def save_budgets(path, budgets):
    """Write a full budgets dict back out to budgets.json, atomically."""
    clean = {}
    for cat, amt in budgets.items():
        try:
            clean[str(cat)] = round(float(amt), 2)
        except (TypeError, ValueError):
            continue
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2, sort_keys=True)
    os.replace(tmp_path, path)
    return clean


def _round_up_friendly(amount):
    """Round a monthly average up to a "nice" budget number: nearest $5 under
    $100, nearest $10 under $500, nearest $25 above that."""
    step = 5 if amount < 100 else (10 if amount < 500 else 25)
    return float((int(amount // step) + 1) * step)


def default_budgets(monthly_avg_s, existing=None):
    """Suggested starting budget per category: whatever's already saved in
    budgets.json (existing) is kept as-is; any category with spending but no
    saved budget yet gets a starting suggestion of its monthly average,
    rounded up - so nothing shows "over budget" until you actually tighten
    it in the Set Budgets screen."""
    existing = existing or {}
    budgets = dict(existing)
    for cat, avg in monthly_avg_s.items():
        if cat in budgets:
            continue
        avg = float(avg)
        if avg <= 0:
            continue
        budgets[cat] = _round_up_friendly(avg)
    return budgets
