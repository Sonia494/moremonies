"""
main.py
=======
Run this to analyze your spending. Everything happens locally on your
machine - nothing is uploaded anywhere.

USAGE (from cmd.exe, in this folder):

    python main.py

By default it reads every .csv file in the "statements" folder next to
this script, and writes a report to "output\\spending_report.html".

To use a different folder:

    python main.py "C:\\path\\to\\your\\csv\\exports"

Also writes:
  - output\\transactions_categorized.csv   (every transaction, categorized -
    open in Excel to inspect/adjust)
  - output\\category_summary.csv           (spending totals by category)
"""

import os
import shutil
import sys

import parsers
import categorize
import analyze
import budgets as budgets_module
import groups as groups_module
import custom_categories
import recurring
import dismissals
import category_layout
import report
import server
import config


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    input_folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(script_dir, "statements")
    output_folder = os.path.join(script_dir, "output")
    os.makedirs(output_folder, exist_ok=True)

    if not os.path.isdir(input_folder):
        print(f"Input folder not found: {input_folder}")
        print("Put your bank/card CSV exports in a folder called 'statements' "
              "next to this script, or pass a folder path as an argument.")
        sys.exit(1)

    print(f"Reading statements from: {input_folder}\n")
    df = parsers.load_all(input_folder)

    if df.empty:
        print("\nNo transactions could be read. Check that your CSV files match "
              "a recognized format (see parsers.py).")
        sys.exit(1)

    print(f"\nTotal transactions loaded: {len(df)}")

    df = categorize.add_categories(df)

    # --- Apply your saved corrections, if any -----------------------------
    overrides_path = os.path.join(script_dir, config.OVERRIDES_FILENAME)
    overrides = categorize.load_overrides(overrides_path)
    if overrides:
        df = categorize.apply_overrides(df, overrides)
        print(f"Applied {len(overrides)} correction(s) from {config.OVERRIDES_FILENAME}")
    elif os.path.isfile(overrides_path):
        print(f"Found {config.OVERRIDES_FILENAME} but it had no usable rows.")

    # --- Save the categorized transaction list for manual inspection -----
    txn_csv_path = os.path.join(output_folder, "transactions_categorized.csv")
    df.sort_values("date").to_csv(txn_csv_path, index=False)
    print(f"Wrote categorized transactions to: {txn_csv_path}")

    # --- Split out investment-account activity -----------------------------
    # Investment/brokerage statements (Fidelity, Betterment, etc.) are never
    # shown for sorting/categorizing - see analyze.investment_summary() for
    # why. Set aside here, before anything else touches df, so investment
    # rows can never surface in Sort Transactions, All Transactions, or
    # Reconcile Refunds - only their totals feed Savings Projections.
    investment_df = df[df["account_type"] == config.INVESTMENT_ACCOUNT_TYPE].copy()
    df = df[df["account_type"] != config.INVESTMENT_ACCOUNT_TYPE].copy()
    investment_summary = analyze.investment_summary(investment_df)
    if investment_summary:
        print(f"Investment activity: {investment_summary['n_transactions']} row(s) across "
              f"{len(investment_summary['accounts'])} account(s), net {investment_summary['net']:,.2f} - "
              f"used to seed Savings Projections, not shown for sorting.")

    if df.empty:
        print("\nNo non-investment transactions to analyze after setting aside investment "
              "activity - the report will still include your investment summary.")

    # --- Core analysis -----------------------------------------------------
    totals, monthly_avg, n_months = analyze.category_averages(df)
    monthly = analyze.monthly_totals(df)
    pivot = analyze.monthly_category_summary(df)
    groups_path = os.path.join(script_dir, config.SUBSCRIPTION_GROUPS_FILENAME)
    saved_groups = groups_module.load_groups(groups_path)
    subscriptions = analyze.detect_subscriptions(df, groups=saved_groups)
    income_info = analyze.detect_income(df, config.PAY_FREQUENCY)
    savings_plan = analyze.build_savings_plan(df, income_info)
    cuts = analyze.suggest_cuts(df, subscriptions)
    recurring_path = os.path.join(script_dir, config.RECURRING_ALLOWLIST_FILENAME)
    recurring_allowlist = recurring.load_allowlist(recurring_path)
    review_df = analyze.review_queue(df, allowlist=recurring_allowlist)
    excluded_df = analyze.excluded_transactions(df)

    # --- Budgets (More Monies game) ---------------------------------------
    budgets_path = os.path.join(script_dir, config.BUDGETS_FILENAME)
    saved_budgets = budgets_module.load_budgets(budgets_path)
    budgets = budgets_module.default_budgets(monthly_avg, existing=saved_budgets)

    # --- Custom categories (More Monies game) ------------------------------
    custom_cats_path = os.path.join(script_dir, config.CUSTOM_CATEGORIES_FILENAME)
    custom_cats = custom_categories.load_categories(custom_cats_path)

    # --- Dismissed reconciliation suggestions (More Monies game) -----------
    dismissed_path = os.path.join(script_dir, config.DISMISSED_RECONCILIATIONS_FILENAME)
    dismissed_reconciliations = dismissals.load_dismissed(dismissed_path)

    # --- Sort Transactions folder layout (More Monies game) ----------------
    layout_path = os.path.join(script_dir, config.CATEGORY_LAYOUT_FILENAME)
    saved_layout = category_layout.load_layout(layout_path)

    if not review_df.empty:
        print(f"{len(review_df)} transaction(s) flagged for review "
              f"(Uncategorized or >= ${config.LARGE_TRANSACTION_REVIEW_THRESHOLD:,.0f}) "
              f"- see Sort Transactions in the game. For a correctly-categorized "
              f"recurring bill that keeps showing up here, use its '🔁 This is a "
              f"normal recurring bill' action there to stop it for good.")

    cat_csv_path = os.path.join(output_folder, "category_summary.csv")
    totals.reset_index().rename(columns={"amount": "total_spend"}).to_csv(cat_csv_path, index=False)
    print(f"Wrote category summary to: {cat_csv_path}")

    # --- Music (More Monies game) -------------------------------------------
    # Optional - a "music" folder next to main.py with menu_theme.mp3 /
    # game_theme.mp3 in it gets copied into output/ and wired up; missing
    # entirely just means the game plays without music.
    music_dir = os.path.join(script_dir, "music")
    music_files = {}
    for key, fname in (("menu", config.MENU_MUSIC_FILENAME), ("game", config.GAME_MUSIC_FILENAME)):
        src = os.path.join(music_dir, fname)
        if os.path.isfile(src):
            try:
                shutil.copy2(src, os.path.join(output_folder, fname))
                music_files[key] = fname
            except OSError as e:
                print(f"  [!] Couldn't copy {fname}: {e}")

    # --- Report -----------------------------------------------------
    report_path = os.path.join(output_folder, "spending_report.html")
    report.build_report(
        df=df,
        category_totals_s=totals,
        monthly_totals_s=monthly,
        monthly_pivot=pivot,
        subscriptions_df=subscriptions,
        cuts=cuts,
        savings_plan=savings_plan,
        output_path=report_path,
        monthly_avg_s=monthly_avg,
        n_months=n_months,
        review_df=review_df,
        excluded_df=excluded_df,
        budgets=budgets,
        extra_categories=custom_cats,
        recurring_allowlist=recurring_allowlist,
        dismissed_reconciliations=dismissed_reconciliations,
        saved_layout=saved_layout,
        music_files=music_files,
        investment_summary=investment_summary,
    )
    print(f"\nReport written to: {report_path}")

    # --- Serve it locally so the game's autosave works --------------------
    # (opening the HTML file directly with a double-click also works fine
    # for browsing, it just can't autosave - see the Settings screen in
    # the game for a manual export fallback in that case.)
    server.serve(script_dir=script_dir, output_folder=output_folder)


if __name__ == "__main__":
    main()
