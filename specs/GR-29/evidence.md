# Evidence for GR-29: E2E M5 payer scorecard 2026-12-21T12-43-07

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-21 12:51 UTC, for the branch `grain/gr-29`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 7 of 7 passed; 3 of 3 signed-off requirements have at least one test.
- **Data diff:** mart_payer_scorecard is new: 64 rows, nothing on main to compare with.
- **Requirements:** R1, R2, R3, as signed off by briangillet on 2026-12-21 12:44 UTC.

## Requirements and their tests

7 of 7 tests passed in `workspace.grain_dev_gr_29` (2026-12-21 12:50 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** One row per payer organization, built on mart_payer_adjudication_monthly | `mart_payer_scorecard__primary_key`<br>`mart_payer_scorecard__payer_organization_id__not_null`<br>`mart_payer_scorecard__payer_organization_id__unique` | 3 of 3 passed |
| **R2** Totals match the monthly mart | `mart_payer_scorecard__total_adjudicated_claim_count_matches_source`<br>`mart_payer_scorecard__total_paid_claim_count_matches_source`<br>`mart_payer_scorecard__total_paid_amount_matches_source_to_cent` | 3 of 3 passed |
| **R3** Each row names its payer and counts its months | `mart_payer_scorecard__payer_name__not_null` | 1 of 1 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `mart_payer_scorecard__primary_key` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id identify one row (one row per payer organization) |
| `mart_payer_scorecard__payer_organization_id__not_null` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is never null |
| `mart_payer_scorecard__payer_organization_id__unique` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is unique |
| `mart_payer_scorecard__payer_name__not_null` | R3 | `mart_payer_scorecard` | Passed | payer_name is never null |
| `mart_payer_scorecard__total_adjudicated_claim_count_matches_source` | R2 | `mart_payer_scorecard` | Passed | Sum of total_adjudicated_claim_count equals sum of adjudicated_claim_count in monthly mart. |
| `mart_payer_scorecard__total_paid_claim_count_matches_source` | R2 | `mart_payer_scorecard` | Passed | Sum of total_paid_claim_count equals sum of paid_claim_count in monthly mart. |
| `mart_payer_scorecard__total_paid_amount_matches_source_to_cent` | R2 | `mart_payer_scorecard` | Passed | Sum of total_paid_amount matches sum of paid_amount in monthly mart to the cent. |

</details>

## Data diff

`workspace.grain_dev_gr_29` compared with main's version built at the same time in `workspace.grain_dev_gr_29_base` (2026-12-21 12:51 UTC), matching rows by each model's keys.

### `mart_payer_scorecard`

mart_payer_scorecard is new: 64 rows, nothing on main to compare with.

| Column | Rows changed | Total on main | Total in the issue | Change |
|---|---|---|---|---|
| `months_with_claims` | new column | — | 1,850 | — |
| `total_adjudicated_claim_count` | new column | — | 83,449 | — |
| `total_paid_claim_count` | new column | — | 66,562 | — |
| `total_paid_amount` | new column | — | 26,575,675.45 | — |

## Run details

| Agent | Run | Asked by | Started | Took | Result |
|---|---|---|---|---|---|
| build | 67 | grain | 2026-12-21 12:47 UTC | 68 s | Built 1 model (mart_payer_scorecard) in workspace.grain_dev_gr_29 from files committed to grain/gr-29. Listed them in resources/grain_models.pipeline.yml for the prod deploy. Risk is still low. |
| test | 68 | grain | 2026-12-21 12:49 UTC | 38 s | All 7 tests passed in workspace.grain_dev_gr_29, and every requirement (R1, R2, R3) has at least one. |
| data-diff | 69 | grain | 2026-12-21 12:50 UTC | 34 s | mart_payer_scorecard is new: 64 rows, nothing on main to compare with. |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are later Verify gates (M2 and M5).
