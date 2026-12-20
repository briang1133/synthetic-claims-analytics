# Evidence for GR-27: E2E new dashboard 2026-12-20T23-05-14

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-20 23:06 UTC, for the branch `grain/gr-27`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 4 of 4 passed; 1 of 1 signed-off requirements have at least one test.
- **Data diff:** The dashboard payer_rejection_overview is new, with 5 parts.
- **Requirements:** R1, as signed off by briangillet on 2026-12-20 23:05 UTC.

## Requirements and their tests

4 of 4 tests passed in `workspace.grain_dev_gr_27` (2026-12-20 23:06 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** A payer rejection overview over the metric view | `payer_rejection_overview.file`<br>`payer_rejection_overview.Claims`<br>`payer_rejection_overview.Initial rejection rate by month`<br>`payer_rejection_overview.Payer` | 4 of 4 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `payer_rejection_overview.file` | R1 | `payer_rejection_overview` | Passed | Passes Grain's checks and makes every change the spec lists. |
| `payer_rejection_overview.Claims` | R1 | `payer_rejection_overview` | Passed | Claims runs and returns rows. |
| `payer_rejection_overview.Initial rejection rate by month` | R1 | `payer_rejection_overview` | Passed | Initial rejection rate by month runs and returns rows. |
| `payer_rejection_overview.Payer` | R1 | `payer_rejection_overview` | Passed | Payer runs and returns rows. |

</details>

## Data diff

Each dashboard file on `grain/gr-27` compared with main's (2026-12-20 23:06 UTC). Dashboards have no rows of their own; their queries are tested above.

### Dashboard `payer_rejection_overview`

The dashboard payer_rejection_overview is new, with 5 parts.

What it has:

- Added page “Overview”
- Added counter “Claims” showing claim_count on page “Overview”
- Added line chart “Initial rejection rate by month” showing service_month and initial_rejection_rate on page “Overview”
- Added multi-select filter “Payer” on payer_name on page “Overview”
- Added dataset “Payer metrics” (metric view claims_trend_metrics)

## Run details

| Agent | Run | Asked by | Started | Took | Result |
|---|---|---|---|---|---|
| build | 58 | briangillet | 2026-12-20 23:05 UTC | 29 s | Built 1 dashboard (payer_rejection_overview) in workspace.grain_dev_gr_27 from files committed to grain/gr-27. |
| test | 59 | briangillet | 2026-12-20 23:05 UTC | 18 s | All 4 tests passed in workspace.grain_dev_gr_27, and every requirement (R1) has at least one. |
| data-diff | 60 | briangillet | 2026-12-20 23:06 UTC | 16 s | The dashboard payer_rejection_overview is new, with 5 parts. |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are later Verify gates (M2 and M5).
