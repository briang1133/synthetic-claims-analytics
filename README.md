# Dental Claims Lifecycle Synthetic Data Generator

A Python generator for studying dental claims and the EDI transactions that
occur across a claim lifecycle. The dataset is intentionally focused on claims,
organizations, providers, patients, and transaction events. It does not model
clearinghouse contracts, subscriptions, pricing, accounting, or revenue.

## Quick start

```bash
uv sync

uv run python clearinghouse_data_generator.py \
  --scale 0.005 \
  --start-date 2024-01-01 \
  --end-date 2024-01-31 \
  --output-dir ./output/test
```

Or use the Make shortcuts:

```bash
make test
make small
make medium
```

## Controls

| Argument | Default | Description |
|---|---:|---|
| `--start-date` | `2024-01-01` | First service and transaction date |
| `--end-date` | `2025-12-31` | Last generated transaction date |
| `--scale` | `1.0` | Scales submitting organization and vendor counts; retains the full payer catalog |
| `--claim-sampling-rate` | `0.01` | Fraction of estimated claim volume generated at individual-claim grain |
| `--organization-churn-rate` | `0.08` | Share of practices and DSOs that stop submitting during the period |
| `--format` | `csv` | `csv` or `parquet` |
| `--seed` | `42` | Random seed for reproducible output |

The claim sampling rate controls output size without changing the grain:

```bash
make small CLAIM_SAMPLING_RATE=0.02 ORGANIZATION_CHURN_RATE=0.12
```

## Output model

The generator produces eight related tables.
The executable table definitions, constraints, foreign keys, and indexes are in
[`schema.sql`](schema.sql).

### `dim_organization`

Practices, DSOs, payers, PMS vendors, and trading partners.

| Column | Description |
|---|---|
| `organization_id` | Primary key |
| `organization_name` | Display name |
| `organization_type` | `practice`, `dso`, `payer`, `pms_vendor`, or `trading_partner` |
| `organization_subtype` | Size or market subtype |
| `size_tier` | `small`, `medium`, `large`, or `enterprise` |
| `estimated_monthly_claim_volume` | Unsampled source volume used by the generator |
| `num_locations` | Practice locations owned by the organization |
| `status` | `active` or `cancelled` |
| `start_date` | Participation start date |
| `end_date` | Exit date or `9999-12-31` |
| `exit_reason` | Populated for churned practices and DSOs |

The default payer market contains 64 organizations. Claim assignment is
weighted to produce a 72% national, 23% regional, and 5% small-payer mix, with
additional concentration among payers inside each segment. These are synthetic
modeling assumptions, not reported market shares for the named organizations.

### Provider and location dimensions

- `dim_address`: normalized service locations.
- `dim_practice`: SCD Type 2 practice organizations with NPI Type 2.
- `dim_practitioner`: individual providers with NPI Type 1.
- `dim_practitioner_affiliation`: dated practitioner-to-practice relationships,
  including switching and concurrent locations.

### `dim_patient`

Synthetic patient and coverage identifiers. It contains no real patient data.

| Column | Description |
|---|---|
| `patient_key` | Primary key |
| `originating_organization_id` | Practice or DSO that first generated the patient |
| `member_id` | Synthetic payer member identifier |
| `date_of_birth` | Synthetic date of birth |
| `gender` | Synthetic gender value |
| `state` | Patient/service state |
| `payer_organization_id` | FK to the patient's payer organization |
| `coverage_start_date` | Coverage start |
| `coverage_end_date` | Coverage end |

### `fact_claim`

Exactly one row per claim.

| Column | Description |
|---|---|
| `claim_id` | Primary key |
| `patient_key` | FK to `dim_patient` |
| `payer_organization_id` | Adjudicating payer |
| `submitting_organization_id` | Practice or DSO submitting the claim |
| `submitting_practice_key` | SCD2 practice version active on the service date |
| `performing_practitioner_key` | Provider who performed the service |
| `service_date` | Date of dental service |
| `clearinghouse_received_date` | Date the practice transmitted the claim to the clearinghouse |
| `payer_submission_date` | Date the clearinghouse first sent the claim to the payer; null while held |
| `final_adjudication_date` | 835 remittance date (payment or denial), when available |
| `claim_status` | `held_at_clearinghouse`, `pending`, `paid`, `partially_paid`, `denied`, or `rejected` |
| `submission_count` | Number of 837D submissions to the payer, including corrections; `0` while held |
| `primary_cdt_code` | Representative dental procedure code |
| `has_attachment` | Whether the lifecycle includes or has scheduled a 275 event |
| `billed_amount` | Provider charge amount |
| `allowed_amount` | Payer allowed amount |
| `paid_amount` | Payer payment amount |
| `patient_responsibility_amount` | Patient portion |
| `days_service_to_received` | Days from service to clearinghouse receipt (chart sign-off and RCM review) |
| `days_received_to_payer_submission` | Days the clearinghouse held the claim before sending it to the payer |
| `days_to_adjudication` | Days from payer submission to the 835 remittance |
| `days_service_to_adjudication` | Days from service to the 835 remittance |
| `clearinghouse_release_method` | `passed_edits`, `corrected_by_provider`, or `auto_released`; null while held |
| `clearinghouse_hold_reason` | Category of the clearinghouse front-end edit that held the claim |
| `initial_rejection_category` | Analytics category for the first 277CA rejection |
| `denial_adjustment_group_code` | X12 adjustment group assigning denied-balance responsibility |
| `denial_reason_code` | X12 Claim Adjustment Reason Code (CARC) for denied claims |
| `denial_remark_code` | X12 Remittance Advice Remark Code (RARC), when required |
| `denial_reason_category` | Dental business category mapped from the CARC/RARC |

### `fact_claim_transaction`

One row per EDI event. Events are ordered within a claim and response events
reference their parent request or submission.

| Column | Description |
|---|---|
| `transaction_id` | Primary key |
| `claim_id` | FK to `fact_claim` |
| `event_sequence` | Chronological sequence within the claim |
| `transaction_type` | Human-readable event type |
| `edi_transaction_type` | `270`, `271`, `837D`, `999`, `277CA`, `275`, `276`, `277`, `835`, or `INTERNAL` for clearinghouse edit holds and releases |
| `event_timestamp` | Event date and time |
| `sender_organization_id` | Business sender |
| `receiver_organization_id` | Business receiver |
| `intermediary_organization_id` | Optional PMS vendor or trading partner |
| `parent_transaction_id` | Request/submission that caused this response |
| `revision_number` | `0` for initial claim, `1` for first correction |
| `outcome` | Event result |
| `response_code` | Backward-compatible composite/display code |
| `response_time_hours` | Response latency where applicable |
| `claim_status_category_code` | 277/277CA STC01-1 claim status category |
| `claim_status_code` | 277/277CA STC01-2 claim status detail |
| `entity_identifier_code` | 277/277CA STC01-3 entity qualifier, when required |
| `claim_payment_status_code` | 835 CLP02 status (`1` processed as primary, `4` denied) |
| `claim_adjustment_group_code` | 835 CAS01 responsibility group for a denial |
| `claim_adjustment_reason_code` | 835 CAS02 CARC denial reason |
| `remittance_advice_remark_code` | 835 RARC supplement, when required |
| `adjustment_amount` | 835 claim-level denial adjustment amount |

The standards fields intentionally keep acknowledgement/status codes separate
from payment and denial codes. See
[Dental claim code standards](docs/claim-code-standards.md) for the source
standards, implemented code sets, and modeling boundaries.

To infer practice types, parent organization clusters, and dated
provider-to-practice relationships from claims identifiers, see
[Practice identifier algorithms](docs/practice-identifier-algorithms.md).

## Modeled lifecycle

A typical lifecycle contains:

```text
270 eligibility request
  → 271 eligibility response
  → 837D received by the clearinghouse from the practice
  → 999 clearinghouse syntax acknowledgement
  → optional clearinghouse edit hold and release
  → 837D claim submission from the clearinghouse to the payer
  → 999 payer syntax acknowledgement
  → 277CA claim acknowledgement
  → optional 275 attachment
  → optional 276 status request
  → optional 277 status response
  → 835 electronic remittance
```

Each claim moves through three stages, each measurable on its own:

1. **Practice: service to clearinghouse receipt.** Chart sign-off and RCM
   review take most claims one to seven days, with a long tail. Each practice
   has a stable speed factor, so some practices are consistently slower.
2. **Clearinghouse: receipt to payer submission.** About 12% of claims fail a
   front-end edit and are held. Most holds are corrected by the provider within
   days; the rest are auto-released to the payer 30 days after receipt.
   Auto-released claims still carry the error, so payers reject them about
   three times as often and deny them about 1.5 times as often.
3. **Payer: submission to 835 remittance.**

Some claims are initially rejected by the payer and corrected with a second
837D. Claims near the end of the generated period may remain held or pending
because their future events fall outside the observation window.

Payment-lag measures in the `claims_trend_metrics` metric view should be sliced
by `service_month` or `payment_month`. Slicing by `payer_submission_month`
understates lag for recent months, because only fast-paying claims have
finished.

## Trend-aware historical and daily modes

Create the one-time historical load:

```bash
python clearinghouse_data_generator.py \
  --mode historical \
  --start-date 2024-01-01 \
  --end-date 2025-12-31 \
  --output-dir ./output
```

The historical run writes `generator_state.json` beside the output tables.
Each daily run appends new claims and events, advances existing pending claims,
updates the learned trend profile, and moves the state forward exactly one day:

```bash
python clearinghouse_data_generator.py \
  --mode daily \
  --output-dir ./output
```

Use `--run-date YYYY-MM-DD` as an explicit safety check when scheduling. Daily
runs must be sequential, which prevents accidental duplicate dates. A cron
example for 1:15 AM is:

```cron
15 1 * * * cd /path/to/project && .venv/bin/python clearinghouse_data_generator.py --mode daily --output-dir ./output
```

Forward volume learns month/day-of-week patterns and organization, payer, and
CDT mix from the history. Outcome rates use empirical-Bayes smoothing between
the observed history and a documented dental-industry prior. Procedure,
eligibility, attachment, payer, and submitter context then determine each
claim's rejection and denial risk. See
[Dental claims trend model](docs/dental-claims-trend-model.md).

## Databricks Free Edition

The repository includes a Declarative Automation Bundle for a guarded
three-year historical load, a scheduled daily serverless job, Unity Catalog
Delta tables, a claims-trend metric view, and a multi-page AI/BI Claims
Explorer dashboard. See
[Deploy to Databricks Free Edition](docs/databricks-free-edition.md) for the
deployment and Genie Space setup, and
[Claims Explorer dashboard](docs/claims-explorer-dashboard.md) for dashboard
content and publishing guidance.

For reusable delivery guidance across preparation, build, QA, documentation,
deployment, and maintenance, see the
[Databricks asset playbooks](docs/playbooks/README.md).

## Example queries

Claim lifecycle for one claim:

```sql
SELECT
    claim_id,
    event_sequence,
    transaction_type,
    edi_transaction_type,
    event_timestamp,
    outcome,
    response_code
FROM fact_claim_transaction
WHERE claim_id = 'CLM-000000000001'
ORDER BY event_sequence;
```

Initial rejection and resubmission rate:

```sql
SELECT
    SUM(CASE WHEN submission_count > 1 THEN 1 ELSE 0 END) AS resubmitted_claims,
    COUNT(*) AS total_claims,
    1.0 * SUM(CASE WHEN submission_count > 1 THEN 1 ELSE 0 END)
        / COUNT(*) AS resubmission_rate
FROM fact_claim;
```

Adjudication performance by payer:

```sql
SELECT
    payer_organization_id,
    claim_status,
    COUNT(*) AS claims,
    AVG(days_to_adjudication) AS average_days_to_adjudication,
    SUM(billed_amount) AS billed_amount,
    SUM(paid_amount) AS paid_amount
FROM fact_claim
GROUP BY payer_organization_id, claim_status;
```

## Validation

Each run verifies:

- Primary-key uniqueness and foreign-key integrity.
- Exactly one row per claim.
- Contiguous, chronological event sequences.
- Parent transaction references.
- Payer 837D event counts matching `submission_count`.
- Clearinghouse receipt and payer submission dates matching their events, and
  the `days_*` lag columns matching their dates.
- `paid_amount <= allowed_amount <= billed_amount`.
- Absence of clearinghouse billing fields from transaction events.

## Analysis notebooks

- `notebooks/01_exploration.ipynb` analyzes claim outcomes, the EDI event
  funnel, initial rejection and resubmission, payer performance, response
  latency, and complete claim timelines.
- `notebooks/02_provider_mobility.ipynb` connects claims to dated provider
  affiliations to study switchers, floaters, multi-location claim activity,
  cross-state activity, and provider-master use cases.

Set `DENTAL_DATA_DIR` when the generated files are outside `output/medium`:

```bash
DENTAL_DATA_DIR=/path/to/data jupyter notebook notebooks/01_exploration.ipynb
```

## Licence

Licensed under the [Apache License 2.0](LICENSE), the same as Grain.
