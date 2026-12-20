# PRD for GR-26: E2E payer filter 2026-12-20T22-57-33

## Business case

The revenue cycle team uses the Payer Performance page of the claim rejection dashboard to talk to one payer at a time. Today every chart on the page shows all payers together, so they export to a spreadsheet to look at one. They want to pick payers on the page itself.

## Users and decisions

- Decision-maker: the revenue cycle lead prepares for each payer meeting from this page.
- Analyst: answers questions about one payer's rejections and denials.
- Engineer: the data team owns the dashboard.

## Metric definition

No new metric. The page keeps its measures; the filter narrows them to the chosen payers by `payer_name`.

## Requirements

### R1. The Payer Performance page has a payer filter, and the dashboard still works

Accepted when: the Payer Performance page has a multi-select filter titled "Payer" on `payer_name` from the dashboard's metric view dataset, and every widget on the dashboard runs and returns rows.

## Out of scope

- Other pages and filters.
- Changes to the metric view.

## Questions settled

- One filter for the page, not one per chart.
