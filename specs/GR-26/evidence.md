# Evidence for GR-26: E2E payer filter 2026-12-20T22-57-33

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-20 22:59 UTC, for the branch `grain/gr-26`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 3 of 3 passed; 1 of 1 signed-off requirements have at least one test.
- **Data diff:** The dashboard claim_rejection_performance has 1 change from main.
- **Requirements:** R1, as signed off by briangillet on 2026-12-20 22:57 UTC.

## Requirements and their tests

3 of 3 tests passed in `workspace.grain_dev_gr_26` (2026-12-20 22:58 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** The Payer Performance page has a payer filter, and the dashboard still works | `claim_rejection_performance.file`<br>`claim_rejection_performance.Payer`<br>`claim_rejection_performance.other_widgets` | 3 of 3 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `claim_rejection_performance.file` | R1 | `claim_rejection_performance` | Passed | Passes Grain's checks and makes every change the spec lists. |
| `claim_rejection_performance.Payer` | R1 | `claim_rejection_performance` | Passed | Payer runs and returns rows. |
| `claim_rejection_performance.other_widgets` | R1 | `claim_rejection_performance` | Passed | The 28 widgets the spec does not change run and return rows. |

</details>

## Data diff

Each dashboard file on `grain/gr-26` compared with main's (2026-12-20 22:59 UTC). Dashboards have no rows of their own; their queries are tested above.

### Dashboard `claim_rejection_performance`

The dashboard claim_rejection_performance has 1 change from main.

Changes from main:

- Added multi-select filter “Payer” on payer_name on page “Payer Performance”

## Run details

| Agent | Run | Asked by | Started | Took | Result |
|---|---|---|---|---|---|
| build | 54 | briangillet | 2026-12-20 22:57 UTC | 30 s | Built 1 dashboard (claim_rejection_performance) in workspace.grain_dev_gr_26 from files committed to grain/gr-26. |
| test | 55 | briangillet | 2026-12-20 22:58 UTC | 43 s | All 3 tests passed in workspace.grain_dev_gr_26, and every requirement (R1) has at least one. |
| data-diff | 56 | briangillet | 2026-12-20 22:59 UTC | 16 s | The dashboard claim_rejection_performance has 1 change from main. |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are later Verify gates (M2 and M5).
