-- Unavailable is not zero. This table also exposes incomplete collection.
-- partner_code is NULL when the request covered every partner.
SELECT year, reporter_code, partner_code, flow_code, hs_code, status, row_count, snapshot
FROM selection_coverage
ORDER BY year, flow_code DESC, reporter_code, partner_code, hs_code;
