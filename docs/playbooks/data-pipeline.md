# Data pipeline playbook

Use this playbook for scheduled ingestion, transformation, and publication of
data products. The example in this repository generates synthetic data, stores
checkpoints in a Unity Catalog volume, and publishes managed Delta tables from a
Lakeflow Job.

## 1. Know before building

### Business and data contract

- Name the product owner, technical owner, data steward, and consumers.
- State the decision or process the data supports.
- Define each output table's grain, primary key, natural key, update pattern,
  expected volume, retention, and freshness target.
- Record source systems, source owners, delivery timing, late-arriving behavior,
  and replay limits.
- Define business rules independently from implementation. For this project,
  pre-adjudication rejection and final payer denial are different events.
- Classify the data and identify PII, PHI, secrets, residency rules, and required
  masking or row filters. This project's records are synthetic, but production
  dental claims would require a materially stricter design.

### Processing design

- Choose batch, micro-batch, or streaming based on the freshness requirement,
  not preference.
- Define full-load and incremental behavior separately.
- Decide how a run proves exactly what input interval it processed.
- Make reruns idempotent or explicitly guarded. Define duplicate detection,
  watermarking, late-data handling, schema evolution, and deletion behavior.
- Decide whether custom Jobs code or Lakeflow Spark Declarative Pipelines is the
  better fit. Declarative pipelines add managed flow semantics and expectations;
  Jobs offer direct control for custom applications.
- Define the recovery point: raw immutable input, Delta table history, checkpoint,
  or a combination.
- Establish service levels: expected finish time, maximum delay, acceptable
  rejected-record rate, and recovery time objective.

### Platform prerequisites

- Select dev, test, and production catalogs and schemas.
- Define a run identity and grant only required `USE CATALOG`, `USE SCHEMA`,
  table, volume, and compute permissions.
- Select compute, runtime, dependency versions, concurrency, timeout, retry, and
  cost limits.
- Choose where state lives. Do not put durable state on ephemeral driver storage.
- Identify upstream and downstream dependencies and their release order.

### Project decisions

This repository makes these choices:

- one guarded three-year historical load followed by sequential daily loads;
- yesterday in `America/Chicago` as the last complete business day;
- durable Parquet output and `generator_state.json` in a Unity Catalog volume;
- eight managed Delta tables on historical load and three changing tables on
  daily load;
- one concurrent run and a maximum of seven catch-up dates per daily invocation;
- paused daily scheduling until the historical load is complete.

## 2. Build

1. Write the output contract before transformation code. Keep schema, nullability,
   allowed values, keys, and comments reviewable.
2. Implement deterministic core logic with explicit parameters for date range,
   environment, seed where relevant, and target names.
3. Separate business logic from Databricks orchestration so most tests can run
   locally without Spark or a workspace.
4. Implement historical and incremental paths. Make state transitions atomic
   enough that a failed run cannot silently advance a checkpoint.
5. Add guards for invalid identifiers, missing state, duplicate dates,
   out-of-order dates, partial outputs, and excessive catch-up.
6. Write typed Delta outputs. Avoid relying on inferred string types at the
   serving layer.
7. Add table and column comments, ownership, tags, and lineage-friendly names.
8. Define the Job as code in the bundle. Parameterize catalog, schema, volume,
   timezone, compute, and schedule.
9. Set concurrency, retries, timeouts, and schedule state deliberately.
10. Add notifications for failures and abnormal duration before production.

### Project implementation map

| Concern | Source |
|---|---|
| Generator logic | `clearinghouse_data_generator.py` |
| Databricks adapter and publication | `databricks/dental_claims_job.py` |
| Historical and daily Jobs | `resources/dental_claims_jobs.yml` |
| Environment variables and targets | `databricks.yml` |
| Local tests | `tests/test_claim_lifecycles.py` |
| Databricks asset tests | `tests/test_databricks_job.py` |

## 3. QA

### Automated tests

- Unit-test date boundaries, business rules, identifier validation, and state
  transitions.
- Test deterministic output for a fixed seed and input period.
- Assert schema names, types, nullability assumptions, allowed values, and unique
  keys.
- Assert foreign-key integrity and one-to-many cardinalities.
- Test lifecycle invariants. For example, event sequences must be ordered and a
  final adjudication must agree with claim status.
- Test the incremental path twice: the first run advances exactly one interval;
  the second either performs no work or fails safely according to the contract.
- Test interrupted and partial-state scenarios.
- Validate the bundle for every target.

### Development workspace tests

1. Deploy to an isolated schema.
2. Run a small historical interval.
3. Compare produced counts and aggregates with local expected results.
4. Run one daily increment, then run again to verify the duplicate guard.
5. Inspect Delta schemas, table comments, lineage, and history.
6. Verify the run identity has no unnecessary privileges.
7. Force a controlled failure and confirm retry and notification behavior.
8. Measure runtime, input/output rows, shuffle or spill symptoms, and cost.

### Required data checks

At minimum, record results for:

- freshness: `MAX(service_date)` and checkpoint date;
- completeness: row counts by table and day versus expected bounds;
- uniqueness: duplicate primary keys;
- validity: nulls and invalid enumerations in critical columns;
- integrity: unmatched foreign keys;
- reconciliation: claims against transaction events and financial totals;
- trend sanity: unexpected changes in volume or outcome rates.

Do not treat a successful Job status as proof of valid data.

## 4. Document

Create or update:

- a data contract for every published table;
- a diagram of sources, transformations, state, and outputs;
- a field glossary with business definitions and examples;
- schedule, timezone, freshness target, expected duration, and volume;
- full-load, incremental, late-data, and deletion behavior;
- permissions and data classification;
- dependency and consumer list;
- runbook for retry, catch-up, partial state, rollback, and backfill;
- known limitations and cost expectations;
- owner, backup owner, support route, and review date.

For this project, keep `README.md`, `schema.sql`,
`docs/dental-claims-trend-model.md`, and
`docs/databricks-free-edition.md` aligned with implementation changes.

## 5. Deploy

1. Merge only after unit tests, static checks, and bundle validation pass.
2. Deploy the reviewed commit to dev and run smoke tests.
3. Promote the same commit and parameterize only environment-specific values.
4. In a new environment, deploy with the daily schedule paused.
5. Run and validate the historical load.
6. Create or validate downstream semantic assets.
7. Enable the daily schedule only after the baseline and checkpoint are proven.
8. Save the commit SHA, bundle target, deployment identity, and run links in the
   release record.
9. Observe the first scheduled production run through completion and downstream
   refresh.

Project commands:

```bash
python -m unittest discover -s tests
databricks bundle validate -t dev
databricks bundle deploy -t dev
databricks bundle run -t dev dental_claims_historical
databricks bundle deploy -t dev --var daily_pause_status=UNPAUSED
```

For a real production target, add a distinct `prod` target instead of using the
development target as production.

## 6. Maintain

### Each run

- Alert on failure, skipped runs, abnormal duration, and stale output.
- Capture processed interval, input/output counts, rejected rows, checkpoint,
  and deployed revision.

### Weekly

- Review failed and retried runs, freshness, completeness, consumer incidents,
  and cost anomalies.
- Confirm catch-up backlog is zero.

### Monthly

- Review schema drift, data distribution drift, table growth, small-file
  behavior, query performance, runtime or dependency currency, and unused data.
- Reconcile critical metrics with an independent query.
- Review permissions and ownership changes.

### For every change

- Classify it as backward-compatible, additive, behavioral, or breaking.
- Test full and incremental paths.
- Coordinate breaking schema or semantic changes with downstream owners.
- Backfill in an isolated target first and compare before switching consumers.

### Recovery

- Stop scheduling before repairing state.
- Identify the last complete interval from both checkpoint and published data.
- Preserve evidence; do not delete a checkpoint merely to make a rerun possible.
- Restore or replay from the documented recovery point.
- Reconcile tables and downstream metrics before resuming.
- Record cause, affected intervals, corrective action, and prevention.

Databricks can monitor Job runs and expose job system tables; Unity Catalog data
quality monitoring can assess freshness and completeness. If this implementation
moves to Lakeflow Spark Declarative Pipelines, use expectations for row-level
quality rules.

## Exit checklist

- [ ] Historical and incremental paths pass.
- [ ] Rerun and partial-failure behavior is proven.
- [ ] Critical data checks pass with recorded evidence.
- [ ] Schedule, concurrency, identity, and notifications are configured.
- [ ] Runbook and owners are published.
- [ ] Downstream owners approve the contract.
- [ ] Production deployment maps to a reviewed commit.

## Official references

- [Monitoring Lakeflow Jobs](https://docs.databricks.com/aws/en/jobs/monitor)
- [Job notifications](https://docs.databricks.com/aws/en/jobs/notifications)
- [Data quality monitoring](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-quality-monitoring/)
- [Pipeline expectations](https://docs.databricks.com/aws/en/ldp/expectations)
