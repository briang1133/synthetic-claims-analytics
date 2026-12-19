# Unity Catalog metric view playbook

A metric view is a governed semantic contract, not merely a convenient query.
Its job is to make dimensions and measures mean the same thing in SQL,
dashboards, Genie, and other consumers.

## 1. Know before building

- Identify the business owner who can approve each metric definition.
- State the source grain and expected join cardinality.
- Define every measure in plain language, including numerator, denominator,
  exclusions, time basis, currency, unit, and null behavior.
- Classify measures as additive, semi-additive, non-additive, ratio, or derived.
- Decide which date represents the business event and which calendar and timezone
  apply.
- Define dimensions, hierarchies, synonyms, and accepted values.
- Determine how slowly changing dimensions should join at the event date.
- Identify security inherited from source objects and any row or column policies.
- Confirm source stability, query performance, runtime or warehouse support, and
  required Unity Catalog permissions.
- List downstream dashboards, Genie Spaces, notebooks, and APIs that will depend
  on the view.

For this project, the source grain is one row per claim. Rejection means the
first 277CA acknowledgment rejected the claim before adjudication. Denial means
the final 835 adjudication denied an accepted claim. Their rates intentionally
have different denominators.

## 2. Build

1. Start with the smallest stable fact source at the declared grain.
2. Add only joins that preserve that grain. Test uniqueness on every dimension
   join key before adding it.
3. Define fields with stable machine-readable names and useful comments.
4. Add commonly filtered dates and categories as dimensions.
5. Implement base counts before ratios so ratios can be independently
   reconciled.
6. Protect denominators with `NULLIF`; choose deliberately between `NULL` and
   zero when no denominator exists.
7. Avoid averaging precomputed rates. Recalculate ratios from additive
   numerators and denominators.
8. Include sample queries for the most important slice, trend, and ranking use
   cases.
9. Store the YAML definition in Git and create or replace the view through a
   repeatable deployment task.
10. Parameterize catalog and schema references.

This repository keeps the YAML in `metric_views/claims_trend_metrics.yml`,
written for `workspace.dental_claims`. The historical Job's second task reads
it (`databricks/dental_claims_job.py::_metric_view_yaml`), points its table
names at the Job's catalog and schema, and creates or replaces
`claims_trend_metrics`.

## 3. QA

### Structural checks

- YAML parses and uses a supported metric-view specification.
- Every field and measure name is unique and documented.
- Source objects resolve in the target environment.
- Joins preserve fact grain and do not multiply rows.
- Consumer and deployment identities have the intended privileges.

### Semantic checks

For every measure:

1. Write an independent SQL query directly against source tables.
2. Query the metric view at total level and at representative dimensions.
3. Compare values, null behavior, rounding, and denominator.
4. Test zero-row, zero-denominator, pending, and unknown-category cases.
5. Have the business owner approve the definition and examples.

Required project tests include:

```sql
SELECT
  MEASURE(claim_count),
  MEASURE(adjudicated_claim_count),
  MEASURE(initial_rejection_count),
  MEASURE(denial_count),
  MEASURE(initial_rejection_rate),
  MEASURE(denial_rate)
FROM workspace.dental_claims.claims_trend_metrics;
```

Reconcile against:

```sql
SELECT
  COUNT(*) AS claim_count,
  SUM(CASE WHEN claim_status IN ('paid', 'partially_paid', 'denied')
      THEN 1 ELSE 0 END) AS adjudicated_claim_count,
  SUM(CASE WHEN initial_rejection_category IS NOT NULL
      THEN 1 ELSE 0 END) AS initial_rejection_count,
  SUM(CASE WHEN claim_status = 'denied' THEN 1 ELSE 0 END) AS denial_count
FROM workspace.dental_claims.fact_claim;
```

Also test:

- totals by month, payer, organization, state, and procedure;
- a payer with no adjudicated claims;
- a claim that was rejected, corrected, and later denied;
- queries with multiple dimensions and filters;
- performance at expected dashboard and Genie concurrency.

Automated source tests in this repository verify that the three adverse-outcome
measures remain present and that the denial denominator is adjudicated claims.
Workspace reconciliation remains a required release test.

## 4. Document

Publish a metric catalog containing:

| Field | Required content |
|---|---|
| Name | Display and SQL name |
| Purpose | Decision the metric supports |
| Definition | Plain-language calculation |
| Formula | Numerator, denominator, and aggregation |
| Grain | Base fact grain |
| Time | Business date, timezone, and calendar |
| Filters | Required exclusions or population |
| Dimensions | Valid ways to slice |
| Caveats | Nulls, latency, sampling, and non-additivity |
| Owner | Business approver and technical maintainer |

Include example SQL, expected results for a fixed test fixture, source lineage,
update cadence, consumers, and change history. Put comments in the metric view
itself, but do not rely on comments as the only business documentation.

## 5. Deploy

1. Deploy source tables first and validate their contract.
2. Run structural and reconciliation tests in dev.
3. Review the YAML diff as code.
4. Deploy the same commit to the next environment using target variables.
5. Create or replace the metric view.
6. Re-run reconciliation in that environment.
7. Smoke-test each downstream dashboard and Genie question.
8. Announce semantic changes before consumers refresh.

Treat renames, denominator changes, join changes, and changed default filters as
breaking changes. Prefer introducing a new measure or version, migrating
consumers, and removing the old definition later.

## 6. Maintain

- Monitor upstream freshness, query failures, query latency, and consumer usage.
- Reconcile critical measures on a schedule and after upstream changes.
- Review new nulls, new categories, join misses, and distribution shifts.
- Review comments and ownership quarterly.
- Maintain a consumer inventory before changing or removing fields.
- Add real user questions from Genie and dashboard requests only when they fit
  the semantic model; do not turn the view into an ungoverned field dump.
- Re-test all ratios when source status logic or populations change.
- Deprecate with an owner, replacement, communication date, and removal date.

## Exit checklist

- [ ] Grain and join cardinality are proven.
- [ ] Every measure has an approved definition and independent reconciliation.
- [ ] Edge cases and performance pass.
- [ ] Catalog, schema, and source references are parameterized.
- [ ] Consumer owners reviewed breaking-change risk.
- [ ] Deployed definition maps to a reviewed commit.

## Official references

- [Create and edit metric views](https://docs.databricks.com/aws/en/business-semantics/metric-views/create-edit)
- [Metric view YAML reference](https://docs.databricks.com/aws/en/business-semantics/metric-views/yaml-reference)
