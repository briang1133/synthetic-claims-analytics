# PRD for GR-24: E2E metric view 2026-12-19T17-34-29

## Business case

The revenue cycle team reads the denial rate in `claims_trend_metrics` as "of the claims a payer has answered, how many did it turn down". Its denominator counts only adjudicated claims (paid, partially paid and denied), so a payer that rejects many claims before adjudication looks better than it is. The team wants rejected claims in the denominator too. Every other measure stays as it is.

## Users and decisions

- Decision-maker: the revenue cycle lead compares payers' denial rates when choosing which payers to work with first.
- Analyst: follows the denial rate by payer and month.
- Engineer: the data team owns the metric view.

## Metric definition

The denial rate is the number of claims whose `fact_claim.claim_status` is `denied`, divided by the number whose status is `paid`, `partially_paid`, `denied` or `rejected`. It is null when that denominator is zero.

## Requirements

### R1. Denial rate counts rejected claims in its denominator

Accepted when: `denial_rate` in `claims_trend_metrics` equals denied claims divided by paid, partially paid, denied and rejected claims, for every payer and in total.

### R2. Every other measure is unchanged

Accepted when: every other measure of `claims_trend_metrics` returns the same value as on main for every payer.

## Out of scope

- New measures or dimensions.
- The pipelines and their tables.

## Questions settled

- Do held claims count? No: a claim held at the clearinghouse has not reached the payer.
