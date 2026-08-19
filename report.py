"""
report.py
=========
Builds "More Monies" - a single self-contained HTML file
(output/spending_report.html) that turns your categorized spending into a
retro arcade-style game: sort transactions into category folders, set
budgets, browse every transaction, watch a monthly spending chart, and play
with a savings-projection slider.

All the "screens" are rendered client-side by JavaScript from one embedded
JSON blob (see _build_data() below) - report.py's job is just computing
that data with pandas/analyze.py and handing it to the page. The pixel font
is embedded as base64 (pixel_font.py) so the file works fully offline, even
double-clicked with no server running. Actions taken *in* the game (sorting
a transaction, setting a budget) are autosaved to overrides.csv/budgets.json
via fetch() calls to server.py when the page is served locally - see
main.py/server.py. Nothing here makes a network call anywhere else.
"""

import json
from datetime import datetime

import config
import pixel_font


def _esc_json_for_script_tag(data_json):
    # Prevent a transaction description (or any string) containing the
    # literal text "</script>" from breaking out of the <script> block.
    # "\/" is valid JSON and JS treats it identically to "/".
    return data_json.replace("</", "<\\/")


def _transactions_json(df):
    if df is None or df.empty:
        return []
    d = df.sort_values("date", ascending=False).reset_index(drop=True)
    has_exclude = "exclude_from_spending" in d.columns
    has_override = "is_manual_override" in d.columns
    has_shared = "shared" in d.columns
    has_split = "split_percent" in d.columns
    has_trip = "trip_cancelled" in d.columns
    has_trip_note = "trip_note" in d.columns
    has_reconciled = "reconciled" in d.columns
    out = []
    for i, r in d.iterrows():
        out.append({
            "id": int(i),
            "date": r["date"].date().isoformat(),
            "description": str(r["description"]),
            "amount": round(float(r["amount"]), 2),
            "category": str(r["category"]),
            "account": str(r["account"]),
            "accountType": str(r["account_type"]),
            "sourceFile": str(r["source_file"]),
            "exclude": bool(r["exclude_from_spending"]) if has_exclude else False,
            "manualOverride": bool(r["is_manual_override"]) if has_override else False,
            "shared": bool(r["shared"]) if has_shared else False,
            "splitPercent": float(r["split_percent"]) if has_split else config.DEFAULT_SPLIT_PERCENT,
            "tripCancelled": bool(r["trip_cancelled"]) if has_trip else False,
            "tripNote": str(r["trip_note"]) if has_trip_note and r["trip_note"] else "",
            "reconciled": bool(r["reconciled"]) if has_reconciled else False,
        })
    return out


def _build_data(df, subscriptions_df, cuts, savings_plan, budgets, extra_categories=None,
                 recurring_allowlist=None, dismissed_reconciliations=None, saved_layout=None,
                 music_files=None, investment_summary=None):
    date_min = df["date"].min().date().isoformat() if not df.empty else None
    date_max = df["date"].max().date().isoformat() if not df.empty else None

    savings_plan = savings_plan or {}
    income_info = savings_plan.get("income_info")
    savings_static = {k: v for k, v in savings_plan.items() if k != "income_info"}

    subs_records = (
        subscriptions_df.to_dict("records")
        if subscriptions_df is not None and not subscriptions_df.empty
        else []
    )

    all_categories = sorted(set(config.ALL_CATEGORIES) | set(extra_categories or []))

    return {
        "meta": {
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "dateMin": date_min,
            "dateMax": date_max,
            "nTxns": int(len(df)),
        },
        "config": {
            "categories": all_categories,
            "categoryIcons": config.CATEGORY_ICONS,
            "fallbackIcon": config.FALLBACK_ICON,
            "sorterPrimary": config.SORTER_PRIMARY_CATEGORIES,
            "essentialCategories": sorted(config.ESSENTIAL_CATEGORIES),
            "transferCategory": config.TRANSFER_CATEGORY,
            "savingsCategory": config.SAVINGS_CATEGORY,
            "fallbackCategory": config.FALLBACK_CATEGORY,
            "largeThreshold": config.LARGE_TRANSACTION_REVIEW_THRESHOLD,
            "savingsRateTarget": config.SAVINGS_RATE_TARGET,
            "defaultReturnRate": config.DEFAULT_ANNUAL_RETURN_RATE,
            "defaultProjectionYears": config.PROJECTION_YEARS_DEFAULT,
            "defaultSplitPercent": config.DEFAULT_SPLIT_PERCENT,
            "recurringAmountTolerance": config.RECURRING_BILL_AMOUNT_TOLERANCE,
        },
        "transactions": _transactions_json(df),
        "subscriptions": subs_records,
        "cuts": cuts or [],
        "incomeInfo": income_info,
        "savingsPlan": savings_static,
        "budgets": budgets or {},
        "recurringAllowlist": recurring_allowlist or [],
        "dismissedReconciliations": dismissed_reconciliations or [],
        "savedLayout": saved_layout,
        "musicFiles": music_files or {},
        "investmentSummary": investment_summary,
    }


def build_report(df, category_totals_s, monthly_totals_s, monthly_pivot,
                  subscriptions_df, cuts, savings_plan, output_path,
                  monthly_avg_s=None, n_months=None, review_df=None, excluded_df=None,
                  budgets=None, extra_categories=None, recurring_allowlist=None,
                  dismissed_reconciliations=None, saved_layout=None, music_files=None,
                  investment_summary=None):
    # category_totals_s / monthly_totals_s / monthly_pivot / monthly_avg_s /
    # n_months / review_df / excluded_df are accepted for backwards
    # compatibility with main.py's call signature, but the game recomputes
    # all of this itself, live, client-side from DATA.transactions (so
    # sorting/budgeting updates it instantly without re-running python).
    # The one thing that can't be recomputed from transactions alone -
    # detected income and the subscription/cuts scan - is passed through
    # as a snapshot from the last `python main.py` run.
    data = _build_data(df, subscriptions_df, cuts, savings_plan, budgets, extra_categories,
                        recurring_allowlist, dismissed_reconciliations, saved_layout, music_files,
                        investment_summary)
    data_json = _esc_json_for_script_tag(json.dumps(data, default=str))

    audio_tags = ""
    if music_files:
        if music_files.get("menu"):
            audio_tags += (f'<audio id="menu-music" src="{music_files["menu"]}" '
                            f'loop preload="auto"></audio>\n')
        if music_files.get("game"):
            audio_tags += (f'<audio id="game-music" src="{music_files["game"]}" '
                            f'loop preload="auto"></audio>\n')

    html = _HTML_TEMPLATE
    html = html.replace("__FONT_B64__", pixel_font.FONT_B64)
    html = html.replace("__DATA_JSON__", data_json)
    html = html.replace("__AUDIO_TAGS__", audio_tags)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    return output_path


# =============================================================================
# HTML / CSS / JS template. Kept as one raw string (not an f-string) so none
# of the CSS/JS braces or backslashes need escaping - __TOKENS__ are swapped
# in with plain str.replace() in build_report() above.
# =============================================================================
_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>More Monies</title>
<style>
@font-face {
  font-family: 'Press Start 2P';
  src: url(data:font/woff2;base64,__FONT_B64__) format('woff2');
  font-weight: normal;
  font-style: normal;
  font-display: swap;
}
:root {
  --mm-purple: #4a2f7a;
  --mm-purple-dark: #1c0f38;
  --mm-purple-darker: #100822;
  --mm-grid: #8ef07c;
  --mm-pink: #ff5fa2;
  --mm-cyan: #4ce0ff;
  --mm-gold: #ffcb3d;
  --mm-gold-dark: #9c6b0b;
  --mm-green: #4ade80;
  --mm-red: #ff5c5c;
  --mm-cream: #f3e6c8;
  --mm-ink: #2a1f14;
  --font-pixel: 'Press Start 2P', 'Courier New', monospace;
  --font-body: 'Courier New', Consolas, monospace;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; min-height: 100%;
  background: #05030c;
  color: #f0eefa;
  font-family: var(--font-body);
  font-size: 15px;
  overflow-x: hidden;
}
h1, h2, h3 { font-family: var(--font-pixel); font-weight: normal; }
button { font-family: var(--font-body); }
a { color: var(--mm-cyan); }

#page-wrap { max-width: 900px; margin: 0 auto; padding: 18px 12px 40px; }

#crt {
  position: relative;
  border-radius: 22px;
  border: 10px solid #120a24;
  box-shadow: 0 0 0 3px #000, 0 24px 60px rgba(0,0,0,.7), inset 0 0 50px rgba(0,0,0,.55);
  overflow: hidden;
  background: #000;
}
#vignette {
  position: absolute; inset: 0; z-index: 9; pointer-events: none;
  box-shadow: inset 0 0 90px 30px rgba(0,0,0,.75);
}
#screen {
  position: relative;
  min-height: 600px;
  background: radial-gradient(ellipse at 50% 20%, var(--mm-purple) 0%, var(--mm-purple-dark) 55%, var(--mm-purple-darker) 100%);
  overflow: hidden;
  user-select: none; -webkit-user-select: none; -webkit-user-drag: none;
}
/* Text inputs/textareas need normal text selection to be usable, even
   though the game area around them has it disabled above. */
#screen input, #screen textarea, #screen select { user-select: text; -webkit-user-select: text; }
#grid-bg {
  position: absolute; left: -20%; right: -20%; bottom: 0; height: 55%;
  background-image:
    repeating-linear-gradient(90deg, var(--mm-grid) 0, var(--mm-grid) 2px, transparent 2px, transparent 46px),
    repeating-linear-gradient(0deg, var(--mm-grid) 0, var(--mm-grid) 2px, transparent 2px, transparent 46px);
  opacity: .28;
  transform: perspective(280px) rotateX(58deg);
  transform-origin: bottom center;
  animation: gridmove 2.4s linear infinite;
}
@keyframes gridmove { from { background-position: 0 0, 0 0; } to { background-position: 0 46px, 0 0; } }
#stars {
  position: absolute; inset: 0; opacity: .5;
  background-image:
    radial-gradient(1.5px 1.5px at 10% 15%, #fff, transparent),
    radial-gradient(1.5px 1.5px at 80% 10%, #fff, transparent),
    radial-gradient(1px 1px at 60% 25%, #fff, transparent),
    radial-gradient(1px 1px at 30% 8%, #fff, transparent),
    radial-gradient(1.5px 1.5px at 92% 30%, #fff, transparent),
    radial-gradient(1px 1px at 45% 18%, #fff, transparent);
}
#coin-field { position: absolute; inset: 0; overflow: hidden; pointer-events: none; z-index: 2; }
.float-coin {
  position: absolute; font-size: 20px; opacity: .85;
  filter: drop-shadow(0 0 4px rgba(255,203,61,.8));
  animation: floaty 5s ease-in-out infinite;
}
@keyframes floaty {
  0%, 100% { transform: translateY(0) rotate(-6deg); }
  50% { transform: translateY(-16px) rotate(6deg); }
}

#topbar {
  position: relative; z-index: 6;
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px 0;
}
.pixel-btn {
  font-family: var(--font-pixel);
  font-size: 10px;
  text-transform: uppercase;
  background: var(--mm-cyan);
  color: #0a0a14;
  border: 3px solid #0a0a14;
  box-shadow: 3px 3px 0 #000;
  padding: 9px 12px;
  cursor: pointer;
  border-radius: 2px;
  line-height: 1.4;
}
.pixel-btn:active { transform: translate(2px, 2px); box-shadow: 1px 1px 0 #000; }
.pixel-btn.pink { background: var(--mm-pink); color: #24001a; }
.pixel-btn.gold { background: var(--mm-gold); color: #3a2600; }
.pixel-btn.green { background: var(--mm-green); color: #06280f; }
.pixel-btn.ghost { background: transparent; color: #fff; box-shadow: none; border-color: rgba(255,255,255,.5); }
.pixel-btn.small { font-size: 9px; padding: 6px 9px; }
.pixel-btn:disabled { opacity: .4; cursor: default; }

#coin-counter {
  font-family: var(--font-pixel); font-size: 13px; color: var(--mm-gold);
  text-shadow: 2px 2px 0 #000;
  display: flex; align-items: center; gap: 6px;
  background: rgba(0,0,0,.35); border: 2px solid rgba(255,203,61,.5);
  border-radius: 20px; padding: 6px 12px;
}
#server-badge {
  font-family: var(--font-body); font-size: 11px; margin-left: 10px;
  color: #ccc; opacity: .85;
}
#server-badge.ok { color: var(--mm-green); }
#server-badge.bad { color: var(--mm-red); }

#screen-root { position: relative; z-index: 6; padding: 14px 20px 30px; }

.pixel-title {
  font-family: var(--font-pixel);
  font-size: 26px;
  color: var(--mm-cyan);
  text-align: center;
  margin: 6px 0 4px;
  text-shadow: 3px 3px 0 #000, -1px -1px 0 var(--mm-pink);
  letter-spacing: 1px;
}
.screen-title {
  font-family: var(--font-pixel);
  font-size: 16px;
  color: var(--mm-pink);
  text-shadow: 2px 2px 0 #000;
  margin: 4px 0 16px;
  text-align: center;
}
.subtitle { text-align: center; color: #d8d0f0; opacity: .8; font-size: 12px; margin-bottom: 18px; }

.mascot-row { display: flex; align-items: flex-end; gap: 12px; margin: 18px 0 8px; }
.mascot-badge {
  flex: 0 0 auto; width: 58px; height: 58px; border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #ffe9b0, var(--mm-gold-dark));
  border: 3px solid #000; box-shadow: 3px 3px 0 #000;
  display: flex; align-items: center; justify-content: center; font-size: 30px;
  animation: bob 2.6s ease-in-out infinite;
}
@keyframes bob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-5px); } }
.speech-bubble {
  position: relative; flex: 1 1 auto;
  background: rgba(6,4,16,.85); border: 2px solid var(--mm-green);
  border-radius: 6px; padding: 10px 12px;
  font-family: var(--font-pixel); font-size: 10px; line-height: 1.6; color: #eafff0;
}
.speech-bubble::before {
  content: ""; position: absolute; left: -9px; bottom: 14px;
  border: 6px solid transparent; border-right-color: var(--mm-green);
}

.menu-list { display: flex; flex-direction: column; gap: 10px; margin-top: 18px; }
.menu-item {
  font-family: var(--font-pixel); font-size: 12px; text-align: left;
  background: rgba(10,6,24,.55); color: #fff;
  border: 2px solid rgba(255,255,255,.35);
  border-radius: 6px; padding: 14px 16px;
  display: flex; align-items: center; justify-content: space-between;
  cursor: pointer;
}
.menu-item:hover { border-color: var(--mm-cyan); background: rgba(76,224,255,.12); }
.menu-item .mi-left { display: flex; align-items: center; gap: 12px; }
.menu-item .mi-icon { font-size: 20px; }
.menu-badge {
  font-family: var(--font-pixel); font-size: 10px; background: var(--mm-pink); color: #24001a;
  border-radius: 10px; padding: 4px 8px; border: 2px solid #000;
}

.card {
  background: rgba(6,4,16,.5); border: 2px solid rgba(255,255,255,.18);
  border-radius: 10px; padding: 14px 16px; margin: 12px 0;
}
.card.warn { border-color: var(--mm-gold); background: rgba(156,107,11,.15); }
.card.good { border-color: var(--mm-green); background: rgba(74,222,128,.1); }
.note { font-size: 12px; color: #cfc8e6; opacity: .85; line-height: 1.5; }

.stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px,1fr)); gap: 10px; margin: 12px 0; }
.stat { background: rgba(0,0,0,.35); border: 2px solid rgba(255,255,255,.15); border-radius: 8px; padding: 10px 12px; }
.stat .stat-label { font-size: 10px; text-transform: uppercase; opacity: .75; letter-spacing: .5px; }
.stat .stat-value { font-family: var(--font-pixel); font-size: 15px; margin-top: 6px; color: var(--mm-cyan); }
.stat.highlight .stat-value { color: var(--mm-gold); }

/* --- Transaction Sorter --- */
.receipt {
  background: var(--mm-cream); color: var(--mm-ink); border-radius: 6px;
  padding: 14px 16px; box-shadow: 0 6px 0 rgba(0,0,0,.35);
  font-family: var(--font-body);
  max-height: 300px; overflow-y: auto;
}
.receipt-row {
  display: grid; grid-template-columns: 74px 1fr auto; gap: 8px;
  padding: 7px 4px; border-bottom: 1px dashed #b8a877; font-size: 13px; cursor: grab;
  align-items: center;
}
.receipt-row:last-child { border-bottom: none; }
.receipt-row:hover { background: rgba(0,0,0,.06); }
.receipt-row.selected { background: rgba(76,224,255,.25); outline: 2px solid #2b8fa8; border-radius: 4px; }
.receipt-row .rr-date { opacity: .7; font-size: 11px; }
.receipt-row .rr-amt { font-weight: bold; text-align: right; }
.receipt-empty { text-align: center; padding: 30px 10px; font-family: var(--font-pixel); font-size: 11px; color: #6b5a2c; }

.reason-badge {
  font-size: 9px; border-radius: 8px; padding: 2px 6px; margin-left: 6px; white-space: nowrap; vertical-align: middle;
}
.reason-badge.unknown { background: rgba(255,203,61,.25); color: #7a5312; border: 1px solid #b8860b; }
.reason-badge.large { background: rgba(76,224,255,.2); color: #1c5c6b; border: 1px solid #2b8fa8; }
.reason-badge.dup {
  background: rgba(74,222,128,.25); color: #1d6b3a; border: 1px solid #2f9e5c; cursor: pointer; font-weight: bold;
}
.reason-badge.dup:hover { background: rgba(74,222,128,.4); }

.layout-row {
  display: flex; align-items: center; gap: 8px; padding: 8px 6px;
  border-bottom: 1px solid rgba(255,255,255,.08);
}
.layout-row .lr-icon { font-size: 16px; flex: 0 0 auto; }
.layout-row .lr-name { flex: 1 1 auto; font-size: 12.5px; }
.layout-row .lr-controls { display: flex; gap: 4px; flex: 0 0 auto; }

.drag-ghost {
  position: fixed; z-index: 70; opacity: .9; pointer-events: none;
  box-shadow: 0 10px 24px rgba(0,0,0,.5); transform: scale(1.03); border-radius: 6px;
  user-select: none; -webkit-user-select: none;
}
.drag-source { opacity: .35; }
.folder-tile.drag-over, .reconcile-card.drag-over {
  outline: 3px solid var(--mm-green); transform: scale(1.06); filter: brightness(1.15);
}

.picked-panel {
  margin: 14px 0; background: rgba(0,0,0,.4); border: 2px solid var(--mm-cyan);
  border-radius: 8px; padding: 12px 14px;
}
.picked-panel .pp-desc { font-family: var(--font-pixel); font-size: 11px; color: #fff; margin-bottom: 6px; }
.picked-panel .pp-meta { font-size: 12px; opacity: .8; margin-bottom: 10px; }
.exclude-toggle { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 4px; cursor: pointer; }
.exclude-toggle input { width: 16px; height: 16px; }
.sub-field { display: flex; align-items: center; gap: 6px; font-size: 12px; margin: 4px 0 10px 24px; flex-wrap: wrap; }
.sub-field .pixel-input.tiny { width: 55px; padding: 5px 6px; text-align: center; }
.sub-field .pixel-input { flex: 1; min-width: 160px; }

.folder-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(84px, 1fr)); gap: 10px; margin-top: 14px; }
.folder-tile {
  background: linear-gradient(180deg, #f6c85a, #e0a52f);
  border: 2px solid #7a5312; border-radius: 5px;
  padding: 10px 6px 8px; text-align: center; cursor: pointer;
  color: #3a2600; position: relative;
}
.folder-tile::before {
  content: ""; position: absolute; top: -7px; left: 8px; width: 34%; height: 8px;
  background: #e0a52f; border: 2px solid #7a5312; border-bottom: none; border-radius: 3px 3px 0 0;
}
.folder-tile:hover { filter: brightness(1.12); }
.folder-tile:active { transform: translateY(2px); }
.folder-tile.bump { animation: bump .35s ease; }
@keyframes bump { 0% { transform: scale(1); } 40% { transform: scale(1.18); } 100% { transform: scale(1); } }
.folder-tile .ft-icon { font-size: 22px; display: block; }
.folder-tile .ft-label { font-family: var(--font-pixel); font-size: 8px; margin-top: 6px; display: block; line-height: 1.3; }

.sorted-flash {
  position: fixed; left: 50%; top: 40%; transform: translate(-50%,-50%);
  font-family: var(--font-pixel); font-size: 22px; color: var(--mm-green);
  text-shadow: 3px 3px 0 #000; z-index: 50; pointer-events: none;
  animation: flashpop .8s ease forwards;
}
@keyframes flashpop {
  0% { opacity: 0; transform: translate(-50%,-50%) scale(.4); }
  25% { opacity: 1; transform: translate(-50%,-50%) scale(1.1); }
  70% { opacity: 1; transform: translate(-50%,-50%) scale(1); }
  100% { opacity: 0; transform: translate(-50%,-70%) scale(1); }
}
.coin-pop {
  position: fixed; font-family: var(--font-pixel); font-size: 14px; color: var(--mm-gold);
  text-shadow: 2px 2px 0 #000; z-index: 50; pointer-events: none;
  animation: coinpop 1s ease forwards;
}
@keyframes coinpop {
  0% { opacity: 0; transform: translateY(0); }
  20% { opacity: 1; }
  100% { opacity: 0; transform: translateY(-40px); }
}
.progress-line { font-family: var(--font-pixel); font-size: 10px; color: #cfe8ff; margin: 10px 0; text-align: center; }

.other-select-wrap { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
select.pixel-select {
  font-family: var(--font-body); font-size: 13px; padding: 7px 8px;
  background: #1b1030; color: #fff; border: 2px solid rgba(255,255,255,.4); border-radius: 4px;
}

/* --- Transactions table --- */
.toolbar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
input.pixel-input {
  font-family: var(--font-body); font-size: 13px; padding: 8px 10px;
  background: rgba(255,255,255,.08); color: #fff; border: 2px solid rgba(255,255,255,.35); border-radius: 4px;
}
input.pixel-input::placeholder { color: #b8b0d8; }
table.data-table { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 540px; }
#txn-table-wrap { overflow-x: auto; max-width: 100%; }
table.data-table th {
  text-align: left; font-family: var(--font-pixel); font-size: 9px; color: var(--mm-cyan);
  padding: 8px 6px; border-bottom: 2px solid rgba(76,224,255,.4); cursor: pointer; white-space: nowrap;
}
table.data-table td { padding: 7px 6px; border-bottom: 1px solid rgba(255,255,255,.08); vertical-align: middle; }
table.data-table tr:hover td { background: rgba(255,255,255,.04); }
table.data-table td.amt { text-align: right; font-variant-numeric: tabular-nums; }
.pager { display: flex; justify-content: center; align-items: center; gap: 12px; margin-top: 12px; font-size: 12px; }
.excl-tag { font-size: 10px; background: rgba(255,92,92,.2); color: var(--mm-red); border: 1px solid var(--mm-red); border-radius: 8px; padding: 2px 6px; margin-left: 6px; }
.mini-badge {
  font-size: 9px; border-radius: 8px; padding: 2px 6px; margin-left: 5px; white-space: nowrap;
  display: inline-block; vertical-align: middle;
}
.mini-badge.shared { background: rgba(76,224,255,.18); color: var(--mm-cyan); border: 1px solid var(--mm-cyan); }
.mini-badge.trip { background: rgba(255,203,61,.18); color: var(--mm-gold); border: 1px solid var(--mm-gold); }
.flags-cell { display: flex; gap: 4px; white-space: nowrap; }
.flag-btn {
  font-size: 13px; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.25);
  border-radius: 5px; padding: 3px 5px; cursor: pointer; opacity: .45; line-height: 1;
}
.flag-btn.active { opacity: 1; background: rgba(76,224,255,.18); border-color: var(--mm-cyan); }

/* --- Budgets --- */
.budget-row { margin: 14px 0; }
.budget-row .br-top { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 6px; font-size: 13px; }
.budget-row .br-name { display: flex; align-items: center; gap: 8px; }
.budget-row .br-amt-input {
  width: 90px; text-align: right; font-family: var(--font-body); font-size: 13px;
  background: rgba(255,255,255,.08); color: var(--mm-gold); border: 2px solid rgba(255,203,61,.4); border-radius: 4px; padding: 4px 6px;
}
input[type=range] { width: 100%; accent-color: var(--mm-cyan); }
.meter { height: 14px; border-radius: 8px; background: rgba(255,255,255,.1); overflow: hidden; border: 2px solid rgba(0,0,0,.5); margin-top: 6px; }
.meter-fill { height: 100%; transition: width .25s ease; }
.meter-fill.ok { background: var(--mm-green); }
.meter-fill.warn { background: var(--mm-gold); }
.meter-fill.over { background: var(--mm-red); }
.budget-status { font-size: 11px; margin-top: 4px; opacity: .85; }

/* --- Spending chart --- */
.bars-wrap { display: flex; align-items: flex-end; gap: 10px; height: 220px; padding: 10px 4px 0; overflow-x: auto; }
.bar-col { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; min-width: 34px; height: 100%; flex: 1; cursor: pointer; }
.bar-stack { width: 100%; max-width: 34px; display: flex; flex-direction: column-reverse; border-radius: 3px 3px 0 0; overflow: hidden; border: 1px solid rgba(0,0,0,.4); }
.bar-seg { width: 100%; }
.bar-col:hover .bar-stack { filter: brightness(1.25); outline: 2px solid var(--mm-cyan); }
.bar-month { font-size: 9px; margin-top: 6px; font-family: var(--font-pixel); opacity: .8; }
.legend { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; font-size: 11px; }
.legend-item { display: flex; align-items: center; gap: 5px; }
.legend-swatch { width: 11px; height: 11px; border-radius: 2px; display: inline-block; }
.bar-tooltip {
  position: fixed; background: rgba(5,3,12,.95); border: 2px solid var(--mm-cyan); border-radius: 6px;
  padding: 8px 10px; font-size: 12px; z-index: 40; pointer-events: none; max-width: 220px;
}
.leaderboard-row { display: flex; align-items: center; gap: 10px; padding: 8px 4px; border-bottom: 1px solid rgba(255,255,255,.08); cursor: pointer; }
.leaderboard-row .lb-rank { font-family: var(--font-pixel); font-size: 10px; color: var(--mm-gold); width: 22px; }
.leaderboard-row .lb-bar-track { flex: 1; height: 10px; background: rgba(255,255,255,.08); border-radius: 6px; overflow: hidden; }
.leaderboard-row .lb-bar-fill { height: 100%; background: linear-gradient(90deg, var(--mm-pink), var(--mm-cyan)); }
.leaderboard-row .lb-amt { font-size: 12px; width: 130px; text-align: right; font-variant-numeric: tabular-nums; }
.trend-panel { display: none; padding: 8px 4px 4px 32px; }
.trend-panel.open { display: block; }
.trend-row { display: grid; grid-template-columns: 60px 1fr 80px; gap: 8px; align-items: center; font-size: 11px; padding: 3px 0; }
.trend-bar-track { height: 8px; background: rgba(255,255,255,.08); border-radius: 5px; overflow: hidden; }
.trend-bar-fill { height: 100%; background: var(--mm-gold); }
.txn-drilldown-toggle { padding: 4px 4px 4px 32px; }
.cat-txn-wrap {
  padding: 8px 4px 4px 32px; max-height: 320px; overflow-y: auto;
  background: rgba(0,0,0,.2); border-radius: 6px; margin: 4px 0 8px;
}
.cat-txn-list { display: flex; flex-direction: column; }
.cat-txn-row {
  display: grid; grid-template-columns: 62px 1fr auto; gap: 8px;
  padding: 6px 8px; border-bottom: 1px solid rgba(255,255,255,.07); font-size: 11.5px; cursor: pointer;
}
.cat-txn-row:last-child { border-bottom: none; }
.cat-txn-row:hover { background: rgba(255,255,255,.05); }
.cat-txn-row .ctr-date { opacity: .65; font-size: 10px; }
.cat-txn-row .ctr-desc { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cat-txn-row .ctr-amt { font-variant-numeric: tabular-nums; text-align: right; }

/* --- Projections --- */
.slider-row { margin: 16px 0; }
.slider-row .sl-label { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 6px; }
.slider-row .sl-val { color: var(--mm-gold); font-family: var(--font-pixel); font-size: 11px; }
.proj-big { text-align: center; margin: 18px 0; }
.proj-big .pb-label { font-size: 11px; opacity: .8; text-transform: uppercase; letter-spacing: .5px; }
.proj-big .pb-value { font-family: var(--font-pixel); font-size: 26px; color: var(--mm-gold); text-shadow: 2px 2px 0 #000; margin-top: 6px; }
.proj-chart { display: flex; align-items: flex-end; gap: 6px; height: 200px; padding: 10px 4px 0; overflow-x: auto; }
.proj-col { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; min-width: 30px; flex: 1; }
.proj-bar { width: 100%; max-width: 26px; background: linear-gradient(180deg, var(--mm-cyan), var(--mm-pink)); border-radius: 3px 3px 0 0; border: 1px solid rgba(0,0,0,.4); transition: height .3s ease; }
.proj-year { font-size: 9px; margin-top: 6px; opacity: .8; }
.proj-topper { font-size: 14px; margin-bottom: 2px; }

/* --- Money Leaks --- */
.leak-row { display: flex; justify-content: space-between; align-items: flex-start; padding: 10px 4px; border-bottom: 1px solid rgba(255,255,255,.08); gap: 10px; }
.leak-row.selectable { cursor: pointer; }
.leak-row.leak-selected { background: rgba(76,224,255,.12); outline: 2px solid var(--mm-cyan); border-radius: 6px; }
.leak-row .lk-name { font-size: 13px; }
.leak-row .lk-sub { font-size: 11px; opacity: .7; margin-top: 2px; }
.leak-row .lk-amt { font-family: var(--font-pixel); font-size: 12px; color: var(--mm-gold); white-space: nowrap; text-align: right; }
.price-badge {
  font-family: var(--font-pixel); font-size: 8px; background: rgba(255,92,92,.2); color: var(--mm-red);
  border: 1px solid var(--mm-red); border-radius: 8px; padding: 3px 6px; margin-left: 6px; vertical-align: middle;
}
.price-history { font-size: 11px; opacity: .85; margin-top: 6px; line-height: 1.7; }
.ph-entry { white-space: nowrap; }
.ph-dates { opacity: .65; font-size: 10px; }

/* --- Reconcile Refunds --- */
.reconcile-pair { display: flex; align-items: stretch; gap: 8px; margin: 10px 0 4px; }
.reconcile-card {
  flex: 1; background: rgba(0,0,0,.35); border: 2px solid rgba(255,255,255,.2); border-radius: 8px;
  padding: 10px; font-size: 11px; min-width: 0;
}
.reconcile-card.charge { border-color: rgba(255,92,92,.5); }
.reconcile-card.credit { border-color: rgba(74,222,128,.5); cursor: grab; }
.reconcile-card .rc-label { font-family: var(--font-pixel); font-size: 8px; opacity: .7; margin-bottom: 4px; }
.reconcile-card.charge .rc-label { color: var(--mm-red); }
.reconcile-card.credit .rc-label { color: var(--mm-green); }
.reconcile-card .rc-desc { font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.reconcile-card .rc-meta { font-size: 10px; opacity: .7; margin-top: 4px; }
.reconcile-card .rc-amt { font-family: var(--font-pixel); font-size: 12px; color: var(--mm-gold); margin-top: 6px; }
.reconcile-link { display: flex; align-items: center; justify-content: center; font-size: 18px; color: var(--mm-cyan); flex: 0 0 auto; }

.disclaimer { font-size: 11px; opacity: .65; margin-top: 26px; text-align: center; line-height: 1.6; }
.back-link { display: block; text-align: center; margin-top: 20px; }

@media (max-width: 560px) {
  .pixel-title { font-size: 19px; }
  .stats-grid { grid-template-columns: repeat(2, 1fr); }
  table.data-table { font-size: 11px; }
}
</style>
</head>
<body>
<div id="page-wrap">
  <div id="crt">
    <div id="vignette"></div>
    <div id="screen">
      <div id="stars"></div>
      <div id="grid-bg"></div>
      <div id="coin-field"></div>
      <div id="topbar">
        <button class="pixel-btn ghost small" id="back-btn" data-action="go" data-screen="menu" style="visibility:hidden">◀ MENU</button>
        <div style="display:flex;align-items:center;">
          <button class="pixel-btn ghost small" id="music-toggle" data-action="toggle-music" title="Toggle music">🔊</button>
          <div id="coin-counter">🪙 <span id="coin-count">0</span></div>
          <span id="server-badge">checking save…</span>
        </div>
      </div>
      <div id="screen-root"></div>
      __AUDIO_TAGS__
    </div>
  </div>
  <p class="disclaimer">
    More Monies runs entirely on this machine from your own transaction exports (see config.py
    for the categorization/savings-math rules). It's a rule-based heuristic tool, not a licensed
    financial advisor - treat budgets, cut suggestions, and projections as a starting point, not
    a guarantee. No data leaves this computer.
  </p>
</div>

<script>
const DATA = __DATA_JSON__;

/* ---------------------------------------------------------------------
   Helpers
--------------------------------------------------------------------- */
function money(v) {
  v = Number(v) || 0;
  var sign = v < 0 ? '-' : '';
  return sign + '$' + Math.abs(v).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
}
function moneyShort(v) {
  v = Number(v) || 0;
  var sign = v < 0 ? '-' : '';
  var a = Math.abs(v);
  if (a >= 1000000) return sign + '$' + (a/1000000).toFixed(1) + 'M';
  if (a >= 1000) return sign + '$' + (a/1000).toFixed(1) + 'k';
  return sign + '$' + a.toFixed(0);
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, function(c) {
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
  });
}
function icon(cat) { return DATA.config.categoryIcons[cat] || DATA.config.fallbackIcon; }
function byId(id) { return document.getElementById(id); }
function normalizeMerchant(description) {
  var s = String(description || '').toUpperCase();
  s = s.replace(/\d{4,}/g, '');
  s = s.replace(/[#*].*/, '');
  s = s.replace(/\s{2,}/g, ' ');
  return s.trim().slice(0, 40);
}

/* ---------------------------------------------------------------------
   State
--------------------------------------------------------------------- */
function loadCoins() {
  try { return parseInt(localStorage.getItem('moremonies_coins') || '0', 10) || 0; }
  catch (e) { return 0; }
}
function saveCoinsLocal() {
  try { localStorage.setItem('moremonies_coins', String(state.coins)); } catch (e) {}
}
function loadMusicPref() {
  try { return localStorage.getItem('moremonies_music_muted') === '1'; }
  catch (e) { return false; }
}
function saveMusicPrefLocal() {
  try { localStorage.setItem('moremonies_music_muted', state.musicMuted ? '1' : '0'); } catch (e) {}
}

var state = {
  screen: 'menu',
  txns: DATA.transactions.map(function(t) { return Object.assign({}, t); }),
  budgets: Object.assign({}, DATA.budgets),
  subscriptions: DATA.subscriptions.map(function(s) { return Object.assign({}, s); }),
  recurringAllowlist: (DATA.recurringAllowlist || []).map(function(e) { return Object.assign({}, e); }),
  dismissedReconciliations: (DATA.dismissedReconciliations || []).map(function(p) { return p.slice(); }),
  categoryLayout: DATA.savedLayout ? {pinned: DATA.savedLayout.pinned.slice(), other: (DATA.savedLayout.other || []).slice()} : null,
  musicMuted: loadMusicPref(),
  mergeMode: false,
  mergeSelected: [],
  coins: loadCoins(),
  serverOk: null,
  picked: null,
  multiPicked: [],
  multiSelectMode: false,
  pickedExclude: false,
  pickedShared: false,
  pickedSplitPercent: DATA.config.defaultSplitPercent,
  pickedTripCancelled: false,
  pickedTripNote: '',
  otherOpen: false,
  txnQuery: '',
  txnCat: 'all',
  txnSortCol: 'date',
  txnSortDir: 'desc',
  txnPage: 0,
  txnPageSize: 25,
  budgetRewarded: {},
  expandedCat: null,
  txnDrilldownCat: null,
  proj: { monthly: null, rate: DATA.config.defaultReturnRate * 100, years: DATA.config.defaultProjectionYears, start: null }
};

/* ---------------------------------------------------------------------
   Derived stats - recomputed live from state.txns/state.budgets so
   sorting a transaction or moving a budget slider updates everything
   (spending totals, the chart, the savings projection) instantly.
--------------------------------------------------------------------- */
function isSpend(t) { return t.category !== DATA.config.transferCategory && t.category !== DATA.config.savingsCategory && t.amount > 0 && !t.exclude; }

// The effective Sort Transactions folder layout: your saved customization
// (state.categoryLayout, from "✏️ Edit Folders") if you've made one,
// otherwise config.py's default. Any category not in either list yet (a
// brand new custom category, or one added since you last customized the
// layout) falls into "other" automatically rather than vanishing.
function effectiveLayout() {
  var allCats = DATA.config.categories;
  var pinned, other;
  if (state.categoryLayout && state.categoryLayout.pinned && state.categoryLayout.pinned.length) {
    pinned = state.categoryLayout.pinned.filter(function(c) { return allCats.indexOf(c) !== -1; });
    other = (state.categoryLayout.other || []).filter(function(c) { return allCats.indexOf(c) !== -1; });
  } else {
    pinned = DATA.config.sorterPrimary.slice();
    other = [];
  }
  var known = {};
  pinned.forEach(function(c) { known[c] = true; });
  other.forEach(function(c) { known[c] = true; });
  allCats.forEach(function(c) { if (!known[c]) other.push(c); });
  return {pinned: pinned, other: other};
}
function saveLayoutToServer(layout) {
  fetch('/api/save-layout', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({pinned: layout.pinned, other: layout.other})
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}

// Your personal share of a transaction - the full charged amount unless
// it's flagged "shared" (a household/partner expense), in which case only
// splitPercent% of it counts toward YOUR totals/budgets/projections. The
// full amount is still always what's shown in the ledger/Sorter.
function spendAmount(t) {
  if (t.shared) {
    var pct = (t.splitPercent == null ? DATA.config.defaultSplitPercent : t.splitPercent) / 100;
    return Math.round(t.amount * pct * 100) / 100;
  }
  return t.amount;
}

function isAllowlisted(t) {
  if (!state.recurringAllowlist.length) return false;
  var merchant = normalizeMerchant(t.description);
  for (var i = 0; i < state.recurringAllowlist.length; i++) {
    var entry = state.recurringAllowlist[i];
    if (entry.merchant === merchant && entry.amount > 0) {
      var tol = entry.amount * DATA.config.recurringAmountTolerance;
      if (Math.abs(t.amount - entry.amount) <= tol) return true;
    }
  }
  return false;
}

function deriveStats() {
  var spend = state.txns.filter(isSpend);
  var minD = null, maxD = null;
  spend.forEach(function(t) {
    if (!minD || t.date < minD) minD = t.date;
    if (!maxD || t.date > maxD) maxD = t.date;
  });
  var months = 1 / 30.44;
  if (minD && maxD) {
    var days = Math.max((new Date(maxD) - new Date(minD)) / 86400000, 1);
    months = Math.max(days / 30.44, 1 / 30.44);
  }
  var totals = {};
  spend.forEach(function(t) { totals[t.category] = (totals[t.category] || 0) + spendAmount(t); });
  var monthlyAvg = {};
  Object.keys(totals).forEach(function(c) { monthlyAvg[c] = totals[c] / months; });

  var pivot = {};
  spend.forEach(function(t) {
    var m = t.date.slice(0, 7);
    pivot[m] = pivot[m] || {};
    pivot[m][t.category] = (pivot[m][t.category] || 0) + spendAmount(t);
  });

  var essential = 0, discretionary = 0;
  Object.keys(monthlyAvg).forEach(function(c) {
    if (DATA.config.essentialCategories.indexOf(c) !== -1) essential += monthlyAvg[c];
    else discretionary += monthlyAvg[c];
  });
  var totalMonthlySpend = essential + discretionary;

  var income = (DATA.savingsPlan && DATA.savingsPlan.status === 'ok') ? DATA.savingsPlan.monthly_income : 0;
  var leftover = income - totalMonthlySpend;
  var targetMonthly = income * DATA.config.savingsRateTarget;
  var recommended = leftover > 0 ? Math.min(targetMonthly, leftover) : 0;

  var budgetTotal = 0;
  Object.keys(state.budgets).forEach(function(c) { budgetTotal += (Number(state.budgets[c]) || 0); });
  var leftoverIfBudget = income - budgetTotal;

  return {
    spend: spend, months: months, totals: totals, monthlyAvg: monthlyAvg, pivot: pivot,
    essential: essential, discretionary: discretionary, totalMonthlySpend: totalMonthlySpend,
    income: income, leftover: leftover, targetMonthly: targetMonthly, recommended: recommended,
    budgetTotal: budgetTotal, leftoverIfBudget: leftoverIfBudget
  };
}

function reviewQueue() {
  return state.txns.filter(function(t) {
    return t.category !== DATA.config.transferCategory && t.category !== DATA.config.savingsCategory &&
      t.amount > 0 && !t.manualOverride &&
      (t.category === DATA.config.fallbackCategory || t.amount >= DATA.config.largeThreshold) &&
      !isAllowlisted(t);
  }).sort(function(a, b) { return b.amount - a.amount; });
}

// Groups of 2+ queued transactions that look like the same recurring thing
// (same normalized merchant + about the same amount) - e.g. 40+ months of
// the same mortgage Zelle payment, each with a different confirmation
// number in the description so they don't dedupe as literal duplicates.
// Surfaced so they can be selected and categorized together in one action
// instead of one at a time.
function duplicateGroups() {
  var queue = reviewQueue();
  var groups = {};
  queue.forEach(function(t) {
    var key = normalizeMerchant(t.description) + '|' + Math.round(t.amount);
    (groups[key] = groups[key] || []).push(t);
  });
  var result = [];
  Object.keys(groups).forEach(function(k) {
    if (groups[k].length >= 2) result.push(groups[k]);
  });
  result.sort(function(a, b) { return b.length - a.length; });
  return result;
}

/* ---------------------------------------------------------------------
   Autosave (POSTs to server.py; silently no-ops with a status badge if
   the page was opened directly as a file:// URL instead of served)
--------------------------------------------------------------------- */
function updateServerBadge() {
  var el = byId('server-badge');
  if (!el) return;
  if (state.serverOk === true) {
    el.textContent = '🟢 autosaving';
    el.className = 'ok';
  } else if (state.serverOk === false) {
    el.textContent = '🔴 not connected (see Settings)';
    el.className = 'bad';
  } else {
    el.textContent = 'checking save…';
    el.className = '';
  }
}
function pingServer() {
  fetch('/api/ping').then(function(r) { return r.json(); })
    .then(function() { state.serverOk = true; updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}
function saveOverride(txn) {
  fetch('/api/save-override', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      date: txn.date, description: txn.description, amount: txn.amount,
      source_file: txn.sourceFile, category: txn.category, exclude_from_spending: txn.exclude,
      shared: txn.shared, split_percent: txn.splitPercent,
      trip_cancelled: txn.tripCancelled, trip_note: txn.tripNote, reconciled: txn.reconciled
    })
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}
var budgetSaveTimer = null;
function saveBudgetsToServer() {
  clearTimeout(budgetSaveTimer);
  budgetSaveTimer = setTimeout(function() {
    fetch('/api/save-budgets', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({budgets: state.budgets})
    }).then(function(r) { return r.json(); })
      .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
      .catch(function() { state.serverOk = false; updateServerBadge(); });
  }, 400);
}
function saveRecurringToServer(merchant, amount, label) {
  fetch('/api/save-recurring', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({merchant: merchant, amount: amount, label: label})
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}

function applyOverride(txn, opts) {
  if (opts.category !== undefined) txn.category = opts.category;
  if (opts.exclude !== undefined) txn.exclude = opts.exclude;
  if (opts.shared !== undefined) txn.shared = opts.shared;
  if (opts.splitPercent !== undefined) txn.splitPercent = opts.splitPercent;
  if (opts.tripCancelled !== undefined) txn.tripCancelled = opts.tripCancelled;
  if (opts.tripNote !== undefined) txn.tripNote = opts.tripNote;
  if (opts.reconciled !== undefined) txn.reconciled = opts.reconciled;
  txn.manualOverride = true;
  saveOverride(txn);
}

function markRecurring(txn) {
  var merchant = normalizeMerchant(txn.description);
  state.recurringAllowlist.push({merchant: merchant, amount: txn.amount, label: txn.description});
  saveRecurringToServer(merchant, txn.amount, txn.description);
  state.picked = null;
  state.otherOpen = false;
  render();
}

/* ---------------------------------------------------------------------
   Coins / rewards
--------------------------------------------------------------------- */
function renderCoinCounter() { byId('coin-count').textContent = state.coins.toLocaleString(); }
function addCoins(n, x, y) {
  state.coins += n;
  saveCoinsLocal();
  renderCoinCounter();
  var el = document.createElement('div');
  el.className = 'coin-pop';
  el.textContent = '+' + n + ' 🪙';
  el.style.left = (x || 60) + 'px';
  el.style.top = (y || 60) + 'px';
  document.body.appendChild(el);
  setTimeout(function() { el.remove(); }, 1000);
}
function flashSorted() {
  var el = document.createElement('div');
  el.className = 'sorted-flash';
  el.textContent = 'Sorted!';
  document.body.appendChild(el);
  setTimeout(function() { el.remove(); }, 800);
}

/* ---------------------------------------------------------------------
   Navigation
--------------------------------------------------------------------- */
function go(screen) {
  state.screen = screen;
  state.picked = null;
  state.otherOpen = false;
  render();
  updateMusicForScreen();
  byId('screen-root').scrollIntoView({block: 'start', behavior: 'instant'});
}

/* ---------------------------------------------------------------------
   Screen: Main Menu
--------------------------------------------------------------------- */
function screenMenu() {
  var q = reviewQueue().length;
  var r = reconcileCandidates().length;
  var d = deriveStats();
  var tip = q > 0
    ? q + ' transaction' + (q === 1 ? '' : 's') + ' need sorting!'
    : 'Everything is sorted. Nice!';
  var incomeLabel = (DATA.savingsPlan && DATA.savingsPlan.status === 'ok') ? money(d.income) : 'Not detected';
  return ''
    + '<div class="pixel-title">MORE MONIES</div>'
    + '<div class="subtitle">' + esc(DATA.meta.dateMin || '?') + ' &rarr; ' + esc(DATA.meta.dateMax || '?')
    + ' &middot; ' + DATA.meta.nTxns + ' transactions</div>'
    + '<div class="mascot-row">'
    + '  <div class="mascot-badge">🐷</div>'
    + '  <div class="speech-bubble">' + esc(tip) + '</div>'
    + '</div>'
    + '<div class="menu-list">'
    + menuItem('sorter', '🗂️', 'Sort Transactions', q > 0 ? String(q) : null)
    + menuItem('transactions', '📒', 'All Transactions', null)
    + menuItem('budgets', '🎯', 'Set Budgets', null)
    + menuItem('spending', '📊', 'View Spending', null)
    + menuItem('projections', '🌱', 'Savings Projections', null)
    + menuItem('leaks', '🕵️', 'Money Leaks', (state.subscriptions.length + DATA.cuts.length) > 0 ? String(state.subscriptions.length) : null)
    + menuItem('reconcile', '🔄', 'Reconcile Refunds', r > 0 ? String(r) : null)
    + menuItem('settings', '⚙️', 'Settings', null)
    + '</div>'
    + '<div class="stats-grid" style="margin-top:20px;">'
    + stat('Monthly Income', incomeLabel)
    + stat('Monthly Spending', money(d.totalMonthlySpend))
    + stat('Monthly Leftover', money(d.leftover))
    + stat('Recommended Save/mo', money(d.recommended), true)
    + '</div>';
}
function menuItem(screen, ic, label, badge) {
  return '<div class="menu-item" data-action="go" data-screen="' + screen + '">'
    + '<span class="mi-left"><span class="mi-icon">' + ic + '</span>' + esc(label) + '</span>'
    + (badge ? '<span class="menu-badge">' + esc(badge) + '</span>' : '<span>▶</span>')
    + '</div>';
}
function stat(label, value, hl) {
  return '<div class="stat' + (hl ? ' highlight' : '') + '"><div class="stat-label">' + esc(label) + '</div>'
    + '<div class="stat-value">' + value + '</div></div>';
}

/* ---------------------------------------------------------------------
   Screen: Transaction Sorter
--------------------------------------------------------------------- */
function screenSorter() {
  var queue = reviewQueue();
  var html = '<div class="screen-title">🗂️ SORT TRANSACTIONS</div>';
  html += '<p class="note" style="text-align:center;">Tap a transaction below, then tap the folder it belongs in. '
        + 'Uncategorized items and anything &ge; ' + money(DATA.config.largeThreshold) + ' show up here - even if '
        + 'they\'re already correctly categorized (a big recurring bill is still worth a second glance the first time).</p>';

  if (queue.length === 0) {
    html += '<div class="receipt"><div class="receipt-empty">📭<br>ALL CLEAR<br><span style="font-family:var(--font-body);font-size:12px;">Nothing left to sort right now.</span></div></div>';
    html += backLink();
    return html;
  }

  var dupMap = {};
  duplicateGroups().forEach(function(g) {
    g.forEach(function(t) { dupMap[t.id] = g.length; });
  });

  html += '<div class="progress-line">' + queue.length + ' TO SORT</div>';
  if (!state.multiSelectMode) {
    html += '<div style="text-align:center;"><button class="pixel-btn ghost small" data-action="multiselect-toggle">☑️ Select Multiple</button></div>';
    html += '<p class="note" style="text-align:center;font-size:11px;">👆 Tap to pick, then tap a folder &mdash; or 🖐️ drag a transaction straight onto a folder. '
          + 'A 🔁 badge means the same thing shows up more than once - tap it to select every copy at once.</p>';
  } else {
    html += '<div style="text-align:center;">'
      + '<button class="pixel-btn pink small" data-action="multiselect-toggle">✕ Cancel Selecting</button> '
      + '<span class="reason-badge dup" style="cursor:default;">' + state.multiPicked.length + ' selected</span>'
      + '</div>';
    html += '<p class="note" style="text-align:center;font-size:11px;">👆 Tap as many transactions as you want, then tap a folder to sort them all at once.</p>';
  }
  html += '<div class="receipt">';
  queue.forEach(function(t) {
    var isSel = state.picked === t.id || state.multiPicked.indexOf(t.id) !== -1;
    var sel = isSel ? ' selected' : '';
    var reason = t.category === DATA.config.fallbackCategory
      ? '<span class="reason-badge unknown">❓ Uncategorized</span>'
      : '<span class="reason-badge large">💰 Large charge</span>';
    var dupBadge = (dupMap[t.id] && !state.multiSelectMode)
      ? ' <span class="reason-badge dup" data-action="select-group-of" data-id="' + t.id + '">🔁 &times;' + dupMap[t.id] + '</span>'
      : '';
    var rowAction = state.multiSelectMode ? 'toggle-multiselect-row' : 'pick-txn';
    var checkbox = state.multiSelectMode ? (isSel ? '☑️ ' : '⬜ ') : '';
    html += '<div class="receipt-row' + sel + '" data-action="' + rowAction + '" data-id="' + t.id + '" data-draggable="true" data-txn-id="' + t.id + '">'
      + '<span class="rr-date">' + checkbox + esc(t.date) + '</span>'
      + '<span class="rr-desc">' + esc(t.description) + reason + dupBadge + '</span>'
      + '<span class="rr-amt">' + money(t.amount) + '</span>'
      + '</div>';
  });
  html += '</div>';

  var multiMembers = state.multiPicked.length > 0
    ? state.multiPicked.map(function(id) { return state.txns.find(function(t) { return t.id === id; }); }).filter(Boolean)
    : [];
  var picked = multiMembers.length === 0 && state.picked != null
    ? state.txns.find(function(t) { return t.id === state.picked; }) : null;

  if (picked || multiMembers.length > 0) {
    var baseAmount = multiMembers.length > 0
      ? multiMembers.reduce(function(s, t) { return s + t.amount; }, 0)
      : picked.amount;
    var yourShare = baseAmount * (state.pickedSplitPercent / 100);
    var repCategory = multiMembers.length > 0 ? multiMembers[0].category : picked.category;
    var pickedDupCount = picked ? dupMap[picked.id] : 0;

    html += '<div class="picked-panel">';
    if (multiMembers.length > 0) {
      html += '<div class="pp-desc">☑️ ' + multiMembers.length + ' transactions selected</div>'
        + '<div class="pp-meta">' + esc(multiMembers[0].description.slice(0, 50)) + '&hellip; &middot; ' + money(baseAmount) + ' total</div>';
    } else {
      html += '<div class="pp-desc">' + esc(picked.description) + '</div>'
        + '<div class="pp-meta">' + esc(picked.date) + ' &middot; ' + money(picked.amount) + ' &middot; ' + esc(picked.account) + '</div>';
      if (pickedDupCount) {
        html += '<button class="pixel-btn gold small" style="margin:4px 0 8px;" data-action="select-group-of" data-id="' + picked.id + '">'
          + '🔁 Select all ' + pickedDupCount + ' like this one</button>';
      }
    }
    html += '<label class="exclude-toggle"><input type="checkbox" id="sorter-exclude"' + (state.pickedExclude ? ' checked' : '') + '> '
      + '🧾 One-time purchase (down payment, wedding, etc.) &mdash; exclude from spending totals</label>'

      + '<label class="exclude-toggle"><input type="checkbox" id="sorter-shared"' + (state.pickedShared ? ' checked' : '') + '> '
      + '🤝 Shared household expense</label>'
      + (state.pickedShared
          ? '<div class="sub-field"><span>Your share:</span> '
            + '<input type="number" min="1" max="99" class="pixel-input tiny" id="sorter-split" value="' + state.pickedSplitPercent + '">'
            + '<span>% = <span id="sorter-share-preview">' + money(yourShare) + '</span></span></div>'
          : '')

      + '<label class="exclude-toggle"><input type="checkbox" id="sorter-trip"' + (state.pickedTripCancelled ? ' checked' : '') + '> '
      + '✈️ Cancelled trip</label>'
      + (state.pickedTripCancelled
          ? '<div class="sub-field"><input type="text" class="pixel-input" id="sorter-trip-note" '
            + 'placeholder="Note (optional) - e.g. \'refund pending\'" value="' + esc(state.pickedTripNote) + '"></div>'
          : '')

      + (repCategory !== DATA.config.fallbackCategory
          ? '<button class="pixel-btn ghost small" style="margin-top:10px;" data-action="mark-recurring">'
            + '🔁 This is a normal recurring bill - stop flagging it</button>'
          : '')
      + '</div>';
  } else {
    html += '<p class="note" style="text-align:center;">👆 Tap or drag a transaction to start sorting it.</p>';
  }

  html += '<div class="folder-grid">';
  effectiveLayout().pinned.forEach(function(cat) {
    html += folderTile(cat);
  });
  html += folderTileOther();
  html += '</div>';
  html += '<div style="text-align:center;margin-top:8px;">'
    + '<button class="pixel-btn ghost small" data-action="go" data-screen="customize">✏️ Edit Folders</button></div>';

  if ((picked || multiMembers.length > 0) && state.otherOpen) {
    var others = effectiveLayout().other;
    html += '<div class="other-select-wrap">'
      + '<select class="pixel-select" id="other-cat-select">'
      + '<option value="__new__">➕ Add new category&hellip;</option>'
      + others.map(function(c) { return '<option value="' + esc(c) + '">' + icon(c) + ' ' + esc(c) + '</option>'; }).join('')
      + '</select>'
      + '<button class="pixel-btn gold small" data-action="assign-other">Assign</button>'
      + '</div>';
  }

  html += backLink();
  return html;
}
function folderTile(cat) {
  return '<div class="folder-tile" data-action="assign-folder" data-cat="' + esc(cat) + '">'
    + '<span class="ft-icon">' + icon(cat) + '</span><span class="ft-label">' + esc(cat) + '</span></div>';
}
function folderTileOther() {
  return '<div class="folder-tile" data-action="open-other" data-cat="__other__" style="background:linear-gradient(180deg,#cbb8e0,#9c7fc2);">'
    + '<span class="ft-icon">📁</span><span class="ft-label">Other&hellip;</span></div>';
}
function backLink() {
  return '<div class="back-link"><button class="pixel-btn ghost small" data-action="go" data-screen="menu">◀ Back to Menu</button></div>';
}

function doAssign(cat, evt) {
  var ids = state.multiPicked.length > 0 ? state.multiPicked.slice() : (state.picked != null ? [state.picked] : []);
  if (ids.length === 0) return;
  ids.forEach(function(id) {
    var txn = state.txns.find(function(t) { return t.id === id; });
    if (!txn) return;
    applyOverride(txn, {
      category: cat, exclude: state.pickedExclude,
      shared: state.pickedShared, splitPercent: state.pickedSplitPercent,
      tripCancelled: state.pickedTripCancelled, tripNote: state.pickedTripNote
    });
  });
  state.picked = null;
  state.multiPicked = [];
  state.multiSelectMode = false;
  state.pickedExclude = false;
  state.pickedShared = false;
  state.pickedSplitPercent = DATA.config.defaultSplitPercent;
  state.pickedTripCancelled = false;
  state.pickedTripNote = '';
  state.otherOpen = false;
  flashSorted();
  var pt = evt ? {x: evt.clientX, y: evt.clientY} : {};
  addCoins(Math.min(10 * ids.length, 500), pt.x, pt.y);
  render();
}

/* ---------------------------------------------------------------------
   Custom categories - "+ Add new category" (persists to
   custom_categories.json via the local server; usable immediately
   either way, for the rest of this session)
--------------------------------------------------------------------- */
function addCustomCategoryFlow(afterAdd) {
  var name = window.prompt('New category name:');
  if (name == null) return;
  name = name.trim();
  if (!name) return;
  if (DATA.config.categories.indexOf(name) === -1) {
    DATA.config.categories.push(name);
    DATA.config.categories.sort();
  }
  if (!DATA.config.categoryIcons[name]) DATA.config.categoryIcons[name] = '🏷️';
  saveCategoryToServer(name);
  if (afterAdd) afterAdd(name);
  else render();
}
function saveCategoryToServer(name) {
  fetch('/api/save-category', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: name})
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}

/* ---------------------------------------------------------------------
   Screen: All Transactions
--------------------------------------------------------------------- */
function filteredSortedTxns() {
  var q = state.txnQuery.trim().toLowerCase();
  var rows = state.txns.filter(function(t) {
    if (state.txnCat !== 'all' && t.category !== state.txnCat) return false;
    if (q && t.description.toLowerCase().indexOf(q) === -1) return false;
    return true;
  });
  var col = state.txnSortCol, dir = state.txnSortDir === 'asc' ? 1 : -1;
  rows.sort(function(a, b) {
    var av = a[col], bv = b[col];
    if (typeof av === 'string') { av = av.toLowerCase(); bv = String(bv).toLowerCase(); }
    if (av < bv) return -1 * dir;
    if (av > bv) return 1 * dir;
    return 0;
  });
  return rows;
}
function screenTransactions() {
  var cats = Object.keys(DATA.config.categoryIcons);
  var presentCats = Array.from(new Set(state.txns.map(function(t) { return t.category; }))).sort();
  var html = '<div class="screen-title">📒 ALL TRANSACTIONS</div>';
  html += '<div class="toolbar">'
    + '<input type="text" class="pixel-input" id="txn-search" placeholder="Search description…" value="' + esc(state.txnQuery) + '">'
    + '<select class="pixel-select" id="txn-cat-filter">'
    + '<option value="all"' + (state.txnCat === 'all' ? ' selected' : '') + '>All categories</option>'
    + presentCats.map(function(c) { return '<option value="' + esc(c) + '"' + (state.txnCat === c ? ' selected' : '') + '>' + icon(c) + ' ' + esc(c) + '</option>'; }).join('')
    + '</select>'
    + '</div>'
    + '<div id="txn-table-wrap">' + renderTxnTableInner() + '</div>'
    + backLink();
  return html;
}
function sortArrow(col) {
  if (state.txnSortCol !== col) return '';
  return state.txnSortDir === 'asc' ? ' ▲' : ' ▼';
}
function renderTxnTableInner() {
  var rows = filteredSortedTxns();
  var total = rows.length;
  var pages = Math.max(1, Math.ceil(total / state.txnPageSize));
  if (state.txnPage >= pages) state.txnPage = pages - 1;
  if (state.txnPage < 0) state.txnPage = 0;
  var pageRows = rows.slice(state.txnPage * state.txnPageSize, (state.txnPage + 1) * state.txnPageSize);

  var html = '<table class="data-table"><thead><tr>'
    + '<th data-action="txn-sort" data-col="date">Date' + sortArrow('date') + '</th>'
    + '<th data-action="txn-sort" data-col="description">Description' + sortArrow('description') + '</th>'
    + '<th data-action="txn-sort" data-col="amount">Amount' + sortArrow('amount') + '</th>'
    + '<th>Category</th><th>Account</th><th>Flags</th>'
    + '</tr></thead><tbody>';
  if (pageRows.length === 0) {
    html += '<tr><td colspan="6" style="text-align:center;opacity:.7;padding:20px;">No transactions match.</td></tr>';
  }
  pageRows.forEach(function(t) {
    var badges = '';
    if (t.shared) badges += '<span class="mini-badge shared">🤝 ' + (t.splitPercent == null ? 50 : t.splitPercent) + '%</span>';
    if (t.tripCancelled) badges += '<span class="mini-badge trip"' + (t.tripNote ? ' title="' + esc(t.tripNote) + '"' : '') + '>✈️ cancelled</span>';
    html += '<tr>'
      + '<td>' + esc(t.date) + '</td>'
      + '<td>' + esc(t.description) + badges + '</td>'
      + '<td class="amt">' + money(t.amount) + '</td>'
      + '<td><select class="pixel-select" data-action="txn-cat-change" data-id="' + t.id + '">'
      + '<option value="__new__">➕ Add new category&hellip;</option>'
      + DATA.config.categories.map(function(c) {
          return '<option value="' + esc(c) + '"' + (c === t.category ? ' selected' : '') + '>' + icon(c) + ' ' + esc(c) + '</option>';
        }).join('')
      + '</select></td>'
      + '<td style="font-size:11px;opacity:.8;">' + esc(t.account) + '</td>'
      + '<td class="flags-cell">'
      + '<button class="flag-btn' + (t.exclude ? ' active' : '') + '" data-action="flag-exclude" data-id="' + t.id + '" title="One-time purchase (exclude from totals)">🧾</button>'
      + '<button class="flag-btn' + (t.shared ? ' active' : '') + '" data-action="flag-shared" data-id="' + t.id + '" title="Shared household expense">🤝</button>'
      + '<button class="flag-btn' + (t.tripCancelled ? ' active' : '') + '" data-action="flag-trip" data-id="' + t.id + '" title="Cancelled trip">✈️</button>'
      + '</td>'
      + '</tr>';
  });
  html += '</tbody></table>';
  html += '<div class="pager">'
    + '<button class="pixel-btn small" data-action="page-prev"' + (state.txnPage <= 0 ? ' disabled' : '') + '>◀ Prev</button>'
    + '<span>Page ' + (state.txnPage + 1) + ' / ' + pages + ' &middot; ' + total + ' rows</span>'
    + '<button class="pixel-btn small" data-action="page-next"' + (state.txnPage >= pages - 1 ? ' disabled' : '') + '>Next ▶</button>'
    + '</div>';
  return html;
}

/* ---------------------------------------------------------------------
   Screen: Budgets
--------------------------------------------------------------------- */
function screenBudgets() {
  var d = deriveStats();
  var cats = Object.keys(d.monthlyAvg).sort(function(a, b) { return d.monthlyAvg[b] - d.monthlyAvg[a]; });
  var html = '<div class="screen-title">🎯 SET BUDGETS</div>';
  html += '<p class="note" style="text-align:center;">Drag a slider or type an amount. Saves automatically as you go.</p>';
  if (cats.length === 0) {
    html += '<p class="note" style="text-align:center;">No spending yet to budget for.</p>';
  }
  cats.forEach(function(cat) {
    var actual = d.monthlyAvg[cat] || 0;
    var budget = state.budgets[cat] != null ? Number(state.budgets[cat]) : Math.ceil(actual / 5) * 5;
    var rawPct = budget > 0 ? (actual / budget) * 100 : 100;
    var cls = budgetClass(rawPct);
    var barPct = Math.min(100, rawPct);
    var max = Math.max(budget * 2, actual * 2, 50);
    html += '<div class="budget-row" data-cat="' + esc(cat) + '">'
      + '<div class="br-top"><span class="br-name">' + icon(cat) + ' ' + esc(cat) + '</span>'
      + '<input class="br-amt-input" type="number" min="0" step="5" data-action="budget-number" data-cat="' + esc(cat) + '" value="' + budget.toFixed(0) + '"></div>'
      + '<input type="range" min="0" max="' + Math.ceil(max) + '" step="5" value="' + budget + '" data-action="budget-slider" data-cat="' + esc(cat) + '">'
      + '<div class="meter"><div class="meter-fill ' + cls + '" style="width:' + barPct.toFixed(0) + '%;" data-fill-cat="' + esc(cat) + '"></div></div>'
      + '<div class="budget-status" data-status-cat="' + esc(cat) + '">' + budgetStatusText(actual, budget) + '</div>'
      + '</div>';
  });
  html += '<div class="stats-grid" style="margin-top:14px;">'
    + stat('Total Budgeted / mo', money(d.budgetTotal))
    + stat('Leftover if on-budget', money(d.leftoverIfBudget), true)
    + '</div>';
  html += backLink();
  return html;
}
function budgetStatusText(actual, budget) {
  var diff = budget - actual;
  if (diff >= 0) return money(actual) + ' spent &middot; ' + money(diff) + ' left';
  return money(actual) + ' spent &middot; ' + money(-diff) + ' OVER budget';
}
function budgetClass(rawPct) { return rawPct < 80 ? 'ok' : (rawPct <= 100 ? 'warn' : 'over'); }
function updateBudgetRowDOM(cat) {
  var d = deriveStats();
  var actual = d.monthlyAvg[cat] || 0;
  var budget = Number(state.budgets[cat]) || 0;
  var rawPct = budget > 0 ? (actual / budget) * 100 : 100;
  var cls = budgetClass(rawPct);
  var barPct = Math.min(100, rawPct);
  var fill = document.querySelector('[data-fill-cat="' + cssEsc(cat) + '"]');
  if (fill) { fill.style.width = barPct.toFixed(0) + '%'; fill.className = 'meter-fill ' + cls; }
  var status = document.querySelector('[data-status-cat="' + cssEsc(cat) + '"]');
  if (status) status.innerHTML = budgetStatusText(actual, budget);
}
function cssEsc(s) { return String(s).replace(/["\\]/g, '\\$&'); }

/* ---------------------------------------------------------------------
   Screen: View Spending
--------------------------------------------------------------------- */
var PALETTE = ['#ff5fa2', '#4ce0ff', '#ffcb3d', '#4ade80', '#c084fc', '#fb923c', '#38bdf8', '#f472b6', '#a3e635', '#f87171'];
function categoryColor(cat, allCats) {
  var idx = allCats.indexOf(cat);
  return PALETTE[idx % PALETTE.length];
}
function screenSpending() {
  var d = deriveStats();
  var months = Object.keys(d.pivot).sort();
  var last = months.slice(Math.max(0, months.length - 8));
  var allCats = Object.keys(d.totals).sort(function(a, b) { return d.totals[b] - d.totals[a]; });

  var html = '<div class="screen-title">📊 VIEW SPENDING</div>';

  if (last.length === 0) {
    html += '<p class="note" style="text-align:center;">No spending recorded yet.</p>';
  } else {
    var maxMonth = 0;
    last.forEach(function(m) {
      var t = 0;
      Object.keys(d.pivot[m]).forEach(function(c) { t += d.pivot[m][c]; });
      if (t > maxMonth) maxMonth = t;
    });
    html += '<div class="bars-wrap">';
    last.forEach(function(m) {
      var segs = Object.keys(d.pivot[m]).sort(function(a, b) { return d.pivot[m][b] - d.pivot[m][a]; });
      var monthTotal = 0;
      segs.forEach(function(c) { monthTotal += d.pivot[m][c]; });
      var heightPct = maxMonth > 0 ? (monthTotal / maxMonth) * 100 : 0;
      html += '<div class="bar-col" data-action="bar-hover" data-month="' + m + '">'
        + '<div class="bar-stack" style="height:' + Math.max(heightPct, 3).toFixed(1) + '%;">';
      segs.forEach(function(c) {
        var segPct = monthTotal > 0 ? (d.pivot[m][c] / monthTotal) * 100 : 0;
        html += '<div class="bar-seg" style="height:' + segPct.toFixed(1) + '%;background:' + categoryColor(c, allCats) + ';"></div>';
      });
      html += '</div><div class="bar-month">' + m.slice(2) + '</div></div>';
    });
    html += '</div>';
    html += '<div class="legend">' + allCats.slice(0, 10).map(function(c) {
      return '<span class="legend-item"><span class="legend-swatch" style="background:' + categoryColor(c, allCats) + ';"></span>' + esc(c) + '</span>';
    }).join('') + '</div>';
  }

  html += '<h3 style="font-family:var(--font-pixel);font-size:12px;color:var(--mm-cyan);margin-top:26px;">Category Leaderboard</h3>';
  html += '<p class="note">Tap a category to see its last 12 months.</p>';
  var maxTotal = allCats.length ? d.totals[allCats[0]] : 0;
  allCats.forEach(function(cat, i) {
    var pct = maxTotal > 0 ? (d.totals[cat] / maxTotal) * 100 : 0;
    var open = state.expandedCat === cat;
    html += '<div class="leaderboard-row" data-action="toggle-expand" data-cat="' + esc(cat) + '">'
      + '<span class="lb-rank">#' + (i + 1) + '</span>'
      + '<span style="width:20px;">' + icon(cat) + '</span>'
      + '<span style="flex:0 0 110px;font-size:12px;">' + esc(cat) + '</span>'
      + '<span class="lb-bar-track"><span class="lb-bar-fill" style="width:' + pct.toFixed(0) + '%;"></span></span>'
      + '<span class="lb-amt">' + money(d.totals[cat]) + ' total &middot; ' + money(d.monthlyAvg[cat]) + '/mo</span>'
      + '</div>';
    if (open) {
      html += '<div class="trend-panel open">' + trendPanel(cat, d) + '</div>';
      var catCount = d.spend.filter(function(t) { return t.category === cat; }).length;
      var ddOpen = state.txnDrilldownCat === cat;
      html += '<div class="txn-drilldown-toggle">'
        + '<button class="pixel-btn ghost small" data-action="toggle-txn-drilldown" data-cat="' + esc(cat) + '">'
        + (ddOpen ? '▲ Hide' : '🧾 View') + ' ' + catCount + ' Transaction' + (catCount === 1 ? '' : 's')
        + '</button></div>';
      if (ddOpen) {
        html += '<div class="cat-txn-wrap">' + categoryTxnList(cat, d) + '</div>';
      }
    }
  });

  html += backLink();
  return html;
}
function categoryTxnList(cat, d) {
  var items = d.spend.filter(function(t) { return t.category === cat; })
    .slice().sort(function(a, b) { return a.date < b.date ? 1 : (a.date > b.date ? -1 : 0); });
  if (items.length === 0) return '<p class="note">No transactions in this category yet.</p>';
  var CAP = 20;
  var shown = items.slice(0, CAP);
  var out = '<div class="cat-txn-list">';
  shown.forEach(function(t) {
    out += '<div class="cat-txn-row" data-action="goto-txn" data-id="' + t.id + '" data-cat="' + esc(cat) + '">'
      + '<span class="ctr-date">' + esc(t.date) + '</span>'
      + '<span class="ctr-desc">' + esc(t.description) + '</span>'
      + '<span class="ctr-amt">' + money(t.amount) + '</span>'
      + '</div>';
  });
  out += '</div>';
  if (items.length > CAP) {
    out += '<div style="text-align:center;margin-top:8px;">'
      + '<button class="pixel-btn ghost small" data-action="goto-category-full" data-cat="' + esc(cat) + '">'
      + 'See all ' + items.length + ' in All Transactions →</button></div>';
  }
  return out;
}
function trendPanel(cat, d) {
  var months = Object.keys(d.pivot).sort().slice(-12);
  if (months.length === 0) return '<p class="note">No monthly history.</p>';
  var maxVal = 0;
  months.forEach(function(m) { var v = (d.pivot[m][cat] || 0); if (v > maxVal) maxVal = v; });
  var out = '';
  months.forEach(function(m) {
    var v = d.pivot[m][cat] || 0;
    var pct = maxVal > 0 ? (v / maxVal * 100) : 0;
    out += '<div class="trend-row"><span>' + m + '</span>'
      + '<span class="trend-bar-track"><span class="trend-bar-fill" style="width:' + pct.toFixed(0) + '%;"></span></span>'
      + '<span>' + money(v) + '</span></div>';
  });
  return out;
}

/* ---------------------------------------------------------------------
   Screen: Savings Projections
--------------------------------------------------------------------- */
function screenProjections() {
  var d = deriveStats();
  if (state.proj.monthly == null) state.proj.monthly = Math.max(0, Math.round(d.recommended));
  var inv = DATA.investmentSummary;
  if (state.proj.start == null) state.proj.start = inv ? Math.max(0, Math.round(inv.net)) : 0;
  var html = '<div class="screen-title">🌱 SAVINGS PROJECTIONS</div>';
  html += '<div class="stats-grid">'
    + stat('Leftover (actual spending)', money(d.leftover))
    + stat('Leftover (if on-budget)', money(d.leftoverIfBudget))
    + '</div>';

  if (inv) {
    html += '<div class="card good">'
      + '<h3 style="margin:0 0 6px;">💼 From your investment statements</h3>'
      + '<p class="note">' + money(inv.total_in) + ' in'
      + (inv.total_out > 0 ? ' &middot; ' + money(inv.total_out) + ' out' : '')
      + ' &middot; net ' + money(inv.net) + ', between ' + esc(inv.date_min) + ' and ' + esc(inv.date_max)
      + ' (' + inv.accounts.length + ' account' + (inv.accounts.length === 1 ? '' : 's')
      + ') &mdash; about ' + money(inv.monthly_rate) + '/mo on average.</p>'
      + '<p class="note">Starting Balance below defaults to that net figure, since it\'s the best available starting '
      + 'point - but it\'s not your real current balance (Fidelity/Betterment don\'t export a running total, and this '
      + 'doesn\'t include investment growth). Check your real balance on their site/app and adjust the slider if it\'s '
      + 'different. Investment activity is never shown for sorting - only these totals feed this screen.</p>'
      + '</div>';
  }

  html += sliderRow('Monthly Save', 'proj-monthly', 0, Math.max(200, Math.round(Math.max(d.leftover, d.recommended, state.proj.monthly) * 2) || 500), 5, state.proj.monthly, money(state.proj.monthly));
  html += sliderRow('Expected Annual Return', 'proj-rate', 0, 12, 0.5, state.proj.rate, state.proj.rate.toFixed(1) + '%');
  html += sliderRow('Years', 'proj-years', 1, 30, 1, state.proj.years, state.proj.years + ' yr');
  html += sliderRow('Starting Balance', 'proj-start', 0, Math.max(5000, state.proj.start * 2), 100, state.proj.start, money(state.proj.start));

  html += '<div id="proj-output">' + renderProjOutput() + '</div>';
  html += backLink();
  return html;
}
function sliderRow(label, action, min, max, step, val, display) {
  return '<div class="slider-row"><div class="sl-label"><span>' + esc(label) + '</span><span class="sl-val" data-disp="' + action + '">' + display + '</span></div>'
    + '<input type="range" min="' + min + '" max="' + max + '" step="' + step + '" value="' + val + '" data-action="' + action + '"></div>';
}
function computeProjection() {
  var monthlyRate = (state.proj.rate / 100) / 12;
  var months = state.proj.years * 12;
  var balance = state.proj.start;
  var points = [{year: 0, balance: balance}];
  var contributed = state.proj.start;
  for (var m = 1; m <= months; m++) {
    balance = balance * (1 + monthlyRate) + state.proj.monthly;
    contributed += state.proj.monthly;
    if (m % 12 === 0) points.push({year: m / 12, balance: balance});
  }
  return {points: points, finalBalance: balance, contributed: contributed, growth: balance - contributed};
}
function renderProjOutput() {
  var proj = computeProjection();
  var html = '<div class="proj-big"><div class="pb-label">Projected balance in ' + state.proj.years + ' year' + (state.proj.years === 1 ? '' : 's') + '</div>'
    + '<div class="pb-value">' + money(proj.finalBalance) + '</div></div>';
  html += '<div class="stats-grid">'
    + stat('Total Contributed', money(proj.contributed))
    + stat('Growth From Returns', money(proj.growth))
    + '</div>';
  var maxBal = 0;
  proj.points.forEach(function(p) { if (p.balance > maxBal) maxBal = p.balance; });
  html += '<div class="proj-chart">';
  proj.points.forEach(function(p) {
    var h = maxBal > 0 ? Math.max((p.balance / maxBal) * 100, 2) : 2;
    var topper = p.balance > maxBal * 0.66 ? '🌻' : (p.balance > maxBal * 0.33 ? '🌿' : '🌱');
    html += '<div class="proj-col"><span class="proj-topper">' + topper + '</span>'
      + '<div class="proj-bar" style="height:' + h.toFixed(1) + '%;" title="' + money(p.balance) + '"></div>'
      + '<div class="proj-year">Y' + p.year + '</div></div>';
  });
  html += '</div>';
  html += '<p class="note" style="margin-top:10px;">Assumes a steady ' + state.proj.rate.toFixed(1) + '%/yr return compounded monthly and a fixed '
    + money(state.proj.monthly) + '/mo contribution &mdash; real markets go up and down. Not financial advice.</p>';
  return html;
}

/* ---------------------------------------------------------------------
   Screen: Money Leaks (subscriptions + suggested cuts)
--------------------------------------------------------------------- */
function screenLeaks() {
  var html = '<div class="screen-title">🕵️ MONEY LEAKS</div>';
  html += '<h3 style="font-family:var(--font-pixel);font-size:11px;color:var(--mm-cyan);">Detected Subscriptions</h3>';
  html += '<p class="note">Snapshot from your last <code>python main.py</code> run. A price change under the '
        + 'same billing name is already split out below automatically - if two entries below are really the same '
        + 'subscription (the billing name itself changed), merge them.</p>';

  if (state.subscriptions.length === 0) {
    html += '<p class="note">None detected.</p>';
  } else {
    if (!state.mergeMode) {
      html += '<button class="pixel-btn small" data-action="merge-mode-toggle">🔗 Merge Subscriptions</button>';
    } else {
      html += '<button class="pixel-btn pink small" data-action="merge-mode-toggle">✕ Cancel</button> '
        + '<button class="pixel-btn green small" data-action="merge-confirm"' + (state.mergeSelected.length < 2 ? ' disabled' : '')
        + '>Merge Selected (' + state.mergeSelected.length + ')</button>';
      html += '<p class="note">Tap two or more that are really the same subscription, then tap Merge.</p>';
    }

    state.subscriptions.forEach(function(s) {
      var selected = state.mergeSelected.indexOf(s.merchant) !== -1;
      var rowClass = 'leak-row' + (state.mergeMode ? ' selectable' : '') + (selected ? ' leak-selected' : '');
      var rowAttrs = state.mergeMode ? ' data-action="merge-select" data-key="' + esc(s.merchant) + '"' : '';
      html += '<div class="' + rowClass + '"' + rowAttrs + '>';
      html += '<div>';
      html += '<div class="lk-name">' + (state.mergeMode ? (selected ? '☑️ ' : '⬜ ') : '') + icon(s.category) + ' ' + esc(s.merchant)
        + (s.price_increased ? '<span class="price-badge">▲ price up</span>' : '') + '</div>';
      html += '<div class="lk-sub">' + esc(s.frequency) + ' &middot; ' + esc(s.account) + '</div>';
      if (s.price_history && s.price_history.length > 1) {
        html += '<div class="price-history">' + s.price_history.map(function(e, i) {
          var arrow = i < s.price_history.length - 1 ? ' &rarr; ' : '';
          return '<span class="ph-entry">' + money(e.amount) + ' <span class="ph-dates">(' + esc(e.first_charge) + '&ndash;' + esc(e.last_charge) + ')</span></span>' + arrow;
        }).join('') + '</div>';
      }
      if (!state.mergeMode && s.merged_from && s.merged_from.length > 1) {
        html += '<button class="pixel-btn ghost small" style="margin-top:8px;" data-action="ungroup" data-key="' + esc(s.merged_from[0]) + '">🔓 Ungroup</button>';
      }
      html += '</div>';
      html += '<div class="lk-amt">' + money(s.amount) + '/ea<br>' + money(s.est_annual_cost) + '/yr</div>';
      html += '</div>';
    });
  }
  html += '<h3 style="font-family:var(--font-pixel);font-size:11px;color:var(--mm-cyan);margin-top:22px;">Suggested Cuts</h3>';
  if (DATA.cuts.length === 0) {
    html += '<p class="note">Nothing stands out right now.</p>';
  } else {
    DATA.cuts.forEach(function(c) {
      html += '<div class="leak-row"><div><div class="lk-name">' + esc(c.item) + '</div>'
        + '<div class="lk-sub">' + esc(c.type) + ' &middot; ' + esc(c.note) + '</div></div>'
        + '<div class="lk-amt">' + money(c.monthly_cost) + '/mo</div></div>';
    });
  }
  if (DATA.incomeInfo) {
    html += '<div class="card" style="margin-top:20px;"><h3 style="margin:0 0 6px;">Detected Income</h3>'
      + '<p class="note">' + money(DATA.incomeInfo.per_period_amount) + ' per ' + esc(DATA.incomeInfo.pay_frequency)
      + ' pay period &mdash; ' + esc(DATA.incomeInfo.source) + '</p></div>';
  }
  html += backLink();
  return html;
}

/* ---------------------------------------------------------------------
   Subscription merging (client-side mirror of analyze.py's era-merge
   logic, run on the embedded price_history so the merged view is
   accurate immediately - persisted via /api/save-group for future runs)
--------------------------------------------------------------------- */
function mergeSubscriptionRecords(records) {
  var allEras = [];
  records.forEach(function(r) {
    (r.price_history && r.price_history.length ? r.price_history : [
      {amount: r.amount, first_charge: r.last_charge, last_charge: r.last_charge, occurrences: r.occurrences}
    ]).forEach(function(e) { allEras.push(Object.assign({}, e)); });
  });
  allEras.sort(function(a, b) { return a.first_charge < b.first_charge ? -1 : (a.first_charge > b.first_charge ? 1 : 0); });

  var collapsed = [];
  allEras.forEach(function(e) {
    var prev = collapsed[collapsed.length - 1];
    if (prev && prev.amount > 0 && Math.abs(e.amount - prev.amount) <= prev.amount * 0.10) {
      if (e.last_charge > prev.last_charge) prev.last_charge = e.last_charge;
      prev.occurrences += e.occurrences;
    } else {
      collapsed.push(Object.assign({}, e));
    }
  });

  var latest = allEras[allEras.length - 1];
  var firstAmt = allEras[0].amount;
  var totalOcc = allEras.reduce(function(s, e) { return s + e.occurrences; }, 0);
  var accounts = [];
  var sources = [];
  var mergedFrom = [];
  records.forEach(function(r) {
    (r.account || '').split(', ').forEach(function(a) { if (a && accounts.indexOf(a) === -1) accounts.push(a); });
    (r.source_file || '').split(', ').forEach(function(s) { if (s && sources.indexOf(s) === -1) sources.push(s); });
    (r.merged_from || [r.merchant]).forEach(function(m) { if (mergedFrom.indexOf(m) === -1) mergedFrom.push(m); });
  });
  var displayName = Array.from(new Set(records.map(function(r) { return r.merchant; }))).sort().join(' / ');
  var periodsPerYear = {Weekly: 52, Monthly: 12, Quarterly: 4, Annual: 1};
  var freq = records[records.length - 1].frequency;

  return {
    merchant: displayName,
    category: records[records.length - 1].category,
    amount: latest.amount,
    frequency: freq,
    occurrences: totalOcc,
    est_annual_cost: Math.round(latest.amount * (periodsPerYear[freq] || 12) * 100) / 100,
    last_charge: latest.last_charge,
    account: accounts.join(', '),
    source_file: sources.join(', '),
    price_history: collapsed,
    price_increased: allEras.length > 1 && latest.amount > firstAmt,
    merged_from: mergedFrom.sort()
  };
}
function saveGroupToServer(members) {
  fetch('/api/save-group', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({members: members})
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}
function ungroupOnServer(member) {
  fetch('/api/remove-group', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({member: member})
  }).then(function(r) { return r.json(); })
    .then(function(j) {
      state.serverOk = !!(j && j.ok);
      updateServerBadge();
      if (j && j.ok) window.alert('Ungrouped. Re-run python main.py to see them listed separately again.');
    })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}

/* ---------------------------------------------------------------------
   Screen: Reconcile Refunds - finds charge/credit pairs that cancel each
   other out (a cancelled trip: the original charge plus its later refund)
   so they can be confirmed and excluded from spending together, instead
   of the charge silently counting as real spending forever.
--------------------------------------------------------------------- */
function txnKey(t) { return t.date + '|' + t.description + '|' + t.amount + '|' + t.sourceFile; }
function isDismissedPair(keyA, keyB) {
  return state.dismissedReconciliations.some(function(pair) {
    return (pair[0] === keyA && pair[1] === keyB) || (pair[0] === keyB && pair[1] === keyA);
  });
}

function reconcileCandidates() {
  var positives = state.txns.filter(function(t) {
    return t.amount > 0 && !t.exclude && !t.reconciled && t.category !== DATA.config.transferCategory && t.category !== DATA.config.savingsCategory;
  });
  var negatives = state.txns.filter(function(t) {
    return t.amount < 0 && !t.exclude && !t.reconciled && t.category !== DATA.config.transferCategory && t.category !== DATA.config.savingsCategory;
  });
  if (positives.length * negatives.length > 2000000) return []; // defensive guard, shouldn't happen in practice

  var candidates = [];
  positives.forEach(function(p) {
    negatives.forEach(function(n) {
      var diff = Math.abs(Math.abs(n.amount) - p.amount);
      var tol = Math.max(1, p.amount * 0.05);
      if (diff > tol) return;
      var days = Math.abs((new Date(n.date) - new Date(p.date)) / 86400000);
      if (days > 120) return;
      if (isDismissedPair(txnKey(p), txnKey(n))) return;
      candidates.push({pos: p, neg: n, diff: diff, days: days});
    });
  });
  candidates.sort(function(a, b) { return (a.diff - b.diff) || (a.days - b.days); });

  var usedPos = {}, usedNeg = {}, result = [];
  candidates.forEach(function(c) {
    if (usedPos[c.pos.id] || usedNeg[c.neg.id]) return;
    usedPos[c.pos.id] = true;
    usedNeg[c.neg.id] = true;
    result.push(c);
  });
  return result;
}

function screenReconcile() {
  var candidates = reconcileCandidates();
  var html = '<div class="screen-title">🔄 RECONCILE REFUNDS</div>';
  html += '<p class="note" style="text-align:center;">Charges that were later refunded or credited back '
        + '(a cancelled trip, a returned item) show up here as possible pairs - a charge and a matching credit '
        + 'within about 4 months of each other, for a similar amount. Confirm a match (drag the credit onto its '
        + 'charge, or tap Confirm) and both are excluded from your spending totals/budgets/projections together, '
        + 'since they net out to $0. Not actually related? Tap Not a Match and this pair won\'t be suggested again.</p>';

  if (candidates.length === 0) {
    html += '<div class="receipt"><div class="receipt-empty">✅<br>NOTHING TO RECONCILE<br>'
          + '<span style="font-family:var(--font-body);font-size:12px;">No matching charge/credit pairs found right now.</span></div></div>';
    html += backLink();
    return html;
  }

  candidates.forEach(function(c, i) {
    html += '<div class="reconcile-pair" data-pair="' + i + '">'
      + '<div class="reconcile-card charge" data-role="target" data-pair="' + i + '">'
      + '<div class="rc-label">CHARGE</div>'
      + '<div class="rc-desc">' + esc(c.pos.description) + '</div>'
      + '<div class="rc-meta">' + esc(c.pos.date) + ' &middot; ' + icon(c.pos.category) + ' ' + esc(c.pos.category) + '</div>'
      + '<div class="rc-amt">' + money(c.pos.amount) + '</div>'
      + '</div>'
      + '<div class="reconcile-link">⇄</div>'
      + '<div class="reconcile-card credit" data-role="drag" data-draggable="true" data-pair="' + i + '" data-txn-id="' + c.neg.id + '">'
      + '<div class="rc-label">CREDIT</div>'
      + '<div class="rc-desc">' + esc(c.neg.description) + '</div>'
      + '<div class="rc-meta">' + esc(c.neg.date) + '</div>'
      + '<div class="rc-amt">' + money(c.neg.amount) + '</div>'
      + '</div>'
      + '</div>'
      + '<div style="text-align:center;margin:-6px 0 18px;display:flex;gap:8px;justify-content:center;">'
      + '<button class="pixel-btn green small" data-action="confirm-match" data-pair="' + i + '">✅ Confirm Match</button>'
      + '<button class="pixel-btn ghost small" data-action="dismiss-match" data-pair="' + i + '">✕ Not a Match</button>'
      + '</div>';
  });

  html += backLink();
  return html;
}

function confirmReconcileMatch(pairIndex) {
  var candidates = reconcileCandidates();
  var c = candidates[pairIndex];
  if (!c) return;
  applyOverride(c.pos, {exclude: true, reconciled: true});
  applyOverride(c.neg, {exclude: true, reconciled: true});
  flashSorted();
  addCoins(10);
  render();
}

function dismissReconcileMatch(pairIndex) {
  var candidates = reconcileCandidates();
  var c = candidates[pairIndex];
  if (!c) return;
  var keyA = txnKey(c.pos), keyB = txnKey(c.neg);
  state.dismissedReconciliations.push([keyA, keyB]);
  saveDismissalToServer(keyA, keyB);
  render();
}
function saveDismissalToServer(keyA, keyB) {
  fetch('/api/dismiss-match', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({keyA: keyA, keyB: keyB})
  }).then(function(r) { return r.json(); })
    .then(function(j) { state.serverOk = !!(j && j.ok); updateServerBadge(); })
    .catch(function() { state.serverOk = false; updateServerBadge(); });
}

/* ---------------------------------------------------------------------
   Screen: Customize Folders - reorder/move categories between the
   Sorter's quick-tap tiles and the "Other…" dropdown.
--------------------------------------------------------------------- */
function screenCustomizeTiles() {
  var layout = effectiveLayout();
  var html = '<div class="screen-title">✏️ CUSTOMIZE FOLDERS</div>';
  html += '<p class="note" style="text-align:center;">Move your most-used categories to the top, or move ones you '
        + 'rarely need into the Other&hellip; list. Saves automatically.</p>';

  html += '<h3 style="font-family:var(--font-pixel);font-size:11px;color:var(--mm-cyan);margin:16px 0 4px;">📌 Pinned (shown as tiles)</h3>';
  if (layout.pinned.length === 0) {
    html += '<p class="note">Nothing pinned - every category is in Other&hellip;</p>';
  }
  layout.pinned.forEach(function(cat, i) {
    html += layoutRow(cat, i, layout.pinned.length, 'pinned');
  });

  html += '<h3 style="font-family:var(--font-pixel);font-size:11px;color:var(--mm-cyan);margin:20px 0 4px;">📁 In "Other&hellip;" dropdown</h3>';
  if (layout.other.length === 0) {
    html += '<p class="note">Nothing here - every category is pinned as a tile.</p>';
  }
  layout.other.forEach(function(cat, i) {
    html += layoutRow(cat, i, layout.other.length, 'other');
  });

  html += backLink();
  return html;
}
function layoutRow(cat, index, total, section) {
  var moveLabel = section === 'pinned' ? '→ Other' : '→ Tiles';
  return '<div class="layout-row">'
    + '<span class="lr-icon">' + icon(cat) + '</span>'
    + '<span class="lr-name">' + esc(cat) + '</span>'
    + '<div class="lr-controls">'
    + '<button class="pixel-btn ghost small" data-action="layout-move" data-dir="-1" data-cat="' + esc(cat) + '" data-section="' + section + '"' + (index === 0 ? ' disabled' : '') + '>▲</button>'
    + '<button class="pixel-btn ghost small" data-action="layout-move" data-dir="1" data-cat="' + esc(cat) + '" data-section="' + section + '"' + (index === total - 1 ? ' disabled' : '') + '>▼</button>'
    + '<button class="pixel-btn gold small" data-action="layout-toggle-section" data-cat="' + esc(cat) + '" data-section="' + section + '">' + moveLabel + '</button>'
    + '</div></div>';
}

/* ---------------------------------------------------------------------
   Screen: Settings
--------------------------------------------------------------------- */
function screenSettings() {
  var html = '<div class="screen-title">⚙️ SETTINGS</div>';
  html += '<div class="card">'
    + '<h3 style="margin:0 0 6px;">Autosave status</h3>'
    + '<p class="note">' + (state.serverOk ? '🟢 Connected - every sort/budget change is saved straight to overrides.csv / budgets.json next to main.py.'
      : '🔴 Not connected. If you opened this file directly (double-click), autosave can\'t run - use the export buttons below instead, or run <code>python main.py</code> and open the printed http://localhost… link.') + '</p>'
    + '</div>';
  html += '<div class="card">'
    + '<h3 style="margin:0 0 6px;">Manual export (fallback)</h3>'
    + '<p class="note">Only needed if autosave isn\'t connected above.</p>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:8px;">'
    + '<button class="pixel-btn small" data-action="export-overrides">⬇ Export overrides.csv</button>'
    + '<button class="pixel-btn small" data-action="export-budgets">⬇ Export budgets.json</button>'
    + '</div></div>';
  html += '<div class="card">'
    + '<h3 style="margin:0 0 6px;">🏷️ Categories</h3>'
    + '<p class="note">Add a category any time - it\'s saved and shows up everywhere (Sort Transactions\' '
    + '"Other…" folder, the All Transactions dropdown, Set Budgets once you\'ve used it) from now on.</p>'
    + '<button class="pixel-btn small" data-action="add-category">➕ Add Category</button>'
    + '</div>';
  html += '<div class="card">'
    + '<h3 style="margin:0 0 6px;">✏️ Sort Transactions folders</h3>'
    + '<p class="note">Reorder categories, or move them between the quick-tap tiles and the Other&hellip; dropdown.</p>'
    + '<button class="pixel-btn small" data-action="go" data-screen="customize">Edit Folders</button>'
    + '</div>';
  html += '<div class="card">'
    + '<h3 style="margin:0 0 6px;">Game coins</h3>'
    + '<p class="note">Coins are just for fun (stored in this browser only) - they don\'t affect your data.</p>'
    + '<button class="pixel-btn small" data-action="reset-coins">Reset coin count</button>'
    + '</div>';
  html += backLink();
  return html;
}
function csvField(v) {
  v = String(v == null ? '' : v);
  if (v.indexOf(',') !== -1 || v.indexOf('"') !== -1 || v.indexOf('\n') !== -1) v = '"' + v.replace(/"/g, '""') + '"';
  return v;
}
function downloadBlob(content, type, filename) {
  var blob = new Blob([content], {type: type});
  var url = URL.createObjectURL(blob);
  var a = document.createElement('a');
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
function exportOverrides() {
  var lines = ['date,description,amount,source_file,category,exclude_from_spending'];
  state.txns.filter(function(t) { return t.manualOverride; }).forEach(function(t) {
    lines.push([csvField(t.date), csvField(t.description), csvField(t.amount), csvField(t.sourceFile),
      csvField(t.category), csvField(t.exclude ? 'TRUE' : 'FALSE')].join(','));
  });
  downloadBlob(lines.join('\n'), 'text/csv', 'overrides.csv');
}
function exportBudgets() { downloadBlob(JSON.stringify(state.budgets, null, 2), 'application/json', 'budgets.json'); }

/* ---------------------------------------------------------------------
   Render dispatch
--------------------------------------------------------------------- */
function render() {
  renderCoinCounter();
  updateServerBadge();
  var root = byId('screen-root');
  var back = byId('back-btn');
  back.style.visibility = state.screen === 'menu' ? 'hidden' : 'visible';
  var fn = {
    menu: screenMenu, sorter: screenSorter, transactions: screenTransactions,
    budgets: screenBudgets, spending: screenSpending, projections: screenProjections,
    leaks: screenLeaks, reconcile: screenReconcile, settings: screenSettings, customize: screenCustomizeTiles
  }[state.screen] || screenMenu;
  root.innerHTML = fn();
}

/* ---------------------------------------------------------------------
   Event delegation
--------------------------------------------------------------------- */
function onRootClick(e) {
  unlockMusicOnce();
  var el = e.target.closest('[data-action]');
  if (!el) return;
  var action = el.getAttribute('data-action');
  if (action === 'go') { go(el.getAttribute('data-screen')); return; }
  if (action === 'toggle-music') {
    state.musicMuted = !state.musicMuted;
    saveMusicPrefLocal();
    updateMusicToggleIcon();
    updateMusicForScreen();
    return;
  }
  if (action === 'pick-txn') {
    var id = parseInt(el.getAttribute('data-id'), 10);
    state.picked = state.picked === id ? null : id;
    state.multiPicked = [];
    state.pickedExclude = false;
    state.pickedShared = false;
    state.pickedSplitPercent = DATA.config.defaultSplitPercent;
    state.pickedTripCancelled = false;
    state.pickedTripNote = '';
    state.otherOpen = false;
    render();
    return;
  }
  if (action === 'multiselect-toggle') {
    state.multiSelectMode = !state.multiSelectMode;
    state.multiPicked = [];
    state.picked = null;
    state.pickedExclude = false;
    state.pickedShared = false;
    state.pickedSplitPercent = DATA.config.defaultSplitPercent;
    state.pickedTripCancelled = false;
    state.pickedTripNote = '';
    state.otherOpen = false;
    render();
    return;
  }
  if (action === 'toggle-multiselect-row') {
    var mid = parseInt(el.getAttribute('data-id'), 10);
    var midx = state.multiPicked.indexOf(mid);
    if (midx === -1) state.multiPicked.push(mid); else state.multiPicked.splice(midx, 1);
    render();
    return;
  }
  if (action === 'select-group-of') {
    var refId = parseInt(el.getAttribute('data-id'), 10);
    var g = duplicateGroups().find(function(grp) { return grp.some(function(t) { return t.id === refId; }); });
    if (!g) return;
    var gIds = g.map(function(t) { return t.id; });
    if (state.multiSelectMode) {
      gIds.forEach(function(gid) { if (state.multiPicked.indexOf(gid) === -1) state.multiPicked.push(gid); });
    } else {
      state.multiPicked = gIds;
      state.multiSelectMode = true;
    }
    state.picked = null;
    state.pickedExclude = false;
    state.pickedShared = false;
    state.pickedSplitPercent = DATA.config.defaultSplitPercent;
    state.pickedTripCancelled = false;
    state.pickedTripNote = '';
    state.otherOpen = false;
    render();
    return;
  }
  if (action === 'assign-folder') { doAssign(el.getAttribute('data-cat'), e); return; }
  if (action === 'layout-move') {
    var lcat = el.getAttribute('data-cat');
    var lsection = el.getAttribute('data-section');
    var ldir = parseInt(el.getAttribute('data-dir'), 10);
    var layout = effectiveLayout();
    var arr = lsection === 'pinned' ? layout.pinned : layout.other;
    var idx = arr.indexOf(lcat);
    var newIdx = idx + ldir;
    if (idx === -1 || newIdx < 0 || newIdx >= arr.length) return;
    var tmp = arr[idx]; arr[idx] = arr[newIdx]; arr[newIdx] = tmp;
    state.categoryLayout = layout;
    saveLayoutToServer(layout);
    render();
    return;
  }
  if (action === 'layout-toggle-section') {
    var tcat = el.getAttribute('data-cat');
    var tsection = el.getAttribute('data-section');
    var tlayout = effectiveLayout();
    var fromArr = tsection === 'pinned' ? tlayout.pinned : tlayout.other;
    var toArr = tsection === 'pinned' ? tlayout.other : tlayout.pinned;
    var tidx = fromArr.indexOf(tcat);
    if (tidx === -1) return;
    fromArr.splice(tidx, 1);
    toArr.push(tcat);
    state.categoryLayout = tlayout;
    saveLayoutToServer(tlayout);
    render();
    return;
  }
  if (action === 'mark-recurring') {
    var picked = state.multiPicked.length > 0
      ? state.txns.find(function(t) { return t.id === state.multiPicked[0]; })
      : state.txns.find(function(t) { return t.id === state.picked; });
    if (picked) markRecurring(picked);
    return;
  }
  if (action === 'confirm-match') {
    confirmReconcileMatch(parseInt(el.getAttribute('data-pair'), 10));
    return;
  }
  if (action === 'dismiss-match') {
    dismissReconcileMatch(parseInt(el.getAttribute('data-pair'), 10));
    return;
  }
  if (action === 'flag-exclude') {
    var idE = parseInt(el.getAttribute('data-id'), 10);
    var txnE = state.txns.find(function(x) { return x.id === idE; });
    if (txnE) {
      applyOverride(txnE, {exclude: !txnE.exclude});
      byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    }
    return;
  }
  if (action === 'flag-shared') {
    var idS = parseInt(el.getAttribute('data-id'), 10);
    var txnS = state.txns.find(function(x) { return x.id === idS; });
    if (!txnS) return;
    if (txnS.shared) {
      applyOverride(txnS, {shared: false});
    } else {
      var pctStr = window.prompt('Your share of this expense (%):', String(DATA.config.defaultSplitPercent));
      if (pctStr == null) return;
      var pct = Math.min(99, Math.max(1, parseFloat(pctStr) || DATA.config.defaultSplitPercent));
      applyOverride(txnS, {shared: true, splitPercent: pct});
    }
    byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    return;
  }
  if (action === 'flag-trip') {
    var idT = parseInt(el.getAttribute('data-id'), 10);
    var txnT = state.txns.find(function(x) { return x.id === idT; });
    if (!txnT) return;
    if (txnT.tripCancelled) {
      applyOverride(txnT, {tripCancelled: false, tripNote: ''});
    } else {
      var note = window.prompt('Note about this cancelled trip (optional):', '');
      if (note == null) return;
      applyOverride(txnT, {tripCancelled: true, tripNote: note});
    }
    byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    return;
  }
  if (action === 'open-other') { state.otherOpen = !state.otherOpen; render(); return; }
  if (action === 'assign-other') {
    var sel = byId('other-cat-select');
    if (!sel) return;
    if (sel.value === '__new__') {
      addCustomCategoryFlow(function(name) { doAssign(name, e); });
      return;
    }
    doAssign(sel.value, e);
    return;
  }
  if (action === 'add-category') { addCustomCategoryFlow(); return; }
  if (action === 'merge-mode-toggle') { state.mergeMode = !state.mergeMode; state.mergeSelected = []; render(); return; }
  if (action === 'merge-select') {
    var key = el.getAttribute('data-key');
    var idx = state.mergeSelected.indexOf(key);
    if (idx === -1) state.mergeSelected.push(key); else state.mergeSelected.splice(idx, 1);
    render();
    return;
  }
  if (action === 'merge-confirm') {
    if (state.mergeSelected.length < 2) return;
    var records = state.subscriptions.filter(function(s) { return state.mergeSelected.indexOf(s.merchant) !== -1; });
    var merged = mergeSubscriptionRecords(records);
    state.subscriptions = state.subscriptions.filter(function(s) { return state.mergeSelected.indexOf(s.merchant) === -1; });
    state.subscriptions.push(merged);
    state.subscriptions.sort(function(a, b) { return b.est_annual_cost - a.est_annual_cost; });
    saveGroupToServer(merged.merged_from);
    state.mergeMode = false;
    state.mergeSelected = [];
    render();
    return;
  }
  if (action === 'ungroup') { ungroupOnServer(el.getAttribute('data-key')); return; }
  if (action === 'toggle-expand') {
    var cat = el.getAttribute('data-cat');
    state.expandedCat = state.expandedCat === cat ? null : cat;
    state.txnDrilldownCat = null;
    render();
    return;
  }
  if (action === 'toggle-txn-drilldown') {
    var ddCat = el.getAttribute('data-cat');
    state.txnDrilldownCat = state.txnDrilldownCat === ddCat ? null : ddCat;
    render();
    return;
  }
  if (action === 'goto-txn') {
    var gId = parseInt(el.getAttribute('data-id'), 10);
    var gCat = el.getAttribute('data-cat');
    var gTxn = state.txns.find(function(x) { return x.id === gId; });
    state.txnCat = gCat;
    state.txnQuery = gTxn ? gTxn.description : '';
    state.txnPage = 0;
    go('transactions');
    return;
  }
  if (action === 'goto-category-full') {
    state.txnCat = el.getAttribute('data-cat');
    state.txnQuery = '';
    state.txnPage = 0;
    go('transactions');
    return;
  }
  if (action === 'txn-sort') {
    var col = el.getAttribute('data-col');
    if (state.txnSortCol === col) state.txnSortDir = state.txnSortDir === 'asc' ? 'desc' : 'asc';
    else { state.txnSortCol = col; state.txnSortDir = 'asc'; }
    byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    return;
  }
  if (action === 'page-prev') { state.txnPage--; byId('txn-table-wrap').innerHTML = renderTxnTableInner(); return; }
  if (action === 'page-next') { state.txnPage++; byId('txn-table-wrap').innerHTML = renderTxnTableInner(); return; }
  if (action === 'export-overrides') { exportOverrides(); return; }
  if (action === 'export-budgets') { exportBudgets(); return; }
  if (action === 'reset-coins') { state.coins = 0; saveCoinsLocal(); renderCoinCounter(); return; }
}

function onRootInput(e) {
  var t = e.target;
  if (t.id === 'txn-search') {
    state.txnQuery = t.value; state.txnPage = 0;
    byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    return;
  }
  if (t.id === 'sorter-exclude') { state.pickedExclude = t.checked; return; }
  if (t.id === 'sorter-shared') { state.pickedShared = t.checked; render(); return; }
  if (t.id === 'sorter-split') {
    var pct = Math.min(99, Math.max(1, Number(t.value) || DATA.config.defaultSplitPercent));
    state.pickedSplitPercent = pct;
    var picked2 = state.txns.find(function(x) { return x.id === state.picked; });
    var preview = byId('sorter-share-preview');
    if (picked2 && preview) preview.textContent = money(picked2.amount * (pct / 100));
    return;
  }
  if (t.id === 'sorter-trip') { state.pickedTripCancelled = t.checked; render(); return; }
  if (t.id === 'sorter-trip-note') { state.pickedTripNote = t.value; return; }
  var action = t.getAttribute && t.getAttribute('data-action');
  if (action === 'budget-slider' || action === 'budget-number') {
    var cat = t.getAttribute('data-cat');
    var val = Math.max(0, Number(t.value) || 0);
    state.budgets[cat] = val;
    if (!state.budgetRewarded[cat] && val !== (DATA.budgets[cat] || 0)) {
      state.budgetRewarded[cat] = true;
      addCoins(5, e.clientX || 60, e.clientY || 60);
    }
    // keep the paired slider/number input in sync
    var row = t.closest('.budget-row');
    if (row) {
      var num = row.querySelector('[data-action="budget-number"]');
      var range = row.querySelector('[data-action="budget-slider"]');
      if (num && action === 'budget-slider') num.value = val.toFixed(0);
      if (range && action === 'budget-number') range.value = val;
    }
    updateBudgetRowDOM(cat);
    saveBudgetsToServer();
    return;
  }
  if (action === 'proj-monthly' || action === 'proj-rate' || action === 'proj-years' || action === 'proj-start') {
    var v = Number(t.value);
    if (action === 'proj-monthly') state.proj.monthly = v;
    if (action === 'proj-rate') state.proj.rate = v;
    if (action === 'proj-years') state.proj.years = v;
    if (action === 'proj-start') state.proj.start = v;
    var dispEl = document.querySelector('[data-disp="' + action + '"]');
    if (dispEl) {
      if (action === 'proj-monthly' || action === 'proj-start') dispEl.textContent = money(v);
      else if (action === 'proj-rate') dispEl.textContent = v.toFixed(1) + '%';
      else dispEl.textContent = v + ' yr';
    }
    var out = byId('proj-output');
    if (out) out.innerHTML = renderProjOutput();
    return;
  }
}

function onRootChange(e) {
  var t = e.target;
  if (t.id === 'txn-cat-filter') {
    state.txnCat = t.value; state.txnPage = 0;
    byId('txn-table-wrap').innerHTML = renderTxnTableInner();
    return;
  }
  var action = t.getAttribute && t.getAttribute('data-action');
  if (action === 'txn-cat-change') {
    var id = parseInt(t.getAttribute('data-id'), 10);
    var txn = state.txns.find(function(x) { return x.id === id; });
    if (!txn) return;
    if (t.value === '__new__') {
      addCustomCategoryFlow(function(name) {
        applyOverride(txn, {category: name});
        byId('txn-table-wrap').innerHTML = renderTxnTableInner();
      });
      t.value = txn.category;
      return;
    }
    applyOverride(txn, {category: t.value});
    return;
  }
}

/* ---------------------------------------------------------------------
   Generic pointer-based drag & drop (Pointer Events - works for both
   mouse and touch). Used by Sort Transactions (drag a receipt row onto a
   folder tile) and Reconcile Refunds (drag a credit card onto its
   matching charge card). A plain tap/click still works everywhere this
   applies; dragging is an additional, faster input method, not a
   replacement - small movements are treated as a tap so scrolling and
   clicking both keep working normally.
--------------------------------------------------------------------- */
var DRAG_THRESHOLD = 8;
var dragPending = null;
var dragActive = null;

function onScreenPointerDown(e) {
  unlockMusicOnce();
  var el = e.target.closest('[data-draggable]');
  if (!el) return;
  if (e.pointerType === 'mouse' && e.button !== 0) return;
  // Prevent native text selection / native drag-of-selected-text right away -
  // otherwise the browser starts its own selection+drag-ghost during the
  // small initial movement before our own drag promotes, producing a messy
  // double-ghost/highlighted-text effect instead of a single clean drag.
  e.preventDefault();
  dragPending = {el: el, startX: e.clientX, startY: e.clientY};
  document.addEventListener('pointermove', onPointerMovePending);
  document.addEventListener('pointerup', onPointerUpPending);
  document.addEventListener('pointercancel', onPointerUpPending);
}
function onPointerMovePending(e) {
  if (!dragPending) return;
  var dx = e.clientX - dragPending.startX, dy = e.clientY - dragPending.startY;
  if (Math.sqrt(dx * dx + dy * dy) > DRAG_THRESHOLD) {
    var p = dragPending;
    clearPending();
    beginActiveDrag(p.el, e);
  }
}
function onPointerUpPending() { clearPending(); }
function clearPending() {
  dragPending = null;
  document.removeEventListener('pointermove', onPointerMovePending);
  document.removeEventListener('pointerup', onPointerUpPending);
  document.removeEventListener('pointercancel', onPointerUpPending);
}

function beginActiveDrag(sourceEl, e) {
  e.preventDefault();
  var rect = sourceEl.getBoundingClientRect();
  var ghost = sourceEl.cloneNode(true);
  ghost.className = sourceEl.className + ' drag-ghost';
  ghost.style.position = 'fixed';
  ghost.style.width = rect.width + 'px';
  ghost.style.left = rect.left + 'px';
  ghost.style.top = rect.top + 'px';
  ghost.style.margin = '0';
  ghost.style.pointerEvents = 'none';
  document.body.appendChild(ghost);
  sourceEl.classList.add('drag-source');
  dragActive = {
    sourceEl: sourceEl, ghostEl: ghost,
    offsetX: e.clientX - rect.left, offsetY: e.clientY - rect.top,
    lastTarget: null
  };
  document.addEventListener('pointermove', onActiveDragMove);
  document.addEventListener('pointerup', onActiveDragEnd);
  document.addEventListener('pointercancel', onActiveDragCancel);
}
function onActiveDragMove(e) {
  if (!dragActive) return;
  e.preventDefault();
  dragActive.ghostEl.style.left = (e.clientX - dragActive.offsetX) + 'px';
  dragActive.ghostEl.style.top = (e.clientY - dragActive.offsetY) + 'px';
  var under = document.elementFromPoint(e.clientX, e.clientY);
  var target = under ? under.closest('[data-cat], [data-role="target"]') : null;
  if (target === dragActive.sourceEl) target = null;
  if (dragActive.lastTarget && dragActive.lastTarget !== target) {
    dragActive.lastTarget.classList.remove('drag-over');
  }
  if (target) target.classList.add('drag-over');
  dragActive.lastTarget = target;
}
function onActiveDragEnd() {
  if (!dragActive) return;
  var target = dragActive.lastTarget;
  var sourceEl = dragActive.sourceEl;
  cleanupActiveDrag();
  if (target) resolveDrop(sourceEl, target);
}
function onActiveDragCancel() { cleanupActiveDrag(); }
function cleanupActiveDrag() {
  if (!dragActive) return;
  dragActive.ghostEl.remove();
  dragActive.sourceEl.classList.remove('drag-source');
  if (dragActive.lastTarget) dragActive.lastTarget.classList.remove('drag-over');
  document.removeEventListener('pointermove', onActiveDragMove);
  document.removeEventListener('pointerup', onActiveDragEnd);
  document.removeEventListener('pointercancel', onActiveDragCancel);
  dragActive = null;
}

function resolveDrop(sourceEl, target) {
  var txnId = parseInt(sourceEl.getAttribute('data-txn-id'), 10);
  if (target.hasAttribute('data-cat')) {
    var isPartOfSelection = state.multiSelectMode && state.multiPicked.indexOf(txnId) !== -1;
    if (!isPartOfSelection) {
      if (state.picked !== txnId || state.multiPicked.length > 0) {
        state.pickedExclude = false;
        state.pickedShared = false;
        state.pickedSplitPercent = DATA.config.defaultSplitPercent;
        state.pickedTripCancelled = false;
        state.pickedTripNote = '';
      }
      state.picked = txnId;
      state.multiPicked = [];
      state.multiSelectMode = false;
    }
    var cat = target.getAttribute('data-cat');
    if (cat === '__other__') {
      state.otherOpen = true;
      render();
    } else {
      doAssign(cat);
    }
  } else if (target.getAttribute('data-role') === 'target') {
    confirmReconcileMatch(parseInt(target.getAttribute('data-pair'), 10));
  }
}

/* ---------------------------------------------------------------------
   Boot
--------------------------------------------------------------------- */
function spawnFloatingCoins() {
  var field = byId('coin-field');
  var glyphs = ['🪙', '⭐', '💰'];
  for (var i = 0; i < 7; i++) {
    var el = document.createElement('div');
    el.className = 'float-coin';
    el.textContent = glyphs[i % glyphs.length];
    el.style.left = (5 + Math.random() * 90) + '%';
    el.style.top = (5 + Math.random() * 55) + '%';
    el.style.animationDelay = (Math.random() * 4) + 's';
    el.style.animationDuration = (4 + Math.random() * 3) + 's';
    field.appendChild(el);
  }
}

/* ---------------------------------------------------------------------
   Music - "🔊 High Score Dividend" style menu track plus a separate
   track for every other screen, if the music files were present when
   the report was generated (see main.py). Browsers block audio autoplay
   until the page has had a real user interaction, so playback only ever
   starts from unlockMusicOnce(), called on the very first click/tap
   anywhere - after that, switching tracks on screen changes just works.
--------------------------------------------------------------------- */
var musicUnlocked = false;
function initMusic() {
  var menu = byId('menu-music');
  var game = byId('game-music');
  if (menu) menu.volume = 0.45;
  if (game) game.volume = 0.45;
  updateMusicToggleIcon();
}
function unlockMusicOnce() {
  if (musicUnlocked) return;
  musicUnlocked = true;
  updateMusicForScreen();
}
function updateMusicForScreen() {
  var menu = byId('menu-music');
  var game = byId('game-music');
  if (!menu && !game) return; // no music files shipped with this report
  if (!musicUnlocked || state.musicMuted) {
    if (menu) menu.pause();
    if (game) game.pause();
    return;
  }
  if (state.screen === 'menu') {
    if (game) game.pause();
    if (menu && menu.paused) menu.play().catch(function() {});
  } else {
    if (menu) menu.pause();
    if (game && game.paused) game.play().catch(function() {});
  }
}
function updateMusicToggleIcon() {
  var btn = byId('music-toggle');
  if (!btn) return;
  var hasMusic = !!(byId('menu-music') || byId('game-music'));
  btn.style.display = hasMusic ? '' : 'none';
  btn.textContent = state.musicMuted ? '🔇' : '🔊';
}

document.addEventListener('DOMContentLoaded', function() {
  var root = byId('screen');
  root.addEventListener('click', onRootClick);
  root.addEventListener('input', onRootInput);
  root.addEventListener('change', onRootChange);
  root.addEventListener('pointerdown', onScreenPointerDown);
  root.addEventListener('dragstart', function(e) { e.preventDefault(); });
  spawnFloatingCoins();
  initMusic();
  pingServer();
  render();
});
</script>
</body>
</html>
"""

