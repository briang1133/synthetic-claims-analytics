# Evidence for GR-25: E2E metric view 2026-12-19T17-53-43

Written by Grain from the issue's latest build, tests and data diff, the last of which finished 2026-12-19 17:56 UTC, for the branch `grain/gr-25`. Every number here was measured by an agent; none was written by a model.

## Summary

- **Tests:** 27 of 27 passed; 2 of 2 signed-off requirements have at least one test.
- **Data diff:** claims_trend_metrics: denial_rate changed in 264 of 1888 groups (by payer_name, service_month).
- **Requirements:** R1, R2, as signed off by briangillet on 2026-12-19 17:53 UTC.

## Requirements and their tests

27 of 27 tests passed in `workspace.grain_dev_gr_25` (2026-12-19 17:55 UTC). Each test is a query that returns the rows that break it; it passes when it returns none.

| Requirement | Tests | Result |
|---|---|---|
| **R1** Denial rate counts rejected claims in its denominator | `claims_trend_metrics.denial_rate` | 1 of 1 passed |
| **R2** Every other measure is unchanged | `claims_trend_metrics.claim_count`<br>`claims_trend_metrics.adjudicated_claim_count`<br>`claims_trend_metrics.initial_rejection_count`<br>`claims_trend_metrics.initial_rejection_rate`<br>`claims_trend_metrics.denial_count`<br>`claims_trend_metrics.combined_adverse_claim_count`<br>`claims_trend_metrics.combined_adverse_claim_rate`<br>`claims_trend_metrics.resubmission_rate`<br>`claims_trend_metrics.clean_submission_rate`<br>`claims_trend_metrics.average_days_to_adjudication`<br>`claims_trend_metrics.average_days_service_to_received`<br>`claims_trend_metrics.median_days_service_to_received`<br>`claims_trend_metrics.average_days_received_to_payer_submission`<br>`claims_trend_metrics.average_days_service_to_payer_submission`<br>`claims_trend_metrics.payment_count`<br>`claims_trend_metrics.average_days_payer_submission_to_payment`<br>`claims_trend_metrics.average_days_service_to_payment`<br>`claims_trend_metrics.median_days_service_to_payment`<br>`claims_trend_metrics.clearinghouse_hold_count`<br>`claims_trend_metrics.clearinghouse_hold_rate`<br>`claims_trend_metrics.auto_release_count`<br>`claims_trend_metrics.auto_release_rate`<br>`claims_trend_metrics.held_at_clearinghouse_count`<br>`claims_trend_metrics.total_billed_amount`<br>`claims_trend_metrics.total_allowed_amount`<br>`claims_trend_metrics.total_paid_amount` | 26 of 26 passed |

<details><summary>Every test</summary>

| Test | Requirement | Model | Result | What it checks |
|---|---|---|---|---|
| `claims_trend_metrics.claim_count` | R2 | `claims_trend_metrics` | Passed | claim_count returns 85827 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.adjudicated_claim_count` | R2 | `claims_trend_metrics` | Passed | adjudicated_claim_count returns 83309 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.initial_rejection_count` | R2 | `claims_trend_metrics` | Passed | initial_rejection_count returns 3131 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.initial_rejection_rate` | R2 | `claims_trend_metrics` | Passed | initial_rejection_rate returns 0.03648036165775339 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.denial_count` | R2 | `claims_trend_metrics` | Passed | denial_count returns 6672 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.denial_rate` | R1 | `claims_trend_metrics` | Passed | denial_rate returns 0.07962478966023415 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.combined_adverse_claim_count` | R2 | `claims_trend_metrics` | Passed | combined_adverse_claim_count returns 9567 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.combined_adverse_claim_rate` | R2 | `claims_trend_metrics` | Passed | combined_adverse_claim_rate returns 0.11146841902897689 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.resubmission_rate` | R2 | `claims_trend_metrics` | Passed | resubmission_rate returns 0.030712945809593717 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.clean_submission_rate` | R2 | `claims_trend_metrics` | Passed | clean_submission_rate returns 0.9622263390308411 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_to_adjudication` | R2 | `claims_trend_metrics` | Passed | average_days_to_adjudication returns 25.95911606189007 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_service_to_received` | R2 | `claims_trend_metrics` | Passed | average_days_service_to_received returns 5.727941090798932 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.median_days_service_to_received` | R2 | `claims_trend_metrics` | Passed | median_days_service_to_received returns 4.0 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_received_to_payer_submission` | R2 | `claims_trend_metrics` | Passed | average_days_received_to_payer_submission returns 1.3232068691959493 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_service_to_payer_submission` | R2 | `claims_trend_metrics` | Passed | average_days_service_to_payer_submission returns 7.05063232068692 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.payment_count` | R2 | `claims_trend_metrics` | Passed | payment_count returns 76637 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_payer_submission_to_payment` | R2 | `claims_trend_metrics` | Passed | average_days_payer_submission_to_payment returns 25.97631692263528 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.average_days_service_to_payment` | R2 | `claims_trend_metrics` | Passed | average_days_service_to_payment returns 32.981301460130226 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.median_days_service_to_payment` | R2 | `claims_trend_metrics` | Passed | median_days_service_to_payment returns 32.0 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.clearinghouse_hold_count` | R2 | `claims_trend_metrics` | Passed | clearinghouse_hold_count returns 10224 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.clearinghouse_hold_rate` | R2 | `claims_trend_metrics` | Passed | clearinghouse_hold_rate returns 0.11912335279107973 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.auto_release_count` | R2 | `claims_trend_metrics` | Passed | auto_release_count returns 2931 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.auto_release_rate` | R2 | `claims_trend_metrics` | Passed | auto_release_rate returns 0.2898249777514091 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.held_at_clearinghouse_count` | R2 | `claims_trend_metrics` | Passed | held_at_clearinghouse_count returns 111 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.total_billed_amount` | R2 | `claims_trend_metrics` | Passed | total_billed_amount returns 3.891735976999945E7 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.total_allowed_amount` | R2 | `claims_trend_metrics` | Passed | total_allowed_amount returns 2.743887090000027E7 and matches plain SQL over the source by payer_name, service_month (1888 groups). |
| `claims_trend_metrics.total_paid_amount` | R2 | `claims_trend_metrics` | Passed | total_paid_amount returns 2.653251113000021E7 and matches plain SQL over the source by payer_name, service_month (1888 groups). |

</details>

## Data diff

`workspace.grain_dev_gr_25` compared with main's version built at the same time in `workspace.grain_dev_gr_25_base` (2026-12-19 17:56 UTC), comparing each metric view measure by the dimensions the TRD names.

### Metric view `claims_trend_metrics`

claims_trend_metrics: denial_rate changed in 264 of 1888 groups (by payer_name, service_month).

Grouped by `payer_name`, `service_month`.

| Measure | Total on main | Total in the issue | Change | Groups changed |
|---|---|---|---|---|
| `claim_count` | 85,827 | 85,827 | none | 0 of 1,888 |
| `adjudicated_claim_count` | 83,309 | 83,309 | none | 0 of 1,888 |
| `initial_rejection_count` | 3,131 | 3,131 | none | 0 of 1,888 |
| `initial_rejection_rate` | 0.03648 | 0.03648 | none | 0 of 1,888 |
| `denial_count` | 6,672 | 6,672 | none | 0 of 1,888 |
| `denial_rate` | 0.08009 | 0.07962 | −0.0004626 | 264 of 1,888 |
| `combined_adverse_claim_count` | 9,567 | 9,567 | none | 0 of 1,888 |
| `combined_adverse_claim_rate` | 0.1115 | 0.1115 | none | 0 of 1,888 |
| `resubmission_rate` | 0.03071 | 0.03071 | none | 0 of 1,888 |
| `clean_submission_rate` | 0.9622 | 0.9622 | none | 0 of 1,888 |
| `average_days_to_adjudication` | 25.96 | 25.96 | none | 0 of 1,888 |
| `average_days_service_to_received` | 5.728 | 5.728 | none | 0 of 1,888 |
| `median_days_service_to_received` | 4 | 4 | none | 0 of 1,888 |
| `average_days_received_to_payer_submission` | 1.323 | 1.323 | none | 0 of 1,888 |
| `average_days_service_to_payer_submission` | 7.051 | 7.051 | none | 0 of 1,888 |
| `payment_count` | 76,637 | 76,637 | none | 0 of 1,888 |
| `average_days_payer_submission_to_payment` | 25.98 | 25.98 | none | 0 of 1,888 |
| `average_days_service_to_payment` | 32.98 | 32.98 | none | 0 of 1,888 |
| `median_days_service_to_payment` | 32 | 32 | none | 0 of 1,888 |
| `clearinghouse_hold_count` | 10,224 | 10,224 | none | 0 of 1,888 |
| `clearinghouse_hold_rate` | 0.1191 | 0.1191 | none | 0 of 1,888 |
| `auto_release_count` | 2,931 | 2,931 | none | 0 of 1,888 |
| `auto_release_rate` | 0.2898 | 0.2898 | none | 0 of 1,888 |
| `held_at_clearinghouse_count` | 111 | 111 | none | 0 of 1,888 |
| `total_billed_amount` | 38,917,359.77 | 38,917,359.77 | none | 0 of 1,888 |
| `total_allowed_amount` | 27,438,870.9 | 27,438,870.9 | none | 0 of 1,888 |
| `total_paid_amount` | 26,532,511.13 | 26,532,511.13 | none | 0 of 1,888 |

**`denial_rate` by `payer_name`, `service_month`** (the first 20 of 264 groups that changed):

| `payer_name` | `service_month` | On main | In the issue | Change |
|---|---|---|---|---|
| Aetna Dental | 2023-11-01 | 0.0628 | 0.0625 | −0.0003019 |
| Aetna Dental | 2024-01-01 | 0.06343 | 0.0632 | −0.0002358 |
| Aetna Dental | 2024-04-01 | 0.06333 | 0.06291 | −0.0004194 |
| Aetna Dental | 2024-05-01 | 0.05714 | 0.05696 | −0.0001808 |
| Aetna Dental | 2024-07-01 | 0.04795 | 0.04778 | −0.0001636 |
| Aetna Dental | 2024-08-01 | 0.05899 | 0.0585 | −0.0004929 |
| Aetna Dental | 2024-09-01 | 0.06557 | 0.06536 | −0.0002143 |
| Aetna Dental | 2024-10-01 | 0.0625 | 0.06195 | −0.0005531 |
| Aetna Dental | 2024-11-01 | 0.05605 | 0.05523 | −0.0008146 |
| Aetna Dental | 2025-01-01 | 0.06369 | 0.06349 | −0.0002022 |
| Aetna Dental | 2025-03-01 | 0.05346 | 0.05296 | −0.0004996 |
| Aetna Dental | 2025-04-01 | 0.08523 | 0.08499 | −0.0002414 |
| Aetna Dental | 2025-05-01 | 0.06774 | 0.06688 | −0.000863 |
| Aetna Dental | 2025-06-01 | 0.07122 | 0.07038 | −0.0008354 |
| Aetna Dental | 2025-07-01 | 0.06502 | 0.06462 | −0.0004001 |
| Aetna Dental | 2025-08-01 | 0.06866 | 0.06845 | −0.0002043 |
| Aetna Dental | 2025-09-01 | 0.0578 | 0.05714 | −0.0006606 |
| Aetna Dental | 2025-10-01 | 0.05 | 0.04969 | −0.0003106 |
| Aetna Dental | 2025-11-01 | 0.07289 | 0.07246 | −0.0004225 |
| Aetna Dental | 2025-12-01 | 0.08025 | 0.07975 | −0.0004923 |

## Run details

| Agent | Run | Asked by | Started | Took | Result |
|---|---|---|---|---|---|
| build | 50 | briangillet | 2026-12-19 17:54 UTC | 19 s | Built 1 metric view (claims_trend_metrics) in workspace.grain_dev_gr_25 from files committed to grain/gr-25. |
| test | 51 | briangillet | 2026-12-19 17:55 UTC | 53 s | All 27 tests passed in workspace.grain_dev_gr_25, and every requirement (R1, R2) has at least one. |
| data-diff | 52 | briangillet | 2026-12-19 17:56 UTC | 47 s | claims_trend_metrics: denial_rate changed in 264 of 1888 groups (by payer_name, service_month). |

## Not in this pack yet

Cost and run time, the standards review and the sensitive data scan are later Verify gates (M2 and M5).
