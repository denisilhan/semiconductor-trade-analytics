-- Two selected exporters only. World records are already totals.
-- Require both reporters and one actual HS revision per year.
WITH world AS (
    SELECT refYear AS year, reporterCode AS reporter_code,
           reporterDesc AS reporter, cmdCode AS hs_code,
           classificationCode AS hs_revision,
           primaryValue AS trade_value_usd,
           isReported AS is_reported, isAggregate AS is_aggregate
    FROM fact_trade
    WHERE partnerCode = 0 AND flowCode = 'X' AND primaryValue IS NOT NULL
),
complete_years AS (
    SELECT c.year, c.hs_code
    FROM selection_coverage c
    WHERE c.partner_code = 0
    GROUP BY c.year, c.hs_code
    HAVING bool_and(c.status = 'observed')
       AND count(*) = (SELECT count(DISTINCT reporter_code)
                       FROM selection_coverage WHERE partner_code = 0)
       AND count(*) = (SELECT count(*) FROM world w
                       WHERE w.year = c.year AND w.hs_code = c.hs_code)
       AND 1 = (SELECT count(DISTINCT hs_revision) FROM world w
                WHERE w.year = c.year AND w.hs_code = c.hs_code)
),
shares AS (
    SELECT w.*,
           sum(trade_value_usd) OVER (PARTITION BY year, hs_code) AS selected_exporters_usd
    FROM world w
    JOIN complete_years c USING (year, hs_code)
),
lagged AS (
    SELECT *,
           lag(year) OVER (PARTITION BY reporter_code, hs_code ORDER BY year) AS prior_year,
           lag(hs_revision) OVER (PARTITION BY reporter_code, hs_code ORDER BY year)
               AS prior_revision,
           lag(trade_value_usd) OVER (PARTITION BY reporter_code, hs_code ORDER BY year)
               AS prior_value
    FROM shares
)
SELECT year, reporter_code, reporter, hs_code, hs_revision, trade_value_usd,
       trade_value_usd / nullif(selected_exporters_usd, 0) AS share_of_selected_exporters,
       CASE WHEN year - prior_year = 1 AND hs_revision = prior_revision
            THEN trade_value_usd / nullif(prior_value, 0) - 1
       END AS yoy_growth_same_revision,
       is_reported, is_aggregate
FROM lagged
ORDER BY year, reporter_code;
