"""
Day 4: how sensitive is each insurer stock to interest rates?

For each stock (and for the average life and P&C insurer) we estimate:

    weekly_return = a + b_market * market_return + b_rate * yield_change + error

    b_market : how much the stock moves with the TSX
    b_rate   : how much the stock moves when the 10-year yield changes,
               AFTER removing the part explained by the overall market.
               Units: return per 1 percentage point change in the yield.

Run from the project folder (with .venv active):
    python regression.py

Needs:   db/insurers.db with the Day 3 views (run run_kpis.py first)
Creates: tables rate_sensitivity and rolling_sensitivity in the database,
         CSVs and two charts in output/
"""

import sqlite3

import matplotlib
matplotlib.use("Agg")  # save charts to files, don't open windows
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

DB_PATH = "db/insurers.db"
OUT_DIR = "output"
ROLLING_WEEKS = 104          # 2-year rolling window
IFRS17_DATE = "2023-01-01"   # Canadian insurers switched to IFRS 17 accounting


def load_data(con):
    df = pd.read_sql("SELECT * FROM v_regression_input", con)
    names = pd.read_sql("SELECT ticker, name FROM companies", con)
    df["date"] = pd.to_datetime(df["date"])
    return df, names


def add_sector_averages(df):
    """Equal-weighted 'average life insurer' and 'average P&C insurer' each week."""
    sec = (
        df.groupby(["date", "sector"])
        .agg(weekly_return=("weekly_return", "mean"),
             market_return=("market_return", "first"),
             yield_change=("yield_change", "first"))
        .reset_index()
    )
    sec["ticker"] = sec["sector"].map({"Life": "LIFE_AVG", "P&C": "PC_AVG"})
    return pd.concat([df, sec[df.columns]], ignore_index=True)


def fit(group):
    """Ordinary least squares with robust standard errors (HC1), which stay
    valid when volatility changes over time, as it does in markets."""
    X = sm.add_constant(group[["market_return", "yield_change"]])
    model = sm.OLS(group["weekly_return"], X).fit(cov_type="HC1")
    return pd.Series({
        "n_weeks": int(model.nobs),
        "first_week": group["date"].min().strftime("%Y-%m-%d"),
        "b_market": model.params["market_return"],
        "b_rate": model.params["yield_change"],
        "b_rate_se": model.bse["yield_change"],
        "b_rate_t": model.tvalues["yield_change"],
        "b_rate_pvalue": model.pvalues["yield_change"],
        "r_squared": model.rsquared,
    })


def rolling_b_rate(group, window=ROLLING_WEEKS):
    """Re-estimate b_rate on every 2-year window, sliding forward one week at a time."""
    group = group.sort_values("date")
    y = group["weekly_return"].to_numpy()
    X = np.column_stack([np.ones(len(group)), group["market_return"], group["yield_change"]])
    rows = []
    for end in range(window, len(group) + 1):
        coefs, *_ = np.linalg.lstsq(X[end - window:end], y[end - window:end], rcond=None)
        rows.append({"date": group["date"].iloc[end - 1].strftime("%Y-%m-%d"),
                     "b_market": coefs[1], "b_rate": coefs[2]})
    return pd.DataFrame(rows)


def main():
    con = sqlite3.connect(DB_PATH)
    df, names = load_data(con)
    df = add_sector_averages(df)

    # --- Full-period regression for each stock and sector average ---
    results = df.groupby(["ticker", "sector"]).apply(fit, include_groups=False).reset_index()
    results["n_weeks"] = results["n_weeks"].astype(int)
    results["significant_5pct"] = results["b_rate_pvalue"] < 0.05
    # Easier to read: effect of a 0.10 percentage point (10 basis point) rise in the yield
    results["return_per_10bp"] = results["b_rate"] * 0.10
    results = results.merge(names, on="ticker", how="left")
    results["name"] = results["name"].fillna(
        results["ticker"].map({"LIFE_AVG": "Average life insurer", "PC_AVG": "Average P&C insurer"}))
    results = results.sort_values(["sector", "b_rate"], ascending=[True, False])

    # --- Rolling 2-year estimates ---
    rolling = []
    for (ticker, sector), g in df.groupby(["ticker", "sector"]):
        if len(g) >= ROLLING_WEEKS:
            r = rolling_b_rate(g)
            r["ticker"], r["sector"] = ticker, sector
            rolling.append(r)
    rolling = pd.concat(rolling, ignore_index=True)

    # --- Save to the database and to CSV ---
    results.to_sql("rate_sensitivity", con, if_exists="replace", index=False)
    rolling.to_sql("rolling_sensitivity", con, if_exists="replace", index=False)
    con.close()
    results.to_csv(f"{OUT_DIR}/rate_sensitivity.csv", index=False)
    rolling.to_csv(f"{OUT_DIR}/rolling_sensitivity.csv", index=False)

    # --- Chart 1: rate sensitivity by company ---
    companies = results[~results["ticker"].isin(["LIFE_AVG", "PC_AVG"])].sort_values("b_rate")
    colors = companies["sector"].map({"Life": "#1D9E75", "P&C": "#534AB7"})
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(companies["name"], companies["return_per_10bp"] * 100, color=colors,
            xerr=companies["b_rate_se"] * 0.10 * 100 * 1.96, capsize=3)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Weekly return (%) for a 0.10 pp rise in the 10-year yield,\n"
                  "after controlling for the TSX (bars show 95% confidence intervals)")
    ax.set_title("Rate sensitivity: life (green) vs P&C (purple) insurers")
    fig.tight_layout()
    fig.savefig(f"{OUT_DIR}/chart_rate_sensitivity.png", dpi=150)
    plt.close(fig)

    # --- Chart 2: rolling sensitivity, life vs P&C average ---
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for ticker, label, color in [("LIFE_AVG", "Average life insurer", "#1D9E75"),
                                 ("PC_AVG", "Average P&C insurer", "#534AB7")]:
        r = rolling[rolling["ticker"] == ticker]
        ax.plot(pd.to_datetime(r["date"]), r["b_rate"] * 0.10 * 100, label=label, color=color)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.axvline(pd.Timestamp(IFRS17_DATE), color="gray", linestyle="--", linewidth=1)
    ax.text(pd.Timestamp(IFRS17_DATE), ax.get_ylim()[1] * 0.9, " IFRS 17", color="gray")
    ax.set_ylabel("Return (%) per 0.10 pp yield rise")
    ax.set_title("Rate sensitivity over time (rolling 2-year windows)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(f"{OUT_DIR}/chart_rolling_sensitivity.png", dpi=150)
    plt.close(fig)

    # --- Check ---
    show = results[["sector", "ticker", "n_weeks", "b_market", "b_rate", "b_rate_pvalue", "r_squared"]].copy()
    show["per_10bp"] = (results["return_per_10bp"] * 100).map("{:+.2f}%".format)
    show["sig?"] = results["significant_5pct"].map({True: "yes", False: "no"})
    for col in ["b_market", "b_rate", "r_squared"]:
        show[col] = show[col].map("{:.3f}".format)
    show["b_rate_pvalue"] = show["b_rate_pvalue"].map("{:.3f}".format)
    print("--- Rate sensitivity (full period) ---")
    print(show.to_string(index=False))
    print(f"\nRolling estimates: {len(rolling)} rows")
    print(f"Saved results to the database, and CSVs + 2 charts to '{OUT_DIR}'.")


if __name__ == "__main__":
    main()