"""
category_layout.py
===================
Your customized folder layout in Sort Transactions - which categories show
up as quick-tap tiles ("pinned") vs live in the "Other…" dropdown, and in
what order - saved to CATEGORY_LAYOUT_FILENAME (category_layout.json, next
to main.py) as a plain {"pinned": [...], "other": [...]} object. Open it in
a text editor any time. Missing/empty means "use the config.py default"
(SORTER_PRIMARY_CATEGORIES) - this file only exists once you've actually
rearranged something via "✏️ Edit Folders".
"""

import json
import os


def load_layout(path):
    """Returns {"pinned": [...], "other": [...]} or None if nothing's been
    customized yet (missing file, empty file, or malformed content)."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    pinned = data.get("pinned")
    other = data.get("other")
    if not isinstance(pinned, list):
        return None
    return {
        "pinned": [str(c) for c in pinned if isinstance(c, str) and c.strip()],
        "other": [str(c) for c in other if isinstance(c, str) and c.strip()] if isinstance(other, list) else [],
    }


def save_layout(path, pinned, other):
    clean = {
        "pinned": [str(c) for c in pinned if isinstance(c, str) and c.strip()],
        "other": [str(c) for c in other if isinstance(c, str) and c.strip()],
    }
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp_path, path)
    return clean
