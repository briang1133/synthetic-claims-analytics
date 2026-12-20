# TRD for GR-26: E2E payer filter 2026-12-20T22-57-33

## Summary

Add a payer filter to the Payer Performance page of claim_rejection_performance. [R1]

## Acceptance criteria

- R1. The Payer Performance page has a payer filter, and the dashboard still works
  Accepted when: the Payer Performance page has a multi-select filter titled "Payer" on `payer_name` from the dashboard's metric view dataset, and every widget on the dashboard runs and returns rows.

## Proposed changes

Change the dashboard file. [R1]

### Dashboard `claim_rejection_performance`

```yaml grain-dashboard
name: claim_rejection_performance
title: Claim rejection performance
description: Add a payer filter to the Payer Performance page.
datasets: []
widgets:
  - page: Payer Performance
    title: Payer
    change: add
    type: filter-multi-select
    dataset: claims_metrics_filtered
    fields:
      - payer_name
    description: Narrows every chart on the page to the chosen payers.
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
