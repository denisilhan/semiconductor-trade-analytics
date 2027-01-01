-- China's own import records by origin country. Never add these to export records:
-- the same machine can appear once as an export and once as an import.
SELECT p.refYear AS year, p.partnerCode AS origin_code, p.partnerISO AS origin_iso,
       CASE WHEN p.partnerCode = 490 THEN 'Taiwan (Other Asia, nes)'
            WHEN p.partnerCode = 156 THEN 'China (returned goods)'
            ELSE p.partnerDesc END AS origin,
       p.cmdCode AS hs_code, p.classificationCode AS hs_revision,
       p.primaryValue AS import_value_usd,
       p.primaryValue / nullif(w.primaryValue, 0) AS share_of_china_imports,
       rank() OVER (PARTITION BY p.refYear, p.cmdCode ORDER BY p.primaryValue DESC) AS origin_rank
FROM fact_trade p
JOIN fact_trade w
  ON w.partnerCode = 0
 AND p.refYear = w.refYear AND p.reporterCode = w.reporterCode
 AND p.cmdCode = w.cmdCode AND p.flowCode = w.flowCode
 AND p.classificationCode = w.classificationCode
WHERE p.reporterCode = 156 AND p.flowCode = 'M'
  AND p.partnerCode <> 0 AND p.primaryValue IS NOT NULL
ORDER BY year, hs_code, origin_rank, origin_code;
