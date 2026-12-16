# TRD for GR-19: E2E data diff 2026-12-16T00-59-52

## Summary

Change paid_claim_count in mart_payer_adjudication_monthly to count partially paid claims as paid. [R4]

## Acceptance criteria

- R1. One row per payer organization and adjudication month
  Accepted when: no two rows share a payer organization and month, and the number of rows equals the number of distinct payer and month pairs among adjudicated claims in `fact_claim`.
- R2. Only adjudicated claims are counted: paid, partially paid and denied
  Accepted when: the total adjudicated claim count across all rows equals the count of `fact_claim` rows with a `final_adjudication_date`, and pending, rejected and held claims never appear.
- R3. Median and 90th percentile days to adjudication for each payer and month
  Accepted when: neither is ever negative or null, and the 90th percentile is never below the median.
- R4. Paid claim count and paid amount for each payer and month
  Accepted when: the paid amount summed over all rows equals the sum of `fact_claim.paid_amount` for adjudicated claims, and a paid claim is one with status `paid` or `partially_paid`.
- R5. Each row names its payer
  Accepted when: every row carries the payer's `organization_name` from `dim_organization`, and no row has a missing name.

## Proposed changes

Change the query of pipelines/mart_payer_adjudication_monthly.sql; every other column stays as it is. [R4]

### Model `mart_payer_adjudication_monthly`

```yaml grain-model
name: mart_payer_adjudication_monthly
description: How quickly each payer adjudicates claims, and how much it pays, by month of final adjudication.
layer: mart
materialization: materialized_view
grain: one row per payer organization and adjudication month
schedule: daily, after the claims load
owner: data team
sensitivity: internal
tags:
  - payer
  - timeliness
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
    description: The payer, as dim_organization.organization_id.
    definition: fact_claim.payer_organization_id
    requirements:
      - R1
    tests:
      - type: relationship
        requirement: R5
        to: workspace.dental_claims.dim_organization
        column: organization_id
  - name: payer_name
    type: STRING
    description: The payer's name.
    definition: dim_organization.organization_name for the payer
    requirements:
      - R5
    tests:
      - type: not_null
        requirement: R5
  - name: adjudication_month
    type: DATE
    description: First day of the month of the claim's final adjudication.
    definition: date_trunc('MONTH', final_adjudication_date)
    requirements:
      - R1
    tests: []
  - name: adjudicated_claim_count
    type: BIGINT
    description: Claims adjudicated in the month (paid, partially paid or denied).
    definition: count of claims with a final_adjudication_date
    requirements:
      - R2
    tests:
      - type: range
        requirement: R2
        min: 1
  - name: median_days_to_adjudication
    type: DOUBLE
    description: Median calendar days from payer submission to 835 remittance.
    definition: percentile(days_to_adjudication, 0.5)
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
      - type: range
        requirement: R3
        min: 0
  - name: p90_days_to_adjudication
    type: DOUBLE
    description: 90th percentile calendar days from payer submission to 835 remittance.
    definition: percentile(days_to_adjudication, 0.9)
    requirements:
      - R3
    tests:
      - type: not_null
        requirement: R3
  - name: paid_claim_count
    type: BIGINT
    description: Claims with status paid or partially paid.
    definition: count of claims with claim_status in ('paid', 'partially_paid')
    requirements:
      - R4
    tests: []
  - name: paid_amount
    type: DECIMAL(18,2)
    description: Total paid amount of the month's adjudicated claims.
    definition: sum(fact_claim.paid_amount)
    requirements:
      - R4
    tests: []
tests:
  - name: row_count_matches_fact_claim
    requirement: R1
    description: As many rows as distinct payer and month pairs among adjudicated claims in fact_claim.
    sql: |
      SELECT expected, actual FROM (
        SELECT
          (SELECT COUNT(DISTINCT payer_organization_id, date_trunc('MONTH', final_adjudication_date))
             FROM workspace.dental_claims.fact_claim WHERE final_adjudication_date IS NOT NULL) AS expected,
          (SELECT COUNT(*) FROM mart_payer_adjudication_monthly) AS actual
      ) WHERE expected <> actual
  - name: only_adjudicated_claims
    requirement: R2
    description: Total adjudicated claims equal the fact_claim rows with a final adjudication date.
    sql: |
      SELECT expected, actual FROM (
        SELECT
          (SELECT COUNT(*) FROM workspace.dental_claims.fact_claim WHERE final_adjudication_date IS NOT NULL) AS expected,
          (SELECT SUM(adjudicated_claim_count) FROM mart_payer_adjudication_monthly) AS actual
      ) WHERE expected <> actual
  - name: p90_not_below_median
    requirement: R3
    description: The 90th percentile is never below the median.
    sql: SELECT * FROM mart_payer_adjudication_monthly WHERE p90_days_to_adjudication < median_days_to_adjudication
  - name: paid_amount_reconciles
    requirement: R4
    description: Paid amount over all rows equals fact_claim.paid_amount summed over adjudicated claims, to the cent (fact_claim.paid_amount is a DOUBLE in the warehouse).
    sql: |
      SELECT expected, actual FROM (
        SELECT
          (SELECT ROUND(SUM(paid_amount), 2) FROM workspace.dental_claims.fact_claim WHERE final_adjudication_date IS NOT NULL) AS expected,
          (SELECT ROUND(SUM(paid_amount), 2) FROM mart_payer_adjudication_monthly) AS actual
      ) WHERE expected <> actual
```

## Verification plan

The existing tests still pass, and the data diff shows only paid_claim_count changing. [R1, R2, R3, R4, R5]

## Maintenance plan

The data team owns it. Roll back by reverting the pull request.

## Open decisions

None.

## Task plan

- The build agent changes the query; the test agent and the data diff check it.
