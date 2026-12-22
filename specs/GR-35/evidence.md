# Evidence for GR-35: E2E M5 payer scorecard 2026-12-22T15-02-37

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-22 15:11 UTC, for the branch `grain/gr-35`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 8 of 8 passed; 3 of 3 signed-off requirements have at least one test.
- **Data diff:** mart_payer_scorecard: no difference from main's version (64 rows on both sides).
- **Requirements:** R1, R2, R3, as signed off by briangillet on 2026-12-22 15:03 UTC.

## Requirements and their tests

8 of 8 tests passed in `workspace.grain_dev_gr_35` (2026-12-22 15:10 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** One row per payer organization, built on mart_payer_adjudication_monthly | `mart_payer_scorecard__primary_key`<br>`mart_payer_scorecard__payer_organization_id__not_null`<br>`mart_payer_scorecard__payer_organization_id__unique` | 3 of 3 passed |
| **R2** Totals match the monthly mart | `mart_payer_scorecard__total_adjudicated_match`<br>`mart_payer_scorecard__total_paid_claim_match`<br>`mart_payer_scorecard__total_paid_amount_match` | 3 of 3 passed |
| **R3** Each row names its payer and counts its months | `mart_payer_scorecard__payer_name__not_null`<br>`mart_payer_scorecard__months_with_claims_correct` | 2 of 2 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `mart_payer_scorecard__primary_key` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id identify one row (one row per payer organization) |
| `mart_payer_scorecard__payer_organization_id__not_null` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is never null |
| `mart_payer_scorecard__payer_organization_id__unique` | R1 | `mart_payer_scorecard` | Passed | payer_organization_id is unique |
| `mart_payer_scorecard__payer_name__not_null` | R3 | `mart_payer_scorecard` | Passed | payer_name is never null |
| `mart_payer_scorecard__total_adjudicated_match` | R2 | `mart_payer_scorecard` | Passed | Aggregated total_adjudicated_claim_count equals the sum of adjudicated_claim_count in the source table. |
| `mart_payer_scorecard__total_paid_claim_match` | R2 | `mart_payer_scorecard` | Passed | Aggregated total_paid_claim_count equals the sum of paid_claim_count in the source table. |
| `mart_payer_scorecard__total_paid_amount_match` | R2 | `mart_payer_scorecard` | Passed | Aggregated total_paid_amount (rounded to cents) equals the sum of paid_amount in the source table, rounded to cents. |
| `mart_payer_scorecard__months_with_claims_correct` | R3 | `mart_payer_scorecard` | Passed | months_with_claims equals the distinct count of adjudication_month per payer in the source table. |

</details>

## Data diff

`workspace.grain_dev_gr_35` compared with main's version built at the same time in `workspace.grain_dev_gr_35_base` (2026-12-22 15:11 UTC), matching rows by each model's keys.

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
| build | 79 | grain | 2026-12-22 15:07 UTC | 65 s | Built 1 model (mart_payer_scorecard) in workspace.grain_dev_gr_35 from files committed to grain/gr-35. Risk is still low. |
| test | 80 | grain | 2026-12-22 15:09 UTC | 38 s | All 8 tests passed in workspace.grain_dev_gr_35, and every requirement (R1, R2, R3) has at least one. |
| data-diff | 81 | grain | 2026-12-22 15:10 UTC | 71 s | mart_payer_scorecard: no difference from main's version (64 rows on both sides). |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are separate Verify gates; see them on the issue's Verify tab.
