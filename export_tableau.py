"""
Day 5: export clean, Tableau-ready CSV files.

Tableau is easiest when every number is already in the units you want to show
and every column has a readable name. This script does that, so you can build
the dashboard by dragging fields, without writing calculations in Tableau.

Run from the project folder (with .venv active), after regression.py and break_test.py:
    python export_tableau.py

Creates output/tableau/ with four files:
    kpis.csv               one row per company: YTD, 1-year return, volatility (in %)
    sensitivity.csv        one row per company / sector average: rate sensitivity
                           for the full period, before 2023 and after 2023
    rolling.csv            rolling 2-year rate sensitivity over time
    prices_yields.csv      weekly price (indexed to 100) and the 10-year yield
"""

import os
import sqlite3

import pandas as pd

DB_PATH = "db/insurers.db"
OUT = "output/tableau"
AVG_NAMES = {"LIFE_AVG": "Average life insurer", "PC_AVG": "Average P&C insurer"}


def pct(s, decimals=2):
    return (s * 100).round(decimals)


def main():
    os.makedirs(OUT, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    companies = pd.read_sql("SELECT ticker, name, sector FROM companies", con)

    # 1. KPIs per company
    kpi = pd.read_csv("output/kpi_performance.csv")
    kpis = pd.DataFrame({
        "Ticker": kpi["ticker"],
        "Company": kpi["name"],
        "Sector": kpi["sector"],
        "As of": kpi["as_of"],
        "Latest close": kpi["latest_close"],
        "YTD return (%)": pct(kpi["ytd_return"], 1),
        "1-year return (%)": pct(kpi["return_1y"], 1),
        "Volatility (%)": pct(kpi["annual_volatility"], 1),
    })
    kpis.to_csv(f"{OUT}/kpis.csv", index=False)

    # 2. Rate sensitivity: full period + before/after 2023, all per 10bp rise, in %
    full = pd.read_sql("SELECT * FROM rate_sensitivity", con)
    brk = pd.read_sql("SELECT * FROM rate_sensitivity_break", con)
    s = full.merge(brk, on=["ticker", "sector"], how="left")
    s["name"] = s["name"].fillna(s["ticker"].map(AVG_NAMES))
    sens = pd.DataFrame({
        "Ticker": s["ticker"],
        "Company": s["name"],
        "Sector": s["sector"],
        "Is sector average": s["ticker"].isin(AVG_NAMES.keys()).map({True: "Yes", False: "No"}),
        "Full period (% per 10bp)": pct(s["b_rate"] * 0.10, 3),
        "CI low (% per 10bp)": pct((s["b_rate"] - 1.96 * s["b_rate_se"]) * 0.10, 3),
        "CI high (% per 10bp)": pct((s["b_rate"] + 1.96 * s["b_rate_se"]) * 0.10, 3),
        "Full period significant": s["significant_5pct"].astype(bool).map({True: "Yes", False: "No"}),
        "Before 2023 (% per 10bp)": pct(s["b_rate_before"] * 0.10, 3),
        "After 2023 (% per 10bp)": pct(s["b_rate_after"] * 0.10, 3),
        "Change (% per 10bp)": pct(s["change_d"] * 0.10, 3),
        "Change p-value": s["p_change"].round(3),
        "Change significant": s["change_significant_5pct"].astype(bool).map({True: "Yes", False: "No"}),
        "Market beta": s["b_market"].round(3),
        "R-squared": s["r_squared"].round(3),
    })
    sens.to_csv(f"{OUT}/sensitivity.csv", index=False)

    # 3. Rolling sensitivity over time
    roll = pd.read_sql("SELECT * FROM rolling_sensitivity", con)
    roll = roll.merge(companies[["ticker", "name"]], on="ticker", how="left")
    roll["name"] = roll["name"].fillna(roll["ticker"].map(AVG_NAMES))
    rolling = pd.DataFrame({
        "Week ending": roll["date"],
        "Ticker": roll["ticker"],
        "Company": roll["name"],
        "Sector": roll["sector"],
        "Is sector average": roll["ticker"].isin(AVG_NAMES.keys()).map({True: "Yes", False: "No"}),
        "Rolling sensitivity (% per 10bp)": pct(roll["b_rate"] * 0.10, 3),
    })
    rolling.to_csv(f"{OUT}/rolling.csv", index=False)

    # 4. Weekly prices (indexed to 100 at each stock's first week) with the yield
    p = pd.read_sql("""
        SELECT p.date, p.ticker, c.name, c.sector, p.close, y.yield_10y
        FROM prices p
        JOIN companies c ON c.ticker = p.ticker
        JOIN yields y    ON y.date = p.date
        ORDER BY p.ticker, p.date
    """, con)
    con.close()
    p["indexed"] = p["close"] / p.groupby("ticker")["close"].transform("first") * 100
    prices = pd.DataFrame({
        "Week ending": p["date"],
        "Ticker": p["ticker"],
        "Company": p["name"],
        "Sector": p["sector"],
        "Close": p["close"].round(2),
        "Price index (first week = 100)": p["indexed"].round(1),
        "10-year yield (%)": p["yield_10y"].round(2),
    })
    prices.to_csv(f"{OUT}/prices_yields.csv", index=False)

    print("--- Files for Tableau ---")
    for name, df in [("kpis", kpis), ("sensitivity", sens), ("rolling", rolling), ("prices_yields", prices)]:
        print(f"{OUT}/{name}.csv   {len(df):5d} rows, {len(df.columns)} columns")


if __name__ == "__main__":
    main()