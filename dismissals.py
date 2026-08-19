"""
dismissals.py
=============
Reconcile Refunds' "✕ Not a match" action - a suggested charge/credit pair
that isn't actually the same transaction - saved to
DISMISSED_RECONCILIATIONS_FILENAME (dismissed_reconciliations.json, next
to main.py) as a JSON list of [key_a, key_b] pairs, so that specific pair
never gets suggested again. Each key is "date|description|amount|source_file",
the same identity overrides.csv uses for a transaction - open it in a text
editor any time.
"""

import json
import os


def _pair_key(pair):
    """Order-independent identity for a pair of transaction keys."""
    return tuple(sorted(pair))


def load_dismissed(path):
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
    seen = set()
    for pair in data:
        if not isinstance(pair, list) or len(pair) != 2:
            continue
        a, b = str(pair[0]).strip(), str(pair[1]).strip()
        if not a or not b or a == b:
            continue
        key = _pair_key((a, b))
        if key in seen:
            continue
        seen.add(key)
        out.append([a, b])
    return out


def save_dismissed(path, pairs):
    clean = []
    seen = set()
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        a, b = str(pair[0]).strip(), str(pair[1]).strip()
        if not a or not b or a == b:
            continue
        key = _pair_key((a, b))
        if key in seen:
            continue
        seen.add(key)
        clean.append([a, b])
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp_path, path)
    return clean


def add_dismissal(path, key_a, key_b):
    """Add one dismissed pair (if not already saved) and return the full
    updated list. Used by the /api/dismiss-match autosave endpoint."""
    pairs = load_dismissed(path)
    pairs.append([key_a, key_b])
    return save_dismissed(path, pairs)
