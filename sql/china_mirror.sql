-- The same trade seen from both sides: what the exporter declared as sent to China,
-- and what China declared as coming from that country. A gap is normal: imports include
-- freight and insurance, shipments cross year ends, and China records country of origin.
SELECT x.refYear AS year, x.reporterCode AS reporter_code, x.reporterDesc AS reporter,
       x.cmdCode AS hs_code,
       x.primaryValue AS exporter_reported_usd,
       m.primaryValue AS china_reported_usd,
       m.primaryValue / nullif(x.primaryValue, 0) AS china_to_exporter_ratio
FROM fact_trade x
JOIN fact_trade m
  ON m.reporterCode = 156 AND m.partnerCode = x.reporterCode AND m.flowCode = 'M'
 AND m.refYear = x.refYear AND m.cmdCode = x.cmdCode
WHERE x.partnerCode = 156 AND x.flowCode = 'X'
ORDER BY year, reporter_code, hs_code;
