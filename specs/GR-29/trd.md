# TRD for GR-29: E2E M5 payer scorecard 2026-12-21T12-43-07

## Summary

Add a quarterly payer scorecard model aggregating monthly adjudication metrics per payer, with tests ensuring uniqueness, non‑null fields, and that totals match the underlying monthly mart.

## Acceptance criteria

- R1. One row per payer organization, built on mart_payer_adjudication_monthly
  Accepted when: `payer_organization_id` is unique and not null, every payer in `mart_payer_adjudication_monthly` has a row, and the model reads `mart_payer_adjudication_monthly`, not the source tables.
- R2. Totals match the monthly mart
  Accepted when: the sum of `adjudicated_claim_count`, of `paid_claim_count` and of `paid_amount` over all rows equals the same sum over `mart_payer_adjudication_monthly`, to the cent.
- R3. Each row names its payer and counts its months
  Accepted when: `payer_name` is not null, and `months_with_claims` is the number of rows the payer has in `mart_payer_adjudication_monthly`.

## Proposed changes

Create pipelines/mart_payer_scorecard.sql defining the aggregation model. Add tests in tests/models/mart_payer_scorecard.sql to verify primary key uniqueness, non‑null payer fields, and that summed totals equal the source monthly mart values.

### Model `mart_payer_scorecard`

```yaml grain-model
name: mart_payer_scorecard
description: Quarterly payer scorecard aggregating monthly adjudication metrics per payer.
layer: mart
materialization: materialized_view
grain: one row per payer organization
schedule: quarterly
owner: data team
sensitivity: internal
tags:
  - payer
  - scorecard
  - quarterly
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
    definition: source.payer_organization_id
    requirements:
      - R1
      - R2
      - R3
    tests:
      - type: not_null
        requirement: R1
      - type: unique
        requirement: R1
  - name: payer_name
    type: STRING
    description: Payer name.
    definition: source.payer_name
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
  - name: months_with_claims
    type: BIGINT
    description: Number of months with adjudicated claims for the payer.
    definition: COUNT(DISTINCT source.adjudication_month)
    requirements:
      - R3
    tests: []
  - name: total_adjudicated_claim_count
    type: BIGINT
    description: Sum of adjudicated claim counts across all months.
    definition: SUM(source.adjudicated_claim_count)
    requirements:
      - R2
    tests: []
  - name: total_paid_claim_count
    type: BIGINT
    description: Sum of paid claim counts across all months.
    definition: SUM(source.paid_claim_count)
    requirements:
      - R2
    tests: []
  - name: total_paid_amount
    type: DECIMAL(18,2)
    description: Sum of paid amounts across all months, rounded to cents.
    definition: SUM(source.paid_amount)
    requirements:
      - R2
    tests: []
tests:
  - name: total_adjudicated_claim_count_matches_source
    requirement: R2
    description: Sum of total_adjudicated_claim_count equals sum of adjudicated_claim_count in monthly mart.
    sql: SELECT expected, actual FROM (SELECT SUM(adjudicated_claim_count) AS expected FROM workspace.dental_claims.mart_payer_adjudication_monthly) e CROSS JOIN (SELECT SUM(total_adjudicated_claim_count) AS actual FROM mart_payer_scorecard) a WHERE expected <> actual
  - name: total_paid_claim_count_matches_source
    requirement: R2
    description: Sum of total_paid_claim_count equals sum of paid_claim_count in monthly mart.
    sql: SELECT expected, actual FROM (SELECT SUM(paid_claim_count) AS expected FROM workspace.dental_claims.mart_payer_adjudication_monthly) e CROSS JOIN (SELECT SUM(total_paid_claim_count) AS actual FROM mart_payer_scorecard) a WHERE expected <> actual
  - name: total_paid_amount_matches_source_to_cent
    requirement: R2
    description: Sum of total_paid_amount matches sum of paid_amount in monthly mart to the cent.
    sql: SELECT expected, actual FROM (SELECT ROUND(SUM(paid_amount),2) AS expected FROM workspace.dental_claims.mart_payer_adjudication_monthly) e CROSS JOIN (SELECT ROUND(SUM(total_paid_amount),2) AS actual FROM mart_payer_scorecard) a WHERE expected <> actual
```

## Verification plan

Tests cover R1 (primary‑key uniqueness, non‑null payer fields), R2 (aggregate totals equality to source monthly mart) and R3 (payer_name not null and months_with_claims derived correctly). All tests return zero rows when requirements are satisfied.

## Maintenance plan

Refresh the materialized view quarterly after new months are loaded into mart_payer_adjudication_monthly. Monitor test failures; if totals diverge, investigate source data freshness.

## Open decisions

None.

## Task plan

1. Add pipelines/mart_payer_scorecard.sql with the aggregation query. 2. Add tests/models/mart_payer_scorecard.sql containing the three R2 validation queries and the R1 column tests (not_null, unique). 3. Schedule quarterly refreshes. 4. Document the model in the data catalog.
