-- One snapshot, one World aggregate. Never add World to bilateral partners.
-- Missing values remain NULL; quantity without a valid unit is not a machine count.
SELECT
    reporterCode AS reporter_code,
    partnerCode AS partner_code,
    period AS year,
    classificationCode AS hs_revision,
    cmdCode AS commodity_code,
    primaryValue AS trade_value_usd,
    round(primaryValue / 1000000000, 3) AS trade_value_usd_billions,
    netWgt AS net_weight_kg,
    qtyUnitCode AS quantity_unit_code,
    isReported AS is_reported,
    isAggregate AS is_aggregate,
    isNetWgtEstimated AS is_net_weight_estimated
FROM trade
WHERE partnerCode = 0 AND flowCode = 'X'
ORDER BY reporterCode, period, cmdCode;
