# How sensitive are Canadian insurer stocks to interest rates?

**Interactive dashboard:** [Canadian Insurer Rate Sensitivity on Tableau Public](https://public.tableau.com/app/profile/uzair.iqbal4945/viz/CanadianInsurerRateSensitivity/Insurerratesensitivity)

An end-to-end analysis of how the stock prices of Canadian life and property & casualty (P&C) insurers respond to changes in the 10-year Government of Canada bond yield, and whether that relationship changed when insurers adopted the IFRS 17 accounting standard in January 2023.

Built with **Python** (pandas, statsmodels), **SQL** (SQLite) and **Tableau**.

---

## Key findings

1. **Before 2023, life insurers moved strongly with interest rates.** After controlling for the overall market (S&P/TSX Composite), the average Canadian life insurer's stock rose about **0.52% for every 0.10 percentage point (10bp) rise** in the 10-year yield (p < 0.001).
2. **From 2023, that sensitivity fell to roughly zero** (+0.01% per 10bp, p = 0.95). The drop is statistically significant (p < 0.001) and appears for Manulife, Sun Life and Great-West Lifeco individually.
3. **P&C insurers showed no significant rate sensitivity**, before or after 2023. This fits their shorter-term liabilities.
4. The timing matches **IFRS 17 adoption** (the break date was chosen in advance, not read off the chart) and the period of tighter asset-liability hedging after the 2022 rate shock. The test shows *when* the relationship changed, not *why*.

| | Before 2023 (% per 10bp) | After 2023 (% per 10bp) | Change p-value |
|---|---|---|---|
| Average life insurer | +0.52 | +0.01 | < 0.001 |
| Manulife | +0.80 | +0.06 | < 0.001 |
| Sun Life | +0.51 | −0.02 | 0.001 |
| Great-West Lifeco | +0.29 | −0.23 | 0.010 |
| iA Financial | +0.50 | +0.21 | 0.129 |
| Average P&C insurer | −0.06 | +0.08 | 0.377 |

*After-2023 estimates for individual companies are not statistically different from zero.*

**2026 performance:** life insurers returned +24.7% year to date on average, against +8.7% for the TSX and +4.1% for P&C insurers. These returns alone don't show that rates caused the difference; the regression is what separates the rate effect from general market moves.

---

## Data

| Source | Data | Frequency |
|---|---|---|
| Yahoo Finance (via `yfinance`) | Dividend-adjusted prices for 7 insurers and the S&P/TSX Composite | Daily → weekly |
| Bank of Canada Valet API | 10-year benchmark bond yield (series `BD.CDN.10YR.DQ.YLD`) | Daily → weekly |

- **Period:** January 2015 to December 2026, 625 weeks.
- **Life insurers:** Manulife (MFC), Sun Life (SLF), Great-West Lifeco (GWO), iA Financial (IAG).
- **P&C insurers:** Intact (IFC), Definity (DFY), Fairfax (FFH).

## Method

For each stock, and for an equal-weighted "average life insurer" and "average P&C insurer":

```
weekly_return = a + b_market × TSX_return + b_rate × change_in_10y_yield + error
```

- **b_rate** measures how much the stock moves when yields change, *after removing what the overall market explains*.
- Estimated by OLS with heteroskedasticity-robust (HC1) standard errors, since return volatility isn't constant.
- **Rolling estimates:** the same regression on every 2-year (104-week) window, to see how sensitivity changed over time.
- **Structural break test:** an interaction term `post2023 × yield_change` tests whether sensitivity changed at IFRS 17 adoption (January 2023). The market term is also allowed to change after 2023.

### Why these choices
- **Weekly data:** daily returns are noisy, and stocks and bonds close at slightly different times.
- **Adjusted prices:** returns include dividends.
- **The current, unfinished week is dropped** so a partial week doesn't distort the last return.

---

## Pipeline

```
get_data.py       → download prices and yields, convert to weekly   → data/*.csv
build_db.py       → load into SQLite with a schema                  → db/insurers.db
sql/kpis.sql      → KPI views: returns, yield changes, YTD, volatility
run_kpis.py       → create the views, export KPI tables             → output/*.csv
regression.py     → full-period and rolling regressions + charts    → output/
break_test.py     → before/after-2023 structural break test         → output/
export_tableau.py → tidy CSVs for the dashboard                     → output/tableau/
```

### Run it yourself

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python get_data.py
python build_db.py
python run_kpis.py
python regression.py
python break_test.py
python export_tableau.py
```

---

## Limitations

- **Correlation, not causation.** Yields and insurer stocks can react to the same news (for example, strong economic data), so b_rate is an association, not a causal effect.
- **Definity** only listed in November 2021, so its pre-2023 estimate rests on about 58 weeks of data and is unreliable.
- **Rolling 2-year estimates are noisy** and are dated at the end of each window, so a point plotted at a date summarizes the previous two years.
- **Sector averages are equal-weighted**, not weighted by company size.
- Only the 10-year yield is used; insurers are also exposed to credit spreads and the shape of the yield curve.

## Author

Uzair Iqbal, Statistics Specialist and Mathematics Major, University of Toronto Mississauga
