"""
groups.py
=========
Manual subscription groupings from the Money Leaks screen ("merge these
two, they're the same subscription with a price change"), saved to
SUBSCRIPTION_GROUPS_FILENAME (subscription_groups.json, next to main.py)
as a JSON list of groups, each group a list of the raw merchant names
(analyze.normalize_merchant() output) that should be treated as one
subscription. Open it in a text editor any time.
"""

import json
import os


def load_groups(path):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    groups = []
    for grp in data:
        if isinstance(grp, list):
            members = sorted(set(str(m).strip() for m in grp if isinstance(m, str) and str(m).strip()))
            if len(members) >= 2:
                groups.append(members)
    return groups


def save_groups(path, groups):
    clean = []
    for grp in groups:
        members = sorted(set(str(m).strip() for m in grp if isinstance(m, str) and str(m).strip()))
        if len(members) >= 2:
            clean.append(members)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp_path, path)
    return clean


def add_group(path, members):
    """Merge `members` into whichever saved group already contains one of
    them, or start a new group. Returns the full updated groups list."""
    members = set(str(m).strip() for m in members if str(m).strip())
    if len(members) < 2:
        return load_groups(path)
    groups = load_groups(path)
    merged = False
    for i, g in enumerate(groups):
        if set(g) & members:
            groups[i] = sorted(set(g) | members)
            merged = True
            break
    if not merged:
        groups.append(sorted(members))
    return save_groups(path, groups)


def remove_group_containing(path, member):
    """Remove whichever saved group contains `member` (ungroup it entirely -
    those merchants go back to being detected/shown separately). Returns the
    full updated groups list."""
    member = str(member).strip()
    groups = load_groups(path)
    groups = [g for g in groups if member not in g]
    return save_groups(path, groups)
