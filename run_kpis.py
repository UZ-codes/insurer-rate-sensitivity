"""
Day 3: create the KPI views in the database and export them for Tableau.

Run from the project folder (with .venv active):
    python run_kpis.py

Needs:   db/insurers.db (from Day 2) and sql/kpis.sql
Creates: five views in the database, and CSV files in output/
"""

import os
import sqlite3

import numpy as np
import pandas as pd

DB_PATH = "db/insurers.db"
SQL_PATH = "sql/kpis.sql"
OUT_DIR = "output"

pd.set_option("display.width", 140)
pd.set_option("display.max_columns", 20)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)

    with open(SQL_PATH) as f:
        con.executescript(f.read())
    print("Created views from sql/kpis.sql\n")

    # --- Headline KPIs per company ---
    perf = pd.read_sql("SELECT * FROM v_performance", con)
    # Annualised volatility = weekly standard deviation x sqrt(52 weeks)
    perf["annual_volatility"] = np.sqrt(perf["weekly_variance"] * 52)
    perf = perf.drop(columns=["weekly_variance"])
    perf = perf.sort_values(["sector", "ticker"])

    # --- Sector averages (equal-weighted across companies in each sector) ---
    sector = (
        perf.groupby("sector")[["ytd_return", "return_1y", "annual_volatility"]]
        .mean()
        .reset_index()
    )

    annual = pd.read_sql("SELECT * FROM v_annual_returns ORDER BY ticker, year", con)
    reg_input = pd.read_sql("SELECT * FROM v_regression_input ORDER BY ticker, date", con)
    yields = pd.read_sql("SELECT * FROM v_yield_changes ORDER BY date", con)
    con.close()

    # --- Export for Tableau and Day 4 ---
    perf.to_csv(f"{OUT_DIR}/kpi_performance.csv", index=False)
    sector.to_csv(f"{OUT_DIR}/kpi_sector.csv", index=False)
    annual.to_csv(f"{OUT_DIR}/annual_returns.csv", index=False)
    reg_input.to_csv(f"{OUT_DIR}/regression_input.csv", index=False)
    yields.to_csv(f"{OUT_DIR}/yields_with_changes.csv", index=False)

    # --- Check ---
    pct = lambda s: (s * 100).map("{:+.1f}%".format)
    show = perf[["sector", "ticker", "name", "latest_close"]].copy()
    show["YTD"] = pct(perf["ytd_return"])
    show["1-year"] = pct(perf["return_1y"])
    show["volatility"] = (perf["annual_volatility"] * 100).map("{:.1f}%".format)
    print("--- Company KPIs ---")
    print(show.to_string(index=False))

    print("\n--- Sector averages ---")
    s = sector.copy()
    for col in ["ytd_return", "return_1y", "annual_volatility"]:
        s[col] = (s[col] * 100).map("{:.1f}%".format)
    print(s.to_string(index=False))

    print(f"\nRegression input: {len(reg_input)} rows "
          f"({reg_input['ticker'].nunique()} stocks, "
          f"{reg_input['date'].min()} to {reg_input['date'].max()})")
    print(f"Saved CSVs to the '{OUT_DIR}' folder.")


if __name__ == "__main__":
    main()