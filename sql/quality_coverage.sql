-- Unavailable is not zero. This table also exposes incomplete collection.
SELECT year, reporter_code, partner_code, hs_code, status, snapshot
FROM selection_coverage
ORDER BY year, reporter_code, partner_code, hs_code;
