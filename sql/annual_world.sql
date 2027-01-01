-- One row per exporter, year and product. World records are already totals.
-- A missing exporter blanks that year's share for everyone; it never hides the
-- values that were observed.
WITH world AS (
    SELECT refYear AS year, reporterCode AS reporter_code,
           reporterDesc AS reporter, cmdCode AS hs_code,
           classificationCode AS hs_revision,
           primaryValue AS trade_value_usd,
           isReported AS is_reported, isAggregate AS is_aggregate
    FROM fact_trade
    WHERE partnerCode = 0 AND flowCode = 'X' AND primaryValue IS NOT NULL
),
panel AS (
    SELECT hs_code, count(DISTINCT reporter_code) AS exporters
    FROM selection_coverage
    WHERE flow_code = 'X'
    GROUP BY hs_code
),
year_totals AS (
    -- The share needs every configured exporter and one HS revision in that year.
    SELECT w.year, w.hs_code,
           CASE WHEN count(*) = any_value(p.exporters)
                 AND count(DISTINCT w.hs_revision) = 1
                THEN sum(w.trade_value_usd)
           END AS selected_exporters_usd
    FROM world w JOIN panel p USING (hs_code)
    GROUP BY w.year, w.hs_code
),
lagged AS (
    SELECT w.*, t.selected_exporters_usd,
           lag(year) OVER exporter AS prior_year,
           lag(hs_revision) OVER exporter AS prior_revision,
           lag(trade_value_usd) OVER exporter AS prior_value
    FROM world w JOIN year_totals t USING (year, hs_code)
    WINDOW exporter AS (PARTITION BY reporter_code, hs_code ORDER BY year)
)
SELECT year, reporter_code, reporter, hs_code, hs_revision, trade_value_usd,
       trade_value_usd / nullif(selected_exporters_usd, 0) AS share_of_selected_exporters,
       CASE WHEN year - prior_year = 1 AND hs_revision = prior_revision
            THEN trade_value_usd / nullif(prior_value, 0) - 1
       END AS yoy_growth_same_revision,
       is_reported, is_aggregate
FROM lagged
ORDER BY year, reporter_code, hs_code;
