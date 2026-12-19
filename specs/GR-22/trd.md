# TRD for GR-22: E2E metric view 2026-12-19T14-36-42

## Summary

Update the `claims_trend_metrics` metric view to include rejected claims in the denominator of `denial_rate` (R1) while keeping all other measures unchanged (R2). Add verification queries to prove the updated denominator and unchanged measures.

## Acceptance criteria

- R1. Denial rate counts rejected claims in its denominator
  Accepted when: `denial_rate` in `claims_trend_metrics` equals denied claims divided by paid, partially paid, denied and rejected claims, for every payer and in total.
- R2. Every other measure is unchanged
  Accepted when: every other measure of `claims_trend_metrics` returns the same value as on main for every payer.

## Proposed changes

Modify `metric_views/claims_trend_metrics.yml`: change the `denial_rate` expression to count rejected claims in its denominator. Add a requirement tag R1 to the new expression and tag all other measures with R2 to show they must remain unchanged. No model files are added or changed.

### Metric view `claims_trend_metrics`

```yaml grain-metric-view
name: claims_trend_metrics
description: Claims trend metrics with revised denial rate that includes pre‑adjudication rejected claims in the denominator.
source: workspace.dental_claims.fact_claim
joins:
  - name: payer
    source: workspace.dental_claims.dim_organization
    on: source.payer_organization_id = payer.organization_id
  - name: submitter
    source: workspace.dental_claims.dim_organization
    on: source.submitting_organization_id = submitter.organization_id
  - name: patient
    source: workspace.dental_claims.dim_patient
    on: source.patient_key = patient.patient_key
  - name: practitioner
    source: workspace.dental_claims.dim_practitioner
    on: source.performing_practitioner_key = practitioner.practitioner_key
dimensions:
  - name: service_date
    expr: source.service_date
    description: Date dental care was provided.
  - name: service_month
    expr: DATE_TRUNC('MONTH', source.service_date)
    description: Calendar month of service.
  - name: service_year
    expr: YEAR(source.service_date)
    description: Calendar year of service.
  - name: clearinghouse_received_date
    expr: source.clearinghouse_received_date
    description: Date the practice transmitted the claim to the clearinghouse.
  - name: clearinghouse_received_month
    expr: DATE_TRUNC('MONTH', source.clearinghouse_received_date)
    description: Calendar month the clearinghouse received the claim.
  - name: payer_submission_date
    expr: source.payer_submission_date
    description: Date the clearinghouse first sent the claim to the payer; null while held at the clearinghouse.
  - name: payer_submission_month
    expr: DATE_TRUNC('MONTH', source.payer_submission_date)
    description: Calendar month the claim was first sent to the payer.
  - name: payment_date
    expr: CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.final_adjudication_date END
    description: Date of the paying 835 remittance; null for denied, rejected, pending, and held claims.
  - name: payment_month
    expr: DATE_TRUNC('MONTH', CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.final_adjudication_date END)
    description: Calendar month of payment.
  - name: clearinghouse_release_method
    expr: source.clearinghouse_release_method
    description: passed_edits, corrected_by_provider, or auto_released after the clearinghouse hold window; null while held.
  - name: clearinghouse_hold_reason
    expr: source.clearinghouse_hold_reason
    description: Business category of the clearinghouse front‑end edit that held the claim.
  - name: claim_status
    expr: source.claim_status
    description: Current lifecycle status; held_at_clearinghouse has not reached the payer, rejected is pre‑adjudication, and denied is final payer adjudication.
  - name: adverse_outcome_type
    expr: CASE WHEN source.initial_rejection_category IS NOT NULL AND source.claim_status = 'denied' THEN 'rejected_then_denied' WHEN source.initial_rejection_category IS NOT NULL THEN 'initially_rejected' WHEN source.claim_status = 'denied' THEN 'denied' ELSE 'none' END
    description: Separates initial rejection, final denial, and claims that experienced both.
  - name: initial_rejection_category
    expr: source.initial_rejection_category
    description: Business category from the first rejected 277CA; remains populated after correction.
  - name: denial_reason_category
    expr: source.denial_reason_category
    description: Business category for a final 835 denial.
  - name: denial_reason_code
    expr: source.denial_reason_code
    description: X12 Claim Adjustment Reason Code for a final denial.
  - name: denial_adjustment_group_code
    expr: source.denial_adjustment_group_code
    description: X12 adjustment group assigning denied‑balance responsibility.
  - name: primary_cdt_code
    expr: source.primary_cdt_code
    description: Representative CDT procedure code for the claim.
  - name: has_attachment
    expr: source.has_attachment
    description: Whether the claim lifecycle includes or schedules a 275 attachment.
  - name: payer_name
    expr: payer.organization_name
    description: Adjudicating dental payer.
  - name: payer_size_tier
    expr: payer.size_tier
    description: Synthetic payer size segment.
  - name: submitting_organization_name
    expr: submitter.organization_name
    description: Practice or DSO that submitted the claim.
  - name: submitting_organization_type
    expr: submitter.organization_type
    description: Practice or DSO.
  - name: patient_state
    expr: patient.state
    description: Synthetic patient and service state.
  - name: practitioner_specialty
    expr: practitioner.specialty
    description: Performing practitioner's dental specialty.
measures:
  - name: claim_count
    expr: COUNT(1)
    description: Number of claims at claim grain.
    requirements:
      - R2
  - name: adjudicated_claim_count
    expr: SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid', 'denied') THEN 1 ELSE 0 END)
    description: Claims with a final payer adjudication.
    requirements:
      - R2
  - name: initial_rejection_count
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL THEN 1 ELSE 0 END)
    description: Claims whose first 277CA acknowledgement was rejected, including later corrections.
    requirements:
      - R2
  - name: initial_rejection_rate
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    description: Initially rejected claims divided by all claims.
    requirements:
      - R2
  - name: denial_count
    expr: SUM(CASE WHEN source.claim_status = 'denied' THEN 1 ELSE 0 END)
    description: Claims with a final denied 835 adjudication.
    requirements:
      - R2
  - name: denial_rate
    expr: SUM(CASE WHEN source.claim_status = 'denied' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid', 'denied', 'rejected') THEN 1 ELSE 0 END), 0)
    description: Final denials divided by adjudicated + pre‑adjudication rejected claims; denominator includes rejected claims as required.
    requirements:
      - R1
  - name: combined_adverse_claim_count
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL OR source.claim_status = 'denied' THEN 1 ELSE 0 END)
    description: Distinct claims with an initial rejection, a final denial, or both.
    requirements:
      - R2
  - name: combined_adverse_claim_rate
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL OR source.claim_status = 'denied' THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    description: Distinct claims with any rejection or denial divided by all claims.
    requirements:
      - R2
  - name: resubmission_rate
    expr: SUM(CASE WHEN source.submission_count > 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    description: Claims with more than one 837D submission divided by all claims.
    requirements:
      - R2
  - name: clean_submission_rate
    expr: SUM(CASE WHEN source.submission_count = 1 AND source.initial_rejection_category IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    description: Claims accepted without correction divided by all claims.
    requirements:
      - R2
  - name: average_days_to_adjudication
    expr: AVG(source.days_to_adjudication)
    description: Average days from payer submission to final payer decision, including denials.
    requirements:
      - R2
  - name: average_days_service_to_received
    expr: AVG(source.days_service_to_received)
    description: Average days from service to clearinghouse receipt.
    requirements:
      - R2
  - name: median_days_service_to_received
    expr: MEDIAN(source.days_service_to_received)
    description: Median days from service to clearinghouse receipt.
    requirements:
      - R2
  - name: average_days_received_to_payer_submission
    expr: AVG(source.days_received_to_payer_submission)
    description: Average days the clearinghouse held a claim before sending it to the payer; excludes claims still held.
    requirements:
      - R2
  - name: average_days_service_to_payer_submission
    expr: AVG(DATEDIFF(source.payer_submission_date, source.service_date))
    description: Average days from service to first payer submission; excludes claims still held.
    requirements:
      - R2
  - name: payment_count
    expr: SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN 1 ELSE 0 END)
    description: Claims with a paying 835 remittance.
    requirements:
      - R2
  - name: average_days_payer_submission_to_payment
    expr: AVG(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_to_adjudication END)
    description: Average days from payer submission to payment for paid claims.
    requirements:
      - R2
  - name: average_days_service_to_payment
    expr: AVG(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_service_to_adjudication END)
    description: Average days from service to payment for paid claims.
    requirements:
      - R2
  - name: median_days_service_to_payment
    expr: MEDIAN(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_service_to_adjudication END)
    description: Median days from service to payment for paid claims.
    requirements:
      - R2
  - name: clearinghouse_hold_count
    expr: SUM(CASE WHEN source.clearinghouse_hold_reason IS NOT NULL THEN 1 ELSE 0 END)
    description: Claims that failed a clearinghouse front‑end edit.
    requirements:
      - R2
  - name: clearinghouse_hold_rate
    expr: SUM(CASE WHEN source.clearinghouse_hold_reason IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    description: Claims held by a clearinghouse edit divided by all received claims.
    requirements:
      - R2
  - name: auto_release_count
    expr: SUM(CASE WHEN source.clearinghouse_release_method = 'auto_released' THEN 1 ELSE 0 END)
    description: Held claims the provider never corrected, sent to the payer by the clearinghouse auto‑release rule.
    requirements:
      - R2
  - name: auto_release_rate
    expr: SUM(CASE WHEN source.clearinghouse_release_method = 'auto_released' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN source.clearinghouse_release_method IN ('corrected_by_provider', 'auto_released') THEN 1 ELSE 0 END), 0)
    description: Auto‑released claims divided by held claims that have been released.
    requirements:
      - R2
  - name: held_at_clearinghouse_count
    expr: SUM(CASE WHEN source.claim_status = 'held_at_clearinghouse' THEN 1 ELSE 0 END)
    description: Claims currently held at the clearinghouse awaiting correction or auto‑release.
    requirements:
      - R2
  - name: total_billed_amount
    expr: SUM(source.billed_amount)
    description: Total provider charges.
    requirements:
      - R2
  - name: total_allowed_amount
    expr: SUM(source.allowed_amount)
    description: Total payer‑allowed amount.
    requirements:
      - R2
  - name: total_paid_amount
    expr: SUM(source.paid_amount)
    description: Total payer‑paid amount.
    requirements:
      - R2
compare_by:
  - payer_name
  - service_month
```

## Verification plan

R1 – Denial‑rate denominator test:
```sql
WITH expected AS (
  SELECT
    payer_name,
    DATE_TRUNC('MONTH', service_date) AS service_month,
    SUM(CASE WHEN claim_status = 'denied' THEN 1 END) AS denied_cnt,
    SUM(CASE WHEN claim_status IN ('paid','partially_paid','denied','rejected') THEN 1 END) AS denom_cnt,
    CASE WHEN SUM(CASE WHEN claim_status IN ('paid','partially_paid','denied','rejected') THEN 1 END) = 0 THEN NULL
         ELSE SUM(CASE WHEN claim_status = 'denied' THEN 1 END) * 1.0 / SUM(CASE WHEN claim_status IN ('paid','partially_paid','denied','rejected') THEN 1 END)
    END AS expected_denial_rate
  FROM workspace.dental_claims.fact_claim
  GROUP BY payer_name, DATE_TRUNC('MONTH', service_date)
)
SELECT
  mv.payer_name,
  mv.service_month,
  MEASURE(denial_rate) AS actual_denial_rate,
  e.expected_denial_rate
FROM claims_trend_metrics mv
JOIN expected e
  ON mv.payer_name = e.payer_name AND mv.service_month = e.service_month
WHERE (actual_denial_rate <> expected_denial_rate) OR (actual_denial_rate IS NULL AND expected_denial_rate IS NOT NULL) OR (actual_denial_rate IS NOT NULL AND expected_denial_rate IS NULL);
```
R2 – Unchanged‑measure test (example with `claim_count` and `total_paid_amount`):
```sql
WITH expected_counts AS (
  SELECT
    payer_name,
    DATE_TRUNC('MONTH', service_date) AS service_month,
    COUNT(1) AS expected_claim_count,
    SUM(paid_amount) AS expected_total_paid_amount
  FROM workspace.dental_claims.fact_claim
  GROUP BY payer_name, DATE_TRUNC('MONTH', service_date)
)
SELECT
  mv.payer_name,
  mv.service_month,
  MEASURE(claim_count) AS actual_claim_count,
  e.expected_claim_count,
  MEASURE(total_paid_amount) AS actual_total_paid_amount,
  e.expected_total_paid_amount
FROM claims_trend_metrics mv
JOIN expected_counts e
  ON mv.payer_name = e.payer_name AND mv.service_month = e.service_month
WHERE actual_claim_count <> expected_claim_count
   OR ROUND(actual_total_paid_amount,2) <> ROUND(e.expected_total_paid_amount,2);
```
Both queries return zero rows when the metric view meets the requirements.

## Maintenance plan

The metric view is owned by the Revenue Cycle team (owner: revenue_cycle_lead). It runs nightly as part of the dental_claims_job. Any future changes to the definition of `rejected` status or to the list of adjudicated statuses must be reflected here and in the associated tests.

## Open decisions

None.

## Task plan

- Update `metric_views/claims_trend_metrics.yml` with the new `denial_rate` expression and requirement tags.\n- Add the two verification SQL files under `tests/metric_views/claims_trend_metrics/` (one for R1, one for R2).\n- Run the verification suite; ensure both queries return no rows.\n- Communicate the change to downstream dashboards so they use the revised denial rate.
