# PRD for GR-27: E2E new dashboard 2026-12-20T23-05-14

## Business case

The revenue cycle lead wants one small dashboard that shows, for the payers they choose, how many claims were sent and how often they were rejected, month by month. The numbers already exist in the metric view `claims_trend_metrics`.

## Users and decisions

- Decision-maker: the revenue cycle lead decides which payers to work with first.
- Analyst: follows the trend after each change in a payer's rules.
- Engineer: the data team owns the dashboard.

## Metric definition

Claims are `claim_count` and the rejection rate is `initial_rejection_rate` from `claims_trend_metrics`, by `service_month` and `payer_name`.

## Requirements

### R1. A payer rejection overview over the metric view

Accepted when: a new dashboard reads `claims_trend_metrics` by name, has a counter of claims, a line chart of the initial rejection rate by service month and a multi-select filter on payer, and every widget runs and returns rows.

## Out of scope

- Changes to the metric view or to other dashboards.

## Questions settled

- One page is enough.
