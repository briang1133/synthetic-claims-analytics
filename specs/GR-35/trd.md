# TRD for GR-35: E2E M5 payer scorecard 2026-12-22T15-02-37

## Summary

Add verification tests and documentation to the existing mart_payer_scorecard model to ensure one row per payer, correct totals matching the monthly mart, and accurate month counts as required by R1, R2, and R3.

## Acceptance criteria

- R1. One row per payer organization, built on mart_payer_adjudication_monthly
  Accepted when: `payer_organization_id` is unique and not null, every payer in `mart_payer_adjudication_monthly` has a row, and the model reads `mart_payer_adjudication_monthly`, not the source tables.
- R2. Totals match the monthly mart
  Accepted when: the sum of `adjudicated_claim_count`, of `paid_claim_count` and of `paid_amount` over all rows equals the same sum over `mart_payer_adjudication_monthly`, to the cent.
- R3. Each row names its payer and counts its months
  Accepted when: `payer_name` is not null, and `months_with_claims` is the number of rows the payer has in `mart_payer_adjudication_monthly`.

## Proposed changes

Update pipelines/mart_payer_scorecard.sql to include primary key definition and column descriptions if missing. Add tests in tests/models/mart_payer_scorecard.sql covering uniqueness, non‑null, total aggregation equality, and month count correctness.

### Model `mart_payer_scorecard`

```yaml grain-model
name: mart_payer_scorecard
description: One row per payer organization aggregating totals from mart_payer_adjudication_monthly for quarterly scorecards.
layer: mart
materialization: materialized_view
grain: one row per payer organization
schedule: 0 0 * * *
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
    definition: Propagated from source mart_payer_adjudication_monthly.payer_organization_id.
    requirements:
      - R1
      - R3
    tests:
      - type: not_null
        requirement: R1
      - type: unique
        requirement: R1
  - name: payer_name
    type: STRING
    description: Payer name.
    definition: Propagated from source mart_payer_adjudication_monthly.payer_name.
    requirements:
      - R1
      - R3
    tests:
      - type: not_null
        requirement: R3
  - name: months_with_claims
    type: BIGINT
    description: Number of months with adjudicated claims for the payer.
    definition: COUNT(DISTINCT source.adjudication_month) per payer.
    requirements:
      - R3
    tests: []
  - name: total_adjudicated_claim_count
    type: BIGINT
    description: Sum of adjudicated claim counts across all months for the payer.
    definition: SUM(source.adjudicated_claim_count) per payer.
    requirements:
      - R2
    tests: []
  - name: total_paid_claim_count
    type: BIGINT
    description: Sum of paid claim counts across all months for the payer.
    definition: SUM(source.paid_claim_count) per payer.
    requirements:
      - R2
    tests: []
  - name: total_paid_amount
    type: DECIMAL(18,2)
    description: Sum of paid amounts across all months for the payer, rounded to cents.
    definition: ROUND(SUM(source.paid_amount), 2) per payer.
    requirements:
      - R2
    tests: []
tests:
  - name: total_adjudicated_match
    requirement: R2
    description: Aggregated total_adjudicated_claim_count equals the sum of adjudicated_claim_count in the source table.
    sql: SELECT expected, actual FROM (SELECT (SELECT SUM(adjudicated_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected, (SELECT SUM(total_adjudicated_claim_count) FROM mart_payer_scorecard) AS actual) WHERE expected <> actual
  - name: total_paid_claim_match
    requirement: R2
    description: Aggregated total_paid_claim_count equals the sum of paid_claim_count in the source table.
    sql: SELECT expected, actual FROM (SELECT (SELECT SUM(paid_claim_count) FROM workspace.dental_claims.mart_payer_adjudication_monthly) AS expected, (SELECT SUM(total_paid_claim_count) FROM mart_payer_scorecard) AS actual) WHERE expected <> actual
  - name: total_paid_amount_match
    requirement: R2
    description: Aggregated total_paid_amount (rounded to cents) equals the sum of paid_amount in the source table, rounded to cents.
    sql: SELECT expected, actual FROM (SELECT ROUND((SELECT SUM(paid_amount) FROM workspace.dental_claims.mart_payer_adjudication_monthly), 2) AS expected, ROUND((SELECT SUM(total_paid_amount) FROM mart_payer_scorecard), 2) AS actual) WHERE expected <> actual
  - name: months_with_claims_correct
    requirement: R3
    description: months_with_claims equals the distinct count of adjudication_month per payer in the source table.
    sql: SELECT payer_organization_id, expected, actual FROM (SELECT payer_organization_id, COUNT(DISTINCT adjudication_month) AS expected FROM workspace.dental_claims.mart_payer_adjudication_monthly GROUP BY payer_organization_id) src JOIN (SELECT payer_organization_id, months_with_claims AS actual FROM mart_payer_scorecard) sc USING (payer_organization_id) WHERE expected <> actual
```

## Verification plan

Each requirement is covered by at least one test: R1 by primary‑key uniqueness and not‑null tests, R2 by three aggregation‑equality tests, and R3 by the months_with_claims correctness test and non‑null payer_name test.

## Maintenance plan

Run the model daily (or as needed) to keep the scorecard up‑to‑date with new monthly data. Monitor test failures; if any aggregation test fails, investigate source data or model logic. Update column definitions if source schema changes.

## Open decisions

None.

## Task plan

- Add the tests listed above to tests/models/mart_payer_scorecard.sql.
- Ensure the model file pipelines/mart_payer_scorecard.sql defines the primary key and uses the correct source table.
- Deploy and validate in a dev schema before promoting to prod.
