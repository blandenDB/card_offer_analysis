-- =====================================================================================
-- RECONCILIATION: every file named in a source manifest, compared with what landed,
-- what reached silver and what was quarantined. Status RECONCILED or BREAK.
-- R2 (fail): a file named in a manifest must not be empty.
-- R22 (warn): every file should reconcile; a break stays visible in the event log.
-- =====================================================================================

CREATE OR REFRESH MATERIALIZED VIEW recon_file_control (
  CONSTRAINT r2_file_not_empty   EXPECT (landed_rows > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT r22_file_reconciled EXPECT (status = 'RECONCILED')
)
COMMENT 'Per file and period: manifest control count and total vs landed, loaded, quarantined and deduplicated rows'
AS WITH manifest AS (
  SELECT source_system, period, to_timestamp(delivered_ts) AS delivered_ts,
         f.file AS file_name, CAST(f.record_count AS BIGINT) AS control_count,
         CAST(f.control_total_LEDGER_BAL AS DECIMAL(18, 2)) AS control_total
  FROM (SELECT *, explode(files) AS f FROM bronze_manifest)
), landed AS (
  SELECT element_at(split(_source_file, '/'), -1) AS file_name, count(*) AS landed_rows, CAST(NULL AS DECIMAL(18, 2)) AS landed_total FROM bronze_ecif_party GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*), NULL FROM bronze_deposit_account GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*), sum(CAST(LEDGER_BAL AS DECIMAL(18, 2))) FROM bronze_deposit_balance GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*), NULL FROM bronze_digital_activity GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*), NULL FROM bronze_campaign_offer GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*), NULL FROM bronze_campaign_response GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), sum(size(rows)), NULL FROM bronze_vendor_report GROUP BY 1
), loaded AS (
  SELECT element_at(split(_source_file, '/'), -1) AS file_name, count(*) AS loaded_rows FROM silver_deposit_balance GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM silver_digital_quarter GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM silver_offer GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM silver_response GROUP BY 1
), quarantined AS (
  SELECT element_at(split(_source_file, '/'), -1) AS file_name, count(*) AS quarantined_rows FROM quarantine_deposit_balance GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM quarantine_digital GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM quarantine_offer GROUP BY 1
  UNION ALL SELECT element_at(split(_source_file, '/'), -1), count(*) FROM quarantine_response GROUP BY 1
)
SELECT
  m.source_system, m.period, m.file_name, m.delivered_ts,
  m.control_count, coalesce(l.landed_rows, 0) AS landed_rows,
  m.control_total, l.landed_total,
  -- row-level tracking exists for balances, digital, offers and responses
  CASE WHEN m.file_name RLIKE '^(DEP_BAL_SNAP|digital_activity|GOLD_OFFER_DROP|GOLD_OFFER_RESP)' THEN coalesce(ld.loaded_rows, 0) END AS loaded_rows,
  CASE WHEN m.file_name RLIKE '^(DEP_BAL_SNAP|digital_activity|GOLD_OFFER_DROP|GOLD_OFFER_RESP)' THEN coalesce(q.quarantined_rows, 0) END AS quarantined_rows,
  CASE WHEN m.file_name RLIKE '^(DEP_BAL_SNAP|digital_activity|GOLD_OFFER_DROP|GOLD_OFFER_RESP)'
       THEN coalesce(l.landed_rows, 0) - coalesce(ld.loaded_rows, 0) - coalesce(q.quarantined_rows, 0) END AS deduplicated_rows,
  CASE WHEN coalesce(l.landed_rows, 0) = m.control_count
        AND (m.control_total IS NULL OR abs(l.landed_total - m.control_total) < 0.01)
       THEN 'RECONCILED' ELSE 'BREAK' END AS status,
  concat_ws('; ',
    CASE WHEN coalesce(l.landed_rows, 0) <> m.control_count
         THEN concat('rows: manifest ', m.control_count, ', landed ', coalesce(l.landed_rows, 0)) END,
    CASE WHEN m.control_total IS NOT NULL AND abs(l.landed_total - m.control_total) >= 0.01
         THEN concat('ledger total: manifest ', m.control_total, ', landed ', l.landed_total) END) AS break_detail
FROM manifest m
LEFT JOIN landed l ON l.file_name = m.file_name
LEFT JOIN loaded ld ON ld.file_name = m.file_name
LEFT JOIN quarantined q ON q.file_name = m.file_name;
