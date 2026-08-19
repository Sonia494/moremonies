"""
recurring.py
============
Recurring bills you've told the game to stop flagging for review (the
Sorter's "🔁 This is a normal recurring bill" action) - e.g. a mortgage
payment that's correctly categorized every month but would otherwise show
up in Sort Transactions forever, since it's always over the large-
transaction threshold. Saved to RECURRING_ALLOWLIST_FILENAME
(recurring_bills.json, next to main.py) as a JSON list of
{"merchant": <normalized merchant text>, "amount": <representative amount>,
"label": <original description, for your own reference>} entries - open it
in a text editor any time.
"""

import json
import os


def load_allowlist(path):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        merchant = str(entry.get("merchant", "")).strip()
        try:
            amount = float(entry.get("amount", 0))
        except (TypeError, ValueError):
            continue
        if merchant and amount > 0:
            out.append({"merchant": merchant, "amount": round(amount, 2),
                        "label": str(entry.get("label", "")).strip()})
    return out


def save_allowlist(path, entries):
    clean = []
    seen = set()
    for entry in entries:
        merchant = str(entry.get("merchant", "")).strip()
        try:
            amount = round(float(entry.get("amount", 0)), 2)
        except (TypeError, ValueError):
            continue
        if not merchant or amount <= 0:
            continue
        key = (merchant, amount)
        if key in seen:
            continue
        seen.add(key)
        clean.append({"merchant": merchant, "amount": amount, "label": str(entry.get("label", "")).strip()})
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp_path, path)
    return clean


def add_entry(path, merchant, amount, label=""):
    """Add one allowlist entry (if it isn't already saved) and return the
    full updated list. Used by the /api/save-recurring autosave endpoint."""
    entries = load_allowlist(path)
    entries.append({"merchant": merchant, "amount": amount, "label": label})
    return save_allowlist(path, entries)
