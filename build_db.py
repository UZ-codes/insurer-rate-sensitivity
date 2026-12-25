"""
Day 2: build the SQLite database from the CSV files made on Day 1.

Run from the project folder (with .venv active):
    python build_db.py

Creates db/insurers.db with three tables:
    companies  (ticker, name, sector)
    prices     (date, ticker, close)        one row per stock per week
    yields     (date, yield_10y)            one row per week

Safe to run again: it rebuilds the tables from the CSVs each time.
"""

import os
import sqlite3

import pandas as pd

DATA_DIR = "data"
DB_PATH = "db/insurers.db"

SCHEMA = """
DROP TABLE IF EXISTS prices;
DROP TABLE IF EXISTS yields;
DROP TABLE IF EXISTS companies;

CREATE TABLE companies (
    ticker  TEXT PRIMARY KEY,
    name    TEXT NOT NULL,
    sector  TEXT NOT NULL          -- 'Life', 'P&C' or 'Market'
);

CREATE TABLE prices (
    date    TEXT NOT NULL,         -- week-ending Friday, 'YYYY-MM-DD'
    ticker  TEXT NOT NULL REFERENCES companies(ticker),
    close   REAL NOT NULL,         -- adjusted closing price
    PRIMARY KEY (date, ticker)
);

CREATE TABLE yields (
    date       TEXT PRIMARY KEY,   -- week-ending Friday, 'YYYY-MM-DD'
    yield_10y  REAL NOT NULL       -- 10-year Government of Canada yield, in %
);
"""


def load_csvs():
    companies = pd.read_csv(f"{DATA_DIR}/companies.csv")

    # prices_weekly.csv is "wide": one column per ticker.
    # The database wants it "long": one row per (date, ticker).
    wide = pd.read_csv(f"{DATA_DIR}/prices_weekly.csv")
    prices = wide.melt(id_vars="date", var_name="ticker", value_name="close")
    prices = prices.dropna(subset=["close"])  # e.g. Definity before it listed in 2021

    yields = pd.read_csv(f"{DATA_DIR}/yields_weekly.csv").dropna(subset=["yield_10y"])

    # Store dates as plain 'YYYY-MM-DD' text, which sorts correctly in SQL.
    prices["date"] = pd.to_datetime(prices["date"]).dt.strftime("%Y-%m-%d")
    yields["date"] = pd.to_datetime(yields["date"]).dt.strftime("%Y-%m-%d")
    return companies, prices, yields


def main():
    os.makedirs("db", exist_ok=True)
    companies, prices, yields = load_csvs()

    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)

    companies.to_sql("companies", con, if_exists="append", index=False)
    prices.to_sql("prices", con, if_exists="append", index=False)
    yields.to_sql("yields", con, if_exists="append", index=False)
    con.commit()

    # --- Check: run a few SQL queries against the new database ---
    print("--- Check ---")
    for table in ["companies", "prices", "yields"]:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:10s} {n:6d} rows")

    print("\nWeeks of prices per company:")
    query = """
        SELECT c.sector, p.ticker, COUNT(*) AS weeks, MIN(p.date) AS first, MAX(p.date) AS last
        FROM prices p
        JOIN companies c ON c.ticker = p.ticker
        GROUP BY c.sector, p.ticker
        ORDER BY c.sector, p.ticker;
    """
    print(pd.read_sql(query, con).to_string(index=False))

    con.close()
    print(f"\nDatabase saved to {DB_PATH}")


if __name__ == "__main__":
    main()