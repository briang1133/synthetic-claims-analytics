# TRD for GR-27: E2E new dashboard 2026-12-20T23-05-14

## Summary

A new dashboard payer_rejection_overview over claims_trend_metrics. [R1]

## Acceptance criteria

- R1. A payer rejection overview over the metric view
  Accepted when: a new dashboard reads `claims_trend_metrics` by name, has a counter of claims, a line chart of the initial rejection rate by service month and a multi-select filter on payer, and every widget runs and returns rows.

## Proposed changes

Add the dashboard file. [R1]

### Dashboard `payer_rejection_overview`

```yaml grain-dashboard
name: payer_rejection_overview
title: Payer rejection overview
description: Claims and the initial rejection rate by month, for the payers chosen, from claims_trend_metrics.
datasets:
  - name: payer_metrics
    change: add
    label: Payer metrics
    metric_view: claims_trend_metrics
    description: claims_trend_metrics, by name, so the environment picks the schema.
widgets:
  - page: Overview
    title: Claims
    change: add
    type: counter
    dataset: payer_metrics
    fields:
      - claim_count
    description: ""
    requirements:
      - R1
  - page: Overview
    title: Initial rejection rate by month
    change: add
    type: line
    dataset: payer_metrics
    fields:
      - service_month
      - initial_rejection_rate
    description: ""
    requirements:
      - R1
  - page: Overview
    title: Payer
    change: add
    type: filter-multi-select
    dataset: payer_metrics
    fields:
      - payer_name
    description: ""
    requirements:
      - R1
```

## Verification plan

Every dataset and widget query runs in the dev schema; the change list names the filter. [R1]

## Maintenance plan

The data team owns it. Roll back by reverting the pull request.

## Open decisions

None.

## Task plan

- The build agent writes the dashboard; the test agent and the data diff check it.
