# PRD for GR-33: E2E M5 payer scorecard 2026-12-22T14-46-29

## Business case

The revenue cycle lead compares payers once a quarter and today adds up the monthly adjudication mart by hand. They want one row per payer with its totals, built on `mart_payer_adjudication_monthly`, so the numbers match the monthly view exactly.

## Users and decisions

- Decision-maker: the revenue cycle lead decides which payers to raise in quarterly meetings.
- Analyst: answers questions about one payer's totals.
- Engineer: the data team owns the model.

## Metric definition

From `mart_payer_adjudication_monthly`, by `payer_organization_id`: the payer's name, the number of months with adjudicated claims, the total `adjudicated_claim_count`, the total `paid_claim_count` and the total `paid_amount`.

## Requirements

### R1. One row per payer organization, built on mart_payer_adjudication_monthly

Accepted when: `payer_organization_id` is unique and not null, every payer in `mart_payer_adjudication_monthly` has a row, and the model reads `mart_payer_adjudication_monthly`, not the source tables.

### R2. Totals match the monthly mart

Accepted when: the sum of `adjudicated_claim_count`, of `paid_claim_count` and of `paid_amount` over all rows equals the same sum over `mart_payer_adjudication_monthly`, to the cent.

### R3. Each row names its payer and counts its months

Accepted when: `payer_name` is not null, and `months_with_claims` is the number of rows the payer has in `mart_payer_adjudication_monthly`.

## Out of scope

- Medians and percentiles: they do not add up across months.
- Dashboards.

## Questions settled

- All months the mart holds, no date filter.
