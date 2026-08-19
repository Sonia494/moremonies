"""
server.py
=========
A tiny local HTTP server (Python standard library only - nothing new to
install) with two jobs:

  1. Serve the generated `output/` folder so the More Monies game's fetch()
     calls actually work. Opening spending_report.html directly as a
     file:// URL blocks those calls (browsers disallow it), which is why
     this exists.
  2. Accept autosave requests from the browser and write them straight to
     overrides.csv / budgets.json next to main.py - no more manually
     downloading overrides.csv and moving it into place.

This only ever binds to 127.0.0.1 (localhost) - nothing here is reachable
from your network or the internet, and nothing it does makes a request out
to anywhere else either.
"""

import json
import os
import socket
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import categorize
import budgets as budgets_module
import groups as groups_module
import custom_categories
import recurring
import dismissals
import category_layout
import config


def _find_free_port(start=8765, attempts=40):
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return None


_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}


def make_handler(script_dir, output_folder):
    overrides_path = os.path.join(script_dir, config.OVERRIDES_FILENAME)
    budgets_path = os.path.join(script_dir, config.BUDGETS_FILENAME)
    groups_path = os.path.join(script_dir, config.SUBSCRIPTION_GROUPS_FILENAME)
    categories_path = os.path.join(script_dir, config.CUSTOM_CATEGORIES_FILENAME)
    recurring_path = os.path.join(script_dir, config.RECURRING_ALLOWLIST_FILENAME)
    dismissed_path = os.path.join(script_dir, config.DISMISSED_RECONCILIATIONS_FILENAME)
    layout_path = os.path.join(script_dir, config.CATEGORY_LAYOUT_FILENAME)
    output_root = os.path.abspath(output_folder)
    # The game can fire a burst of near-simultaneous saves (e.g. "Select All
    # 40" in the Sorter bulk-assigns 40 transactions at once), and the
    # server handles requests on separate threads. Each save is a read-
    # modify-write of a whole file, so without serializing them, two
    # concurrent saves can race: both read the same starting state, and the
    # second write clobbers the first (or, with the atomic-rename pattern
    # used below, one thread's temp file can vanish out from under another
    # thread's os.replace(), raising a FileNotFoundError). One lock across
    # all the save endpoints keeps every save both crash-free and lossless -
    # these are small local files, so serializing them costs nothing
    # noticeable for a single-user tool.
    save_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "MoreMoniesLocal/1.0"

        def log_message(self, fmt, *args):
            pass  # keep the terminal quiet while playing

        def _send_json(self, obj, status=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        # ---- GET: ping + static files from output/ -----------------------
        def do_GET(self):
            if self.path.split("?", 1)[0] == "/api/ping":
                return self._send_json({"ok": True})
            self._serve_static()

        def _serve_static(self):
            path = self.path.split("?", 1)[0]
            if path == "/":
                path = "/spending_report.html"
            rel = path.lstrip("/")
            full_path = os.path.abspath(os.path.join(output_root, rel))
            if not (full_path == output_root or full_path.startswith(output_root + os.sep)):
                self.send_error(403, "Forbidden")
                return
            if not os.path.isfile(full_path):
                self.send_error(404, "Not found")
                return
            ext = os.path.splitext(full_path)[1].lower()
            ctype = _CONTENT_TYPES.get(ext, "application/octet-stream")
            with open(full_path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        # ---- POST: autosave endpoints --------------------------------------
        def do_POST(self):
            path = self.path.split("?", 1)[0]
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError):
                return self._send_json({"ok": False, "error": "bad JSON body"}, 400)

            if path == "/api/save-override":
                return self._save_override(payload)
            if path == "/api/save-budgets":
                return self._save_budgets(payload)
            if path == "/api/save-group":
                return self._save_group(payload)
            if path == "/api/remove-group":
                return self._remove_group(payload)
            if path == "/api/save-category":
                return self._save_category(payload)
            if path == "/api/save-recurring":
                return self._save_recurring(payload)
            if path == "/api/dismiss-match":
                return self._dismiss_match(payload)
            if path == "/api/save-layout":
                return self._save_layout(payload)
            self.send_error(404, "Not found")

        def _save_override(self, payload):
            required = ("date", "description", "amount", "source_file")
            if not all(k in payload for k in required):
                return self._send_json({"ok": False, "error": "missing fields"}, 400)
            try:
                with save_lock:
                    overrides = categorize.load_overrides(overrides_path)
                    key = categorize.override_key(
                        payload["date"], payload["description"],
                        payload["amount"], payload["source_file"],
                    )
                    overrides[key] = {
                        "category": (payload.get("category") or None),
                        "exclude_from_spending": bool(payload.get("exclude_from_spending", False)),
                        "shared": bool(payload.get("shared", False)),
                        "split_percent": float(payload.get("split_percent") or config.DEFAULT_SPLIT_PERCENT),
                        "trip_cancelled": bool(payload.get("trip_cancelled", False)),
                        "trip_note": str(payload.get("trip_note") or "").strip()[:300],
                        "reconciled": bool(payload.get("reconciled", False)),
                    }
                    categorize.write_overrides(overrides_path, overrides)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "count": len(overrides)})

        def _save_budgets(self, payload):
            data = payload.get("budgets")
            if not isinstance(data, dict):
                return self._send_json({"ok": False, "error": "missing 'budgets' object"}, 400)
            try:
                with save_lock:
                    saved = budgets_module.save_budgets(budgets_path, data)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "count": len(saved)})

        def _save_group(self, payload):
            members = payload.get("members")
            if not isinstance(members, list) or len(members) < 2:
                return self._send_json({"ok": False, "error": "need at least 2 'members'"}, 400)
            try:
                with save_lock:
                    groups = groups_module.add_group(groups_path, members)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "groups": groups})

        def _remove_group(self, payload):
            member = payload.get("member")
            if not member:
                return self._send_json({"ok": False, "error": "missing 'member'"}, 400)
            try:
                with save_lock:
                    groups = groups_module.remove_group_containing(groups_path, member)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "groups": groups})

        def _save_category(self, payload):
            name = payload.get("name")
            if not name or not isinstance(name, str):
                return self._send_json({"ok": False, "error": "missing 'name'"}, 400)
            try:
                with save_lock:
                    cats = custom_categories.add_category(categories_path, name)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "categories": cats})

        def _save_recurring(self, payload):
            merchant = payload.get("merchant")
            amount = payload.get("amount")
            if not merchant or not amount:
                return self._send_json({"ok": False, "error": "missing 'merchant' or 'amount'"}, 400)
            try:
                with save_lock:
                    entries = recurring.add_entry(recurring_path, merchant, float(amount), payload.get("label", ""))
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "entries": entries})

        def _dismiss_match(self, payload):
            key_a = payload.get("keyA")
            key_b = payload.get("keyB")
            if not key_a or not key_b:
                return self._send_json({"ok": False, "error": "missing 'keyA' or 'keyB'"}, 400)
            try:
                with save_lock:
                    pairs = dismissals.add_dismissal(dismissed_path, key_a, key_b)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "pairs": pairs})

        def _save_layout(self, payload):
            pinned = payload.get("pinned")
            other = payload.get("other")
            if not isinstance(pinned, list) or not isinstance(other, list):
                return self._send_json({"ok": False, "error": "missing 'pinned'/'other' lists"}, 400)
            try:
                with save_lock:
                    saved = category_layout.save_layout(layout_path, pinned, other)
            except (OSError, ValueError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)
            return self._send_json({"ok": True, "layout": saved})

    return Handler


def serve(script_dir, output_folder, filename="spending_report.html", open_browser=True):
    """Start the local autosave server and block until Ctrl+C. Falls back
    to just printing where the static file is if a port can't be bound."""
    port = _find_free_port()
    static_path = os.path.join(output_folder, filename)

    if port is None:
        print("Couldn't find a free local port, so autosave won't be available this run.")
        print(f"You can still open {static_path} directly in a browser - sorting and budgeting")
        print("will work, but use the 'Export overrides.csv' / 'Export budgets.json' buttons in")
        print("the Settings screen to save your changes instead of autosave.")
        return

    handler_cls = make_handler(script_dir, output_folder)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler_cls)
    url = f"http://127.0.0.1:{port}/{filename}"

    print(f"\nMore Monies is running at: {url}")
    print("Sorting, budgeting, grouping subscriptions, or adding a category now saves straight")
    print(f"to {config.OVERRIDES_FILENAME} / {config.BUDGETS_FILENAME} / {config.SUBSCRIPTION_GROUPS_FILENAME} /")
    print(f"{config.CUSTOM_CATEGORIES_FILENAME} next to main.py - no downloading or moving files needed.")
    print("Press Ctrl+C here when you're done playing to stop the local server.\n")

    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your corrections and budgets are saved - run 'python main.py' any time to pick back up.")
    finally:
        httpd.server_close()
