# TRD for GR-37: E2E M5 payer scorecard 2026-12-22T16-18-23

## Summary

Add verification tests to the existing `mart_payer_scorecard` model to ensure it meets R1‑R3: one row per payer, totals match the monthly mart, and each row includes payer name and correct month count.

## Acceptance criteria

- R1. One row per payer organization, built on mart_payer_adjudication_monthly
  Accepted when: `payer_organization_id` is unique and not null, every payer in `mart_payer_adjudication_monthly` has a row, and the model reads `mart_payer_adjudication_monthly`, not the source tables.
- R2. Totals match the monthly mart
  Accepted when: the sum of `adjudicated_claim_count`, of `paid_claim_count` and of `paid_amount` over all rows equals the same sum over `mart_payer_adjudication_monthly`, to the cent.
- R3. Each row names its payer and counts its months
  Accepted when: `payer_name` is not null, and `months_with_claims` is the number of rows the payer has in `mart_payer_adjudication_monthly`.

## Proposed changes

Modify `tests/models/mart_payer_scorecard.sql` to add three model‑level tests (sum consistency for adjudicated_claim_count, paid_claim_count, paid_amount, and month‑count verification) and column‑level not‑null test for `payer_name`. No new model or metric view files are needed.

### Model `mart_payer_scorecard`

```yaml grain-model
name: mart_payer_scorecard
description: One‑row‑per‑payer scorecard aggregating monthly adjudication data.
layer: mart
materialization: materialized_view
grain: one row per payer organization
schedule: daily
owner: data team
sensitivity: internal
tags:
  - payer
  - scorecard
sources:
  - workspace.dental_claims.mart_payer_adjudication_monthly
keys:
  primary:
    - payer_organization_id
  requirement: R1
columns:
  - name: payer_organization_id
    type: STRING
    description: Payer organization identifier.
    definition: Inherited from source mart_payer_adjudication_monthly
    requirements:
      - R1
    tests:
      - type: not_null
        requirement: R1
      - type: unique
        requirement: R1
  - name: payer_name
    type: STRING
    description: Payer name.
    definition: Inherited from source mart_payer_adjudication_monthly
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
  - name: months_with_claims
    type: BIGINT
    description: Number of months with adjudicated claims for the payer.
    definition: COUNT(*) of monthly rows for the payer in mart_payer_adjudication_monthly
    requirements:
      - R3
    tests: []
  - name: total_adjudicated_claim_count
    type: BIGINT
    description: Sum of adjudicated claim counts across all months for the payer.
    definition: SUM(adjudicated_claim_count) from mart_payer_adjudication_monthly per payer
    requirements:
      - R2
    tests: []
  - name: total_paid_claim_count
    type: BIGINT
    description: Sum of paid claim counts across all months for the payer.
    definition: SUM(paid_claim_count) from mart_payer_adjudication_monthly per payer
    requirements:
      - R2
    tests: []
  - name: total_paid_amount
    type: DECIMAL(18,2)
    description: Sum of paid amounts across all months for the payer, rounded to cents.
    definition: ROUND(SUM(paid_amount), 2) from mart_payer_adjudication_monthly per payer
    requirements:
      - R2
    tests: []
tests:
  - name: sum_adjudicated_claim_count_matches_monthly_mart
    requirement: R2
    description: Total adjudicated_claim_count in the scorecard equals the sum in the monthly mart (to the cent).
    sql: |-
      SELECT expected, actual FROM (
        SELECT (SELECT SUM(adjudicated_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected,
               (SELECT SUM(total_adjudicated_claim_count) FROM mart_payer_scorecard) AS actual
      ) WHERE expected <> actual
  - name: sum_paid_claim_count_matches_monthly_mart
    requirement: R2
    description: Total paid_claim_count in the scorecard equals the sum in the monthly mart.
    sql: |-
      SELECT expected, actual FROM (
        SELECT (SELECT SUM(paid_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected,
               (SELECT SUM(total_paid_claim_count) FROM mart_payer_scorecard) AS actual
      ) WHERE expected <> actual
  - name: sum_paid_amount_matches_monthly_mart
    requirement: R2
    description: Total paid_amount in the scorecard equals the sum in the monthly mart, rounded to cents.
    sql: |-
      SELECT expected, actual FROM (
        SELECT ROUND((SELECT SUM(paid_amount) FROM workspace.dental_claims.mart_payer_adjudication_monthly), 2) AS expected,
               ROUND((SELECT SUM(total_paid_amount) FROM mart_payer_scorecard), 2) AS actual
      ) WHERE expected <> actual
  - name: months_with_claims_correct_per_payer
    requirement: R3
    description: months_with_claims equals the number of monthly rows for each payer in the source mart.
    sql: |-
      SELECT e.payer_organization_id, e.expected, a.months_with_claims AS actual FROM (
        SELECT payer_organization_id, COUNT(*) AS expected
        FROM workspace.dental_claims.mart_payer_adjudication_monthly
        GROUP BY payer_organization_id
      ) e JOIN mart_payer_scorecard a ON e.payer_organization_id = a.payer_organization_id
      WHERE e.expected <> a.months_with_claims
```

## Verification plan

The added tests validate each requirement: primary‑key uniqueness and non‑null payer IDs (R1), column‑level not‑null for payer_name (R3), row‑level month count consistency (R3), and aggregate‑level sum checks for adjudicated claims, paid claims, and paid amount (R2). Running Grain’s test harness will surface any deviation.

## Maintenance plan

If the underlying monthly mart adds new columns or changes data types, revisit the column definitions and sum tests. The scorecard is refreshed daily; adjust the schedule if business needs change.

## Open decisions

None.

## Task plan

- Add the test file `tests/models/mart_payer_scorecard.sql` with the four SQL checks above.
- Run the Grain test suite to confirm all requirements pass.
- Document the new tests in the model’s README.
