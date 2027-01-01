-- How dependent is each exporter on a few destinations?
-- HHI is the sum of squared destination shares: near 0 is spread out, 1 is one buyer.
-- Only selections that requested every partner qualify (coverage partner_code IS NULL).
SELECT p.refYear AS year, p.reporterCode AS reporter_code, p.reporterDesc AS reporter,
       p.cmdCode AS hs_code, count(*) AS destinations,
       sum(power(p.primaryValue / nullif(w.primaryValue, 0), 2)) AS partner_hhi
FROM fact_trade p
JOIN fact_trade w
  ON w.partnerCode = 0
 AND p.refYear = w.refYear AND p.reporterCode = w.reporterCode
 AND p.cmdCode = w.cmdCode AND p.flowCode = w.flowCode
 AND p.classificationCode = w.classificationCode
JOIN selection_coverage c
  ON c.partner_code IS NULL AND c.status = 'observed' AND c.flow_code = 'X'
 AND c.year = p.refYear AND c.reporter_code = p.reporterCode AND c.hs_code = p.cmdCode
WHERE p.partnerCode <> 0 AND p.flowCode = 'X' AND p.primaryValue IS NOT NULL
GROUP BY ALL
ORDER BY year, reporter_code, hs_code;
