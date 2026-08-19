"""
custom_categories.py
=====================
Categories you add yourself from inside the game (the "+ Add new category"
option in Sort Transactions, the transaction table, or Settings), saved to
CUSTOM_CATEGORIES_FILENAME (custom_categories.json, next to main.py) as a
plain JSON list of names - open it in a text editor any time, or just add
names to it directly.
"""

import json
import os


def load_categories(path):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return sorted(set(str(c).strip() for c in data if isinstance(c, str) and str(c).strip()))


def save_categories(path, categories):
    clean = sorted(set(str(c).strip() for c in categories if isinstance(c, str) and str(c).strip()))
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp_path, path)
    return clean


def add_category(path, name):
    """Add one category (if it isn't already saved) and return the full
    updated list. Used by the /api/save-category autosave endpoint."""
    name = str(name).strip()
    if not name:
        return load_categories(path)
    cats = load_categories(path)
    if name not in cats:
        cats.append(name)
    return save_categories(path, cats)
