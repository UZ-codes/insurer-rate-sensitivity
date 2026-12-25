"""
Day 1: download weekly insurer stock prices and the 10-year Canada bond yield.

Run from the project folder (with .venv active):
    python get_data.py

Creates three files in data/:
    prices_weekly.csv   weekly closing price for each ticker
    yields_weekly.csv   weekly 10-year Government of Canada bond yield (%)
    companies.csv       ticker, name and sector for each company
"""

import json
import os
import urllib.request

import pandas as pd
import yfinance as yf

START = "2015-01-01"
DATA_DIR = "data"

# Ticker -> (company name, sector)
COMPANIES = {
    "MFC.TO": ("Manulife", "Life"),
    "SLF.TO": ("Sun Life", "Life"),
    "GWO.TO": ("Great-West Lifeco", "Life"),
    "IAG.TO": ("iA Financial", "Life"),
    "IFC.TO": ("Intact Financial", "P&C"),
    "DFY.TO": ("Definity Financial", "P&C"),
    "FFH.TO": ("Fairfax Financial", "P&C"),
    "^GSPTSE": ("S&P/TSX Composite", "Market"),
}

# Bank of Canada series: 10-year benchmark bond yield (daily)
BOC_SERIES = "BD.CDN.10YR.DQ.YLD"


def to_weekly(daily):
    """Keep the last value of each week (weeks end on Friday),
    and drop the current week if it isn't finished yet."""
    weekly = daily.resample("W-FRI").last()
    today = pd.Timestamp.today().normalize()
    return weekly[weekly.index < today]


def get_prices():
    print("Downloading stock prices...")
    tickers = list(COMPANIES.keys())
    # auto_adjust=True adjusts prices for dividends and splits,
    # so returns calculated from them are total returns.
    raw = yf.download(tickers, start=START, interval="1d", auto_adjust=True, progress=False)
    daily_close = raw["Close"]
    weekly = to_weekly(daily_close)
    weekly.index.name = "date"
    return weekly


def get_yields():
    print("Downloading 10-year bond yield from the Bank of Canada...")
    url = f"https://www.bankofcanada.ca/valet/observations/{BOC_SERIES}/json?start_date={START}"
    with urllib.request.urlopen(url) as response:
        data = json.load(response)

    rows = []
    for obs in data["observations"]:
        value = obs.get(BOC_SERIES, {}).get("v")
        if value not in (None, ""):
            rows.append({"date": obs["d"], "yield_10y": float(value)})

    daily = pd.DataFrame(rows)
    daily["date"] = pd.to_datetime(daily["date"])
    daily = daily.set_index("date")["yield_10y"]
    weekly = to_weekly(daily).to_frame()
    weekly.index.name = "date"
    return weekly


def check(prices, yields):
    """Print a quick health check so you can spot problems early."""
    print("\n--- Check ---")
    print(f"Weeks of price data: {len(prices)}  ({prices.index.min().date()} to {prices.index.max().date()})")
    print(f"Weeks of yield data: {len(yields)}  ({yields.index.min().date()} to {yields.index.max().date()})")
    print("\nFirst week with data for each ticker:")
    for t in prices.columns:
        first = prices[t].first_valid_index()
        missing = prices[t].loc[first:].isna().sum()
        print(f"  {t:9s} starts {first.date()}   missing weeks after start: {missing}")
    print("\nLatest values:")
    print(prices.tail(3).round(2))
    print(yields.tail(3))


def main():
    os.makedirs(DATA_DIR, exist_ok=True)

    prices = get_prices()
    yields = get_yields()

    prices.to_csv(f"{DATA_DIR}/prices_weekly.csv")
    yields.to_csv(f"{DATA_DIR}/yields_weekly.csv")

    companies = pd.DataFrame(
        [(t, name, sector) for t, (name, sector) in COMPANIES.items()],
        columns=["ticker", "name", "sector"],
    )
    companies.to_csv(f"{DATA_DIR}/companies.csv", index=False)

    check(prices, yields)
    print(f"\nSaved files to the '{DATA_DIR}' folder.")


if __name__ == "__main__":
    main()