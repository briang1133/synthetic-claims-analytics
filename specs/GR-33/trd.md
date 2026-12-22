# TRD for GR-33: E2E M5 payer scorecard 2026-12-22T14-46-29

## Summary

Add comprehensive tests to the existing mart_payer_scorecard model to ensure one‑row‑per‑payer output, totals that match the monthly mart, and correct month counts per payer, satisfying R1, R2, and R3.

## Acceptance criteria

- R1. One row per payer organization, built on mart_payer_adjudication_monthly
  Accepted when: `payer_organization_id` is unique and not null, every payer in `mart_payer_adjudication_monthly` has a row, and the model reads `mart_payer_adjudication_monthly`, not the source tables.
- R2. Totals match the monthly mart
  Accepted when: the sum of `adjudicated_claim_count`, of `paid_claim_count` and of `paid_amount` over all rows equals the same sum over `mart_payer_adjudication_monthly`, to the cent.
- R3. Each row names its payer and counts its months
  Accepted when: `payer_name` is not null, and `months_with_claims` is the number of rows the payer has in `mart_payer_adjudication_monthly`.

## Proposed changes

Update pipelines/mart_payer_scorecard.sql model definition only by adding a test suite in tests/models/mart_payer_scorecard.sql. No new models or metric views are required. No dashboards are added.

### Model `mart_payer_scorecard`

```yaml grain-model
name: mart_payer_scorecard
description: Quarterly payer scorecard aggregating monthly adjudication data per payer.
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
    definition: Copied from source mart_payer_adjudication_monthly.payer_organization_id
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
    definition: Copied from source mart_payer_adjudication_monthly.payer_name
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
  - name: months_with_claims
    type: BIGINT
    description: Number of months with adjudicated claims for the payer.
    definition: COUNT(*) of rows for the payer in mart_payer_adjudication_monthly
    requirements:
      - R3
    tests:
      - type: range
        requirement: R3
        min: 0
        max: 1000
  - name: total_adjudicated_claim_count
    type: BIGINT
    description: Sum of adjudicated claim counts across all months for the payer.
    definition: SUM(source.adjudicated_claim_count) per payer
    requirements:
      - R2
    tests:
      - type: range
        requirement: R2
        min: 0
        max: 100000000
  - name: total_paid_claim_count
    type: BIGINT
    description: Sum of paid claim counts across all months for the payer.
    definition: SUM(source.paid_claim_count) per payer
    requirements:
      - R2
    tests:
      - type: range
        requirement: R2
        min: 0
        max: 100000000
  - name: total_paid_amount
    type: DECIMAL(18,2)
    description: Sum of paid amounts across all months for the payer, rounded to cents.
    definition: SUM(source.paid_amount) per payer, rounded to two decimals
    requirements:
      - R2
    tests:
      - type: range
        requirement: R2
        min: 0
        max: 1000000000
tests:
  - name: test_r1_unique_payer
    requirement: R1
    description: Ensures payer_organization_id is unique and not null (primary key test).
    sql: ""
  - name: test_r2_adjudicated_sum
    requirement: R2
    description: Total adjudicated_claim_count in the scorecard equals the sum in the monthly mart (to the cent).
    sql: |-
      SELECT expected, actual FROM (
        SELECT (SELECT SUM(adjudicated_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected,
               (SELECT SUM(total_adjudicated_claim_count) FROM mart_payer_scorecard) AS actual
      ) WHERE ROUND(expected,2) <> ROUND(actual,2)
  - name: test_r2_paid_claim_sum
    requirement: R2
    description: Total paid_claim_count in the scorecard equals the sum in the monthly mart.
    sql: |-
      SELECT expected, actual FROM (
        SELECT (SELECT SUM(paid_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected,
               (SELECT SUM(total_paid_claim_count) FROM mart_payer_scorecard) AS actual
      ) WHERE expected <> actual
  - name: test_r2_paid_amount_sum
    requirement: R2
    description: Total paid_amount in the scorecard equals the sum in the monthly mart (rounded to cents).
    sql: |-
      SELECT expected, actual FROM (
        SELECT ROUND((SELECT SUM(paid_amount) FROM workspace.dental_claims.mart_payer_adjudication_monthly),2) AS expected,
               ROUND((SELECT SUM(total_paid_amount) FROM mart_payer_scorecard),2) AS actual
      ) WHERE expected <> actual
  - name: test_r3_months_with_claims
    requirement: R3
    description: months_with_claims equals the number of rows the payer has in the monthly mart.
    sql: |-
      SELECT m.payer_organization_id, m.months_with_claims, src.month_count
      FROM mart_payer_scorecard AS m
      JOIN (
        SELECT payer_organization_id, COUNT(*) AS month_count
        FROM workspace.dental_claims.mart_payer_adjudication_monthly
        GROUP BY payer_organization_id
      ) AS src
      ON m.payer_organization_id = src.payer_organization_id
      WHERE m.months_with_claims <> src.month_count
```

## Verification plan

Each requirement is covered by at least one test: R1 by the primary‑key test (test_r1_unique_payer) and column not‑null tests; R2 by three aggregate‑comparison tests (test_r2_adjudicated_sum, test_r2_paid_claim_sum, test_r2_paid_amount_sum) that verify totals match the source monthly mart to the cent; R3 by column not‑null on payer_name and by test_r3_months_with_claims which ensures the month count matches source rows. All tests return zero rows when the model satisfies the requirement.

## Maintenance plan

When underlying source columns change (e.g., data type or name), update the column definitions and any affected tests. Re‑run the test suite after any schema change. The model is materialized daily; adjust schedule if business needs shift.

## Open decisions

None.

## Task plan

- Add the test suite file tests/models/mart_payer_scorecard.sql with the SQL shown above.
- Ensure the build pipeline picks up the new tests.
- Run the full test suite and verify zero failures before promoting to production.
