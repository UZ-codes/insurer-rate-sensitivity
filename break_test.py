"""
Day 4b: did rate sensitivity change when Canadian insurers adopted IFRS 17 (January 2023)?

For each stock and sector average we estimate one regression with a 0/1 dummy
'post' (0 before 2023, 1 from January 2023):

    return = a + a_post*post
             + b_market*market + c*(post x market)
             + b_rate*yield_change + d*(post x yield_change) + error

    b_rate      = rate sensitivity BEFORE 2023
    b_rate + d  = rate sensitivity AFTER 2023
    d           = the change. If its p-value < 0.05, the change is statistically significant.

The market terms are also allowed to change after 2023, so a shift in how the stock
moves with the TSX isn't mistaken for a shift in rate sensitivity.

Run from the project folder (with .venv active), after regression.py:
    python break_test.py
"""

import sqlite3

import pandas as pd
import statsmodels.api as sm

DB_PATH = "db/insurers.db"
OUT_DIR = "output"
BREAK_DATE = "2023-01-01"   # IFRS 17 adoption, chosen in advance (not from the chart)


def load_data(con):
    df = pd.read_sql("SELECT * FROM v_regression_input", con)
    df["date"] = pd.to_datetime(df["date"])
    sec = (
        df.groupby(["date", "sector"])
        .agg(weekly_return=("weekly_return", "mean"),
             market_return=("market_return", "first"),
             yield_change=("yield_change", "first"))
        .reset_index()
    )
    sec["ticker"] = sec["sector"].map({"Life": "LIFE_AVG", "P&C": "PC_AVG"})
    return pd.concat([df, sec[df.columns]], ignore_index=True)


def break_test(g):
    g = g.copy()
    g["post"] = (g["date"] >= BREAK_DATE).astype(float)
    g["post_x_market"] = g["post"] * g["market_return"]
    g["post_x_yield"] = g["post"] * g["yield_change"]

    X = sm.add_constant(g[["post", "market_return", "post_x_market", "yield_change", "post_x_yield"]])
    m = sm.OLS(g["weekly_return"], X).fit(cov_type="HC1")

    after = m.t_test("yield_change + post_x_yield = 0")  # b_rate + d, with its own p-value
    return pd.Series({
        "weeks_before": int((g["post"] == 0).sum()),
        "weeks_after": int((g["post"] == 1).sum()),
        "b_rate_before": m.params["yield_change"],
        "p_before": m.pvalues["yield_change"],
        "b_rate_after": float(after.effect[0]),
        "p_after": float(after.pvalue),
        "change_d": m.params["post_x_yield"],
        "p_change": m.pvalues["post_x_yield"],
    })


def main():
    con = sqlite3.connect(DB_PATH)
    df = load_data(con)

    # Need enough weeks on both sides of the break (Definity only has data from late 2021).
    res = (df.groupby(["ticker", "sector"])
             .apply(break_test, include_groups=False)
             .reset_index())
    res["change_significant_5pct"] = res["p_change"] < 0.05
    res = res.sort_values(["sector", "ticker"])

    res.to_sql("rate_sensitivity_break", con, if_exists="replace", index=False)
    con.close()
    res.to_csv(f"{OUT_DIR}/rate_sensitivity_break.csv", index=False)

    # --- Check: show everything per 10bp (0.10 pp) rise in the yield, in % ---
    per10 = lambda s: (s * 0.10 * 100).map("{:+.2f}%".format)
    p = lambda s: s.map("{:.3f}".format)
    show = pd.DataFrame({
        "sector": res["sector"],
        "ticker": res["ticker"],
        "weeks b/a": res["weeks_before"].astype(int).astype(str) + "/" + res["weeks_after"].astype(int).astype(str),
        "before": per10(res["b_rate_before"]),
        "p_bef": p(res["p_before"]),
        "after": per10(res["b_rate_after"]),
        "p_aft": p(res["p_after"]),
        "change": per10(res["change_d"]),
        "p_chg": p(res["p_change"]),
        "sig change?": res["change_significant_5pct"].map({True: "yes", False: "no"}),
    })
    print(f"--- Rate sensitivity before vs after {BREAK_DATE} (return per 10bp yield rise) ---")
    print(show.to_string(index=False))
    print(f"\nSaved to the database (rate_sensitivity_break) and {OUT_DIR}/rate_sensitivity_break.csv")


if __name__ == "__main__":
    main()