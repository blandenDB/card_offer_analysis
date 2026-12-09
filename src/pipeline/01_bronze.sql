-- =====================================================================================
-- BRONZE: every source exactly as landed, read incrementally with Auto Loader.
-- Every row carries its source file, the file's modification time and the load time.
-- CSV columns stay STRING (inferColumnTypes => false) so nothing is changed on the way in.
-- Only ${landing_path} is read: held-back periods appear only after release.
-- R1 (fail): the business key must be present in every row.
-- =====================================================================================

CREATE OR REFRESH STREAMING TABLE bronze_ecif_party (
  CONSTRAINT r1_key_present EXPECT (PARTY_ID IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'ECIF customer master party deltas (pipe-delimited), as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/ecif/*/ECIF_PARTY_DELTA_*.csv',
                       format => 'csv', header => true, sep => '|', inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_deposit_account (
  CONSTRAINT r1_key_present EXPECT (ACCT_NBR IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Core deposit system account deltas, as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/core_deposit/*/DEP_ACCT_*.csv',
                       format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_deposit_balance (
  CONSTRAINT r1_key_present EXPECT (ACCT_NBR IS NOT NULL AND SNAP_DT IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Core deposit system quarter-end balance snapshots, as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/core_deposit/*/DEP_BAL_SNAP_*.csv',
                       format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_digital_activity (
  CONSTRAINT r1_key_present EXPECT (customerRef IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Digital channel quarterly activity (JSON lines), as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/digital/*/digital_activity_*.jsonl', format => 'json');

CREATE OR REFRESH STREAMING TABLE bronze_campaign_offer (
  CONSTRAINT r1_key_present EXPECT (offer_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Campaign tool Gold offer drops, as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/campaign_offer/*/GOLD_OFFER_DROP_*.csv',
                       format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_campaign_response (
  CONSTRAINT r1_key_present EXPECT (resp_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Campaign tool offer responses (including re-sent files), as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/campaign_response/*/GOLD_OFFER_RESP_*.csv',
                       format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_vendor_report (
  CONSTRAINT r1_key_present EXPECT (campaign IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Vendor one-dimensional cohort report per campaign (one JSON document per file), as landed'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/vendor_report/*/vendor_cohort_report_*.json',
                       format => 'json', multiLine => true);

CREATE OR REFRESH STREAMING TABLE bronze_cpi_food (
  CONSTRAINT r1_key_present EXPECT (series_id IS NOT NULL AND year IS NOT NULL AND period IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Public BLS CPI-U food at home, South (CUUR0300SAF11), as published'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/cpi_food/*.csv', format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_manifest (
  CONSTRAINT r1_key_present EXPECT (source_system IS NOT NULL AND period IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Per-period control manifests (record counts, control totals) sent by each source system'
AS SELECT *, _metadata.file_path AS _source_file, _metadata.file_modification_time AS _file_modified_at,
          current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/*/*/MANIFEST_*.json', format => 'json', multiLine => true);

CREATE OR REFRESH STREAMING TABLE bronze_ref_zip_region (
  CONSTRAINT r1_key_present EXPECT (POSTAL_CD IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Reference: ZIP to city, geography type, banking region and home branch'
AS SELECT *, _metadata.file_path AS _source_file, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/ref/branch_zip_region*.csv', format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_ref_branch (
  CONSTRAINT r1_key_present EXPECT (BR_NBR IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Reference: branches'
AS SELECT *, _metadata.file_path AS _source_file, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/ref/branches*.csv', format => 'csv', header => true, inferColumnTypes => false);

CREATE OR REFRESH STREAMING TABLE bronze_ref_offer_code (
  CONSTRAINT r1_key_present EXPECT (offer_cd IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Reference: offer codes (old and renamed) to offer variant'
AS SELECT *, _metadata.file_path AS _source_file, current_timestamp() AS _ingested_at
FROM STREAM read_files('${landing_path}/ref/offer_code_map*.csv', format => 'csv', header => true, inferColumnTypes => false);
