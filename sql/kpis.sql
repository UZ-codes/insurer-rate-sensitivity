-- Day 3: KPI views for the insurer rate-sensitivity project.
-- A VIEW is a saved query: it stores the SQL, not a copy of the data,
-- so it always reflects whatever is in the tables.
-- Run this file with run_kpis.py, or paste it into DB Browser's Execute SQL tab.

DROP VIEW IF EXISTS v_performance;
DROP VIEW IF EXISTS v_annual_returns;
DROP VIEW IF EXISTS v_regression_input;
DROP VIEW IF EXISTS v_yield_changes;
DROP VIEW IF EXISTS v_weekly_returns;


-- 1. Weekly return for every stock (and the TSX).
--    LAG(close) looks up the same ticker's close from the previous week.
CREATE VIEW v_weekly_returns AS
SELECT
    date,
    ticker,
    close,
    close / LAG(close) OVER (PARTITION BY ticker ORDER BY date) - 1 AS weekly_return
FROM prices;


-- 2. Weekly change in the 10-year yield, in percentage points.
--    Example: 3.59 -> 3.69 is a change of +0.10.
CREATE VIEW v_yield_changes AS
SELECT
    date,
    yield_10y,
    yield_10y - LAG(yield_10y) OVER (ORDER BY date) AS yield_change
FROM yields;


-- 3. Everything the Day 4 regression needs, one row per stock per week:
--    the stock's return, the market's return and the yield change.
CREATE VIEW v_regression_input AS
SELECT
    r.date,
    r.ticker,
    c.sector,
    r.weekly_return,
    m.weekly_return AS market_return,
    y.yield_change
FROM v_weekly_returns r
JOIN companies c       ON c.ticker = r.ticker
JOIN v_weekly_returns m ON m.date = r.date AND m.ticker = '^GSPTSE'
JOIN v_yield_changes y  ON y.date = r.date
WHERE r.ticker <> '^GSPTSE'
  AND r.weekly_return IS NOT NULL
  AND m.weekly_return IS NOT NULL
  AND y.yield_change IS NOT NULL;


-- 4. Calendar-year return for each ticker.
--    Year-end close = the last weekly close of that year.
--    The latest year's figure is the year-to-date (YTD) return.
CREATE VIEW v_annual_returns AS
WITH year_end AS (
    SELECT
        ticker,
        substr(date, 1, 4) AS year,
        close,
        ROW_NUMBER() OVER (PARTITION BY ticker, substr(date, 1, 4) ORDER BY date DESC) AS rn
    FROM prices
)
SELECT
    ticker,
    year,
    close AS year_end_close,
    close / LAG(close) OVER (PARTITION BY ticker ORDER BY year) - 1 AS annual_return
FROM year_end
WHERE rn = 1;


-- 5. Headline KPIs per ticker: latest close, YTD return, 1-year return,
--    and the variance of weekly returns (Python turns it into volatility,
--    because SQLite has no built-in standard deviation or square root).
CREATE VIEW v_performance AS
WITH latest AS (
    SELECT
        ticker,
        date,
        close,
        LAG(close, 52) OVER (PARTITION BY ticker ORDER BY date) AS close_52w_ago,
        ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) AS rn
    FROM prices
),
risk AS (
    SELECT
        ticker,
        COUNT(weekly_return) AS n_weeks,
        AVG(weekly_return * weekly_return) - AVG(weekly_return) * AVG(weekly_return) AS var_population
    FROM v_weekly_returns
    WHERE weekly_return IS NOT NULL
    GROUP BY ticker
),
ytd AS (
    SELECT ticker, annual_return AS ytd_return
    FROM v_annual_returns
    WHERE year = (SELECT MAX(substr(date, 1, 4)) FROM prices)
)
SELECT
    c.ticker,
    c.name,
    c.sector,
    l.date                                   AS as_of,
    ROUND(l.close, 2)                        AS latest_close,
    ytd.ytd_return,
    l.close / l.close_52w_ago - 1            AS return_1y,
    risk.n_weeks,
    risk.var_population * risk.n_weeks / (risk.n_weeks - 1) AS weekly_variance
FROM latest l
JOIN companies c ON c.ticker = l.ticker
JOIN risk        ON risk.ticker = l.ticker
LEFT JOIN ytd    ON ytd.ticker = l.ticker
WHERE l.rn = 1;