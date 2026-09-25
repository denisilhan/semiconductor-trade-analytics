-- China share of each reporter's World aggregate; matching HS revision required.
-- Missing selections yield no row. World is an aggregate, China is bilateral.
SELECT w.refYear AS year, w.reporterCode AS reporter_code,
       w.reporterDesc AS reporter, w.cmdCode AS hs_code,
       w.classificationCode AS hs_revision,
       c.primaryValue AS exports_to_china_usd,
       w.primaryValue AS world_exports_usd,
       c.primaryValue / nullif(w.primaryValue, 0) AS china_share_of_world,
       c.isReported AS china_is_reported,
       c.isAggregate AS china_is_aggregate
FROM fact_trade w
JOIN fact_trade c
  ON w.refYear = c.refYear AND w.reporterCode = c.reporterCode
 AND w.cmdCode = c.cmdCode AND w.flowCode = c.flowCode
 AND w.classificationCode = c.classificationCode
WHERE w.partnerCode = 0 AND c.partnerCode = 156
  AND w.flowCode = 'X'
  AND w.primaryValue IS NOT NULL AND c.primaryValue IS NOT NULL
ORDER BY year, reporter_code;
