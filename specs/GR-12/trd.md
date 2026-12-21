# TRD for GR-12: E2E design 2026-11-17T03-47-53

## Summary

Create a single mart model `mart_payer_monthly_adjudication` that aggregates adjudicated dental claim metrics per payer organization and adjudication month, satisfying all five requirements (R1‑R5). The model joins `fact_claim` with `dim_organization` to surface the payer name, computes median and 90th percentile days‑to‑adjudication, counts paid claims, and sums paid amounts. Comprehensive tests are defined for each requirement.

## Acceptance criteria

- R1. One row per payer organization and adjudication month
  Accepted when: no two rows share a payer organization and month, and the number of rows equals the number of distinct payer and month pairs among adjudicated claims in `fact_claim`.
- R2. Only adjudicated claims are counted: paid, partially paid and denied
  Accepted when: the total adjudicated claim count across all rows equals the count of `fact_claim` rows with a `final_adjudication_date`, and pending, rejected and held claims never appear.
- R3. Median and 90th percentile days to adjudication for each payer and month
  Accepted when: neither is ever negative or null, and the 90th percentile is never below the median.
- R4. Paid claim count and paid amount for each payer and month
  Accepted when: the paid amount summed over all rows equals the sum of `fact_claim.paid_amount` for adjudicated claims, and a paid claim is one with status `paid`.
- R5. Each row names its payer
  Accepted when: every row carries the payer's `organization_name` from `dim_organization`, and no row has a missing name.

## Proposed changes

Add file `pipelines/mart_payer_monthly_adjudication.sql` implementing the aggregation. Add test files in `tests/models/mart_payer_monthly_adjudication.sql` containing five validation queries, one per requirement. No existing models are modified because the repository was empty.

### Model `mart_payer_monthly_adjudication`

```yaml grain-model
name: mart_payer_monthly_adjudication
description: Aggregated metrics of adjudicated dental claims per payer organization and month. Provides median and 90th percentile days to adjudication, paid claim count, and paid amount, together with payer name.
layer: mart
materialization: materialized_view
grain: one row per payer organization and adjudication month
schedule: daily
owner: revenue_cycle_team
sensitivity: internal
tags:
  - payer_adjudication
  - finance
  - operations
sources:
  - workspace.dental_claims.fact_claim
  - workspace.dental_claims.dim_organization
keys:
  primary:
    - payer_organization_id
    - adjudication_month
  requirement: R1
columns:
  - name: payer_organization_id
    type: STRING
    description: Identifier of the payer organization (FK to dim_organization).
    definition: Directly from fact_claim.payer_organization_id.
    requirements:
      - R1
      - R5
    tests:
      - type: not_null
        requirement: R5
  - name: payer_organization_name
    type: STRING
    description: Human‑readable name of the payer organization.
    definition: dim_organization.organization_name joined on payer_organization_id where dim_organization.organization_type = 'payer'.
    requirements:
      - R5
    tests:
      - type: not_null
        requirement: R5
  - name: adjudication_month
    type: DATE
    description: First day of the month of the claim's final adjudication date.
    definition: DATE_TRUNC('month', fact_claim.final_adjudication_date).
    requirements:
      - R1
    tests:
      - type: not_null
        requirement: R1
  - name: median_days_to_adjudication
    type: BIGINT
    description: Median number of calendar days from clearinghouse receipt to payer remittance.
    definition: MEDIAN(fact_claim.days_to_adjudication) over the payer‑month group.
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
      - type: range
        requirement: R3
        min: 0
  - name: pct90_days_to_adjudication
    type: BIGINT
    description: 90th percentile of days to adjudication for the payer‑month.
    definition: PERCENTILE(fact_claim.days_to_adjudication, 0.9) over the payer‑month group.
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
      - type: range
        requirement: R3
        min: 0
      - type: relationship
        requirement: R3
        to: mart_payer_monthly_adjudication
        column: median_days_to_adjudication
  - name: paid_claim_count
    type: BIGINT
    description: Number of claims with claim_status = 'paid' for the payer‑month.
    definition: COUNT_IF(fact_claim.claim_status = 'paid') over the payer‑month group.
    requirements:
      - R4
    tests:
      - type: not_null
        requirement: R4
      - type: range
        requirement: R4
        min: 0
  - name: paid_amount
    type: DOUBLE
    description: Sum of paid_amount for all adjudicated claims (paid, partially_paid, denied) in the payer‑month.
    definition: SUM(fact_claim.paid_amount) over the payer‑month group where fact_claim.final_adjudication_date IS NOT NULL.
    requirements:
      - R4
    tests:
      - type: not_null
        requirement: R4
      - type: range
        requirement: R4
        min: 0
  - name: adjudicated_claim_count
    type: BIGINT
    description: Total number of adjudicated claims (any status) for the payer‑month.
    definition: COUNT(*) over the payer‑month group where fact_claim.final_adjudication_date IS NOT NULL.
    requirements:
      - R2
    tests:
      - type: not_null
        requirement: R2
tests:
  - name: test_r1_row_count
    requirement: R1
    description: Validate that the model contains exactly one row per distinct payer organization and adjudication month.
    sql: |-
      SELECT COUNT(*) AS model_rows FROM mart_payer_monthly_adjudication
      UNION ALL
      SELECT COUNT(DISTINCT payer_organization_id, adjudication_month) AS expected_rows FROM workspace.dental_claims.fact_claim WHERE final_adjudication_date IS NOT NULL
  - name: test_r2_claim_counts
    requirement: R2
    description: Confirm total adjudicated claim count matches source rows with a final adjudication date and excludes pending/rejected/held claims.
    sql: |-
      SELECT SUM(adjudicated_claim_count) AS model_total FROM mart_payer_monthly_adjudication
      UNION ALL
      SELECT COUNT(*) AS source_total FROM workspace.dental_claims.fact_claim WHERE final_adjudication_date IS NOT NULL
  - name: test_r3_percentiles_order
    requirement: R3
    description: Ensure 90th percentile is never less than the median and both are non‑negative.
    sql: SELECT * FROM mart_payer_monthly_adjudication WHERE pct90_days_to_adjudication < median_days_to_adjudication OR median_days_to_adjudication < 0 OR pct90_days_to_adjudication < 0
  - name: test_r4_paid_sums
    requirement: R4
    description: Validate paid claim count and paid amount against source aggregates for paid claims only (status = 'paid') and total paid amount for all adjudicated claims.
    sql: |-
      WITH src AS (
        SELECT payer_organization_id,
               DATE_TRUNC('month', final_adjudication_date) AS adjudication_month,
               COUNT_IF(claim_status = 'paid') AS src_paid_cnt,
               SUM(paid_amount) AS src_paid_amt
        FROM workspace.dental_claims.fact_claim
        WHERE final_adjudication_date IS NOT NULL
        GROUP BY payer_organization_id, adjudication_month
      )
      SELECT m.payer_organization_id, m.adjudication_month
      FROM mart_payer_monthly_adjudication m
      JOIN src s USING (payer_organization_id, adjudication_month)
      WHERE m.paid_claim_count <> s.src_paid_cnt
         OR ABS(m.paid_amount - s.src_paid_amt) > 0.0001
  - name: test_r5_payer_name_not_null
    requirement: R5
    description: Check that every row includes a non‑null payer organization name.
    sql: SELECT * FROM mart_payer_monthly_adjudication WHERE payer_organization_name IS NULL
```

## Verification plan

Each requirement is covered by at least one explicit test in the model definition. R1 is verified by the primary‑key uniqueness (enforced automatically) and the `test_r1_row_count` query. R2 is verified by `test_r2_claim_counts`. R3 is verified by column‑level not‑null/range tests and `test_r3_percentiles_order`. R4 is verified by column‑level not‑null/range tests and `test_r4_paid_sums`. R5 is verified by the not‑null test on `payer_organization_name` and `test_r5_payer_name_not_null`.

## Maintenance plan

Refresh the materialized view daily; the daily schedule will recompute the aggregates for any newly adjudicated claims. If new claim statuses are introduced, update the R2 and R4 definitions accordingly. Schema changes to `dim_organization` (e.g., renaming `organization_name`) require a model change. The model lives in the team’s dev schema; promote to prod via the standard release pipeline.

## Open decisions

- **Month extraction method**: We chose `DATE_TRUNC('month', final_adjudication_date)` to define the adjudication month. If the business prefers a fiscal month offset, adjust the expression accordingly.
- **Paid amount definition**: Requirement R4 states the paid amount includes every adjudicated claim’s payment, even for denied/partially_paid claims. This model sums `paid_amount` for all adjudicated claims; confirm with stakeholders that this aligns with reporting expectations.

## Task plan

- Create `pipelines/mart_payer_monthly_adjudication.sql` with the SELECT aggregation joining `fact_claim` and `dim_organization`.
- Add `tests/models/mart_payer_monthly_adjudication.sql` containing the five test queries above.
- Run a dev build to validate that all tests pass.
- Document the model in the data catalog and assign ownership to the revenue cycle team.
- Schedule the materialized view to refresh daily in the production environment.
