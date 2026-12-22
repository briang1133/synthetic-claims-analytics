# Evidence for GR-33: E2E M5 payer scorecard 2026-12-22T14-46-29

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-22 14:56 UTC, for the branch `grain/gr-33`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 13 of 13 passed; 3 of 3 signed-off requirements have at least one test.
- **Data diff:** mart_payer_scorecard: no difference from main's version (64 rows on both sides).
- **Requirements:** R1, R2, R3, as signed off by briangillet on 2026-12-22 14:47 UTC.

## Requirements and their tests

13 of 13 tests passed in `workspace.grain_dev_gr_33` (2026-12-22 14:54 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** One row per payer organization, built on mart_payer_adjudication_monthly | `mart_payer_scorecard__primary_key`<br>`mart_payer_scorecard__payer_organization_id__not_null`<br>`mart_payer_scorecard__payer_organization_id__unique`<br>`mart_payer_scorecard__test_r1_unique_payer` | 4 of 4 passed |
| **R2** Totals match the monthly mart | `mart_payer_scorecard__total_adjudicated_claim_count__range`<br>`mart_payer_scorecard__total_paid_claim_count__range`<br>`mart_payer_scorecard__total_paid_amount__range`<br>`mart_payer_scorecard__test_r2_adjudicated_sum`<br>`mart_payer_scorecard__test_r2_paid_claim_sum`<br>`mart_payer_scorecard__test_r2_paid_amount_sum` | 6 of 6 passed |
| **R3** Each row names its payer and counts its months | `mart_payer_scorecard__payer_name__not_null`<br>`mart_payer_scorecard__months_with_claims__range`<br>`mart_payer_scorecard__test_r3_months_with_claims` | 3 of 3 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `mart_payer_scorecard__primary_key` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id identify one row (one row per payer organization) |
| `mart_payer_scorecard__payer_organization_id__not_null` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is never null |
| `mart_payer_scorecard__payer_organization_id__unique` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is unique |
| `mart_payer_scorecard__payer_name__not_null` | R3 | `mart_payer_scorecard` | Passed | payer_name is never null |
| `mart_payer_scorecard__months_with_claims__range` | R3 | `mart_payer_scorecard` | Passed | months_with_claims is at least 0 and at most 1000 |
| `mart_payer_scorecard__total_adjudicated_claim_count__range` | R2 | `mart_payer_scorecard` | Passed | total_adjudicated_claim_count is at least 0 and at most 100000000 |
| `mart_payer_scorecard__total_paid_claim_count__range` | R2 | `mart_payer_scorecard` | Passed | total_paid_claim_count is at least 0 and at most 100000000 |
| `mart_payer_scorecard__total_paid_amount__range` | R2 | `mart_payer_scorecard` | Passed | total_paid_amount is at least 0 and at most 1000000000 |
| `mart_payer_scorecard__test_r1_unique_payer` | R1 | `mart_payer_scorecard` | Passed | Ensures payer_organization_id is unique and not null (primary key test). |
| `mart_payer_scorecard__test_r2_adjudicated_sum` | R2 | `mart_payer_scorecard` | Passed | Total adjudicated_claim_count in the scorecard equals the sum in the monthly mart (to the cent). |
| `mart_payer_scorecard__test_r2_paid_claim_sum` | R2 | `mart_payer_scorecard` | Passed | Total paid_claim_count in the scorecard equals the sum in the monthly mart. |
| `mart_payer_scorecard__test_r2_paid_amount_sum` | R2 | `mart_payer_scorecard` | Passed | Total paid_amount in the scorecard equals the sum in the monthly mart (rounded to cents). |
| `mart_payer_scorecard__test_r3_months_with_claims` | R3 | `mart_payer_scorecard` | Passed | months_with_claims equals the number of rows the payer has in the monthly mart. |

</details>

## Data diff

`workspace.grain_dev_gr_33` compared with main's version built at the same time in `workspace.grain_dev_gr_33_base` (2026-12-22 14:56 UTC), matching rows by each model's keys.

### `mart_payer_scorecard`

mart_payer_scorecard: no difference from main's version (64 rows on both sides).

| Rows on main | Rows in the issue | Added | Removed | Changed | Key unique |
|---|---|---|---|---|---|
| 64 | 64 | 0 | 0 | 0 | Yes (`payer_organization_id`) |

| Column | Rows changed | Total on main | Total in the issue | Change |
|---|---|---|---|---|
| `payer_name` | 0 | — | — | — |

## Run details

| Agent | Run | Asked by | Started | Took | Result |
|---|---|---|---|---|---|
| build | 73 | grain | 2026-12-22 14:52 UTC | 82 s | Built 1 model (mart_payer_scorecard) in workspace.grain_dev_gr_33 from files committed to grain/gr-33. Risk is still low. |
| test | 74 | grain | 2026-12-22 14:54 UTC | 42 s | All 13 tests passed in workspace.grain_dev_gr_33, and every requirement (R1, R2, R3) has at least one. |
| data-diff | 75 | grain | 2026-12-22 14:55 UTC | 71 s | mart_payer_scorecard: no difference from main's version (64 rows on both sides). |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are separate Verify gates; see them on the issue's Verify tab.
