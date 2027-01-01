-- One row per exporter, destination, year and product. World is only the denominator.
-- Comtrade publishes trade with Taiwan under code 490, "Other Asia, nes"; the code can
-- also hold Asian trade without a stated country, so both names are kept.
SELECT p.refYear AS year, p.reporterCode AS reporter_code, p.reporterDesc AS reporter,
       p.partnerCode AS partner_code, p.partnerISO AS partner_iso,
       CASE WHEN p.partnerCode = 490 THEN 'Taiwan (Other Asia, nes)'
            ELSE p.partnerDesc END AS partner,
       p.cmdCode AS hs_code, p.classificationCode AS hs_revision,
       p.primaryValue AS trade_value_usd,
       p.primaryValue / nullif(w.primaryValue, 0) AS share_of_exporter_world,
       rank() OVER (PARTITION BY p.refYear, p.reporterCode, p.cmdCode
                    ORDER BY p.primaryValue DESC) AS partner_rank
FROM fact_trade p
JOIN fact_trade w
  ON w.partnerCode = 0
 AND p.refYear = w.refYear AND p.reporterCode = w.reporterCode
 AND p.cmdCode = w.cmdCode AND p.flowCode = w.flowCode
 AND p.classificationCode = w.classificationCode
WHERE p.partnerCode <> 0 AND p.flowCode = 'X' AND p.primaryValue IS NOT NULL
ORDER BY year, reporter_code, hs_code, partner_rank, partner_code;
