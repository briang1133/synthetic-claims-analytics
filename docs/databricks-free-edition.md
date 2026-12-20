# Deploy to Databricks Free Edition

This deployment creates:

- a one-time serverless job that generates the three completed years ending
  yesterday at medium scale;
- eight managed Delta tables in Unity Catalog;
- a Unity Catalog metric view named `claims_trend_metrics`;
- a multi-page AI/BI Claims Explorer dashboard;
- a daily serverless job scheduled for 1:15 AM America/Chicago;
- persistent generator checkpoints in a Unity Catalog volume.

The daily schedule defaults to paused. Run the historical job successfully
before enabling it.

## 1. Authenticate the Databricks CLI

Install Databricks CLI 0.283 or newer, then authenticate with the workspace
URL shown in the browser:

```bash
databricks auth login --host https://<your-workspace-host>
```

If the generated profile is not `DEFAULT`, add `--profile <profile-name>` to
the commands below.

The bundle intentionally omits the workspace hostname. The selected CLI
profile supplies it at validation and deployment time.

## 2. Choose the target catalog

The bundle defaults to the `workspace` catalog and creates a
`dental_claims` schema. Confirm that the catalog exists in Catalog Explorer.
To use another existing catalog, pass it at deployment time:

```bash
databricks bundle validate -t dev --var catalog=<catalog>
databricks bundle deploy -t dev --var catalog=<catalog>
```

The deploying user needs `USE CATALOG` and `CREATE SCHEMA` on that catalog.
The jobs create the schema and the `generator_state` volume.

## 3. Deploy and run the backfill

From the repository root:

```bash
databricks bundle validate -t dev
databricks bundle deploy -t dev
databricks bundle run -t dev dental_claims_historical
```

The date range is calculated at run time. For example, a run on 2026-07-02
generates 2023-07-02 through 2026-07-01. The backfill refuses to replace an
existing checkpoint. This prevents an accidental rerun from destroying the
daily history.

The medium preset is `scale=0.05` and `claim_sampling_rate=0.01`. Free Edition
uses quota-limited serverless compute, so the run can be stopped if the daily
or monthly fair-use quota is reached. If that happens, wait for the quota to
reset and rerun only after checking whether the state file was completed.

## 4. Validate the data and metric view

Run these queries in the SQL editor:

```sql
SELECT
  MIN(service_date) AS first_service_date,
  MAX(service_date) AS last_service_date,
  COUNT(*) AS claims
FROM workspace.dental_claims.fact_claim;
```

```sql
SELECT
  service_month,
  MEASURE(claim_count) AS claims,
  MEASURE(initial_rejection_rate) AS rejection_rate,
  MEASURE(denial_rate) AS denial_rate
FROM workspace.dental_claims.claims_trend_metrics
GROUP BY service_month
ORDER BY service_month;
```

Replace `workspace` if a different catalog was deployed.

Metric definitions deliberately keep these concepts separate:

- rejection: the first 277CA acknowledgement rejected the claim before payer
  adjudication;
- denial: the final 835 adjudication denied an accepted claim;
- combined adverse claim: a distinct claim experienced either or both.

## 5. Enable the daily schedule

The repository defaults the schedule to `PAUSED` so cloning and deploying the
project cannot consume compute unexpectedly. After the historical job
succeeds, deploy once with the explicit runtime override:

```bash
databricks bundle deploy -t dev --var daily_pause_status=UNPAUSED
```

In **Jobs & Pipelines**, open
`[dev] Dental claims - daily generation` and confirm that its schedule is
active for 1:15 AM America/Chicago.

Each run generates every missing completed date in order, up to seven dates.
It then republishes the three changing Delta tables. A state guard prevents
duplicate or out-of-order dates. If more than seven dates are missing, the run
fails with a clear catch-up message; run it again until current.

## 6. Open and publish the Claims Explorer

The bundle deploys `[dev] Dental Claims Explorer` against the automatically
created `Serverless Starter Warehouse`. Open it after the backfill succeeds:

```bash
databricks bundle open -t dev claims_explorer
```

Validate the datasets, then publish the dashboard in the Databricks UI. See
[Claims Explorer dashboard](claims-explorer-dashboard.md) for its pages,
filter behavior, permissions, warehouse overrides, and UI-to-source workflow.

## 7. Create the Genie Space

The version-controlled definition is
`databricks/dental_claims.geniespace.json`. Create the space through the CLI,
substituting the ID of the Free Edition serverless SQL warehouse:

```bash
databricks genie create-space <warehouse-id> \
  "$(jq -c . databricks/dental_claims.geniespace.json)" \
  --title "Dental Claims Trends" \
  --description "Analyze synthetic dental claims trends"
```

The definition adds only the metric view as a data source and includes seven
starter questions, rejection-versus-denial instructions, and validated SQL
examples. Open the Space in **Genie**, review the generated answers, and add
benchmarks as the question set grows.

## 8. Deploy to prod on every merge (Grain)

Grain's agents build models in per-issue dev schemas and open pull requests; they never deploy to
prod. When a pull request merges, `.github/workflows/deploy-prod.yml` deploys the bundle's `prod`
target, refreshes the `grain_models` pipeline (`resources/grain_models.pipeline.yml`, which
Grain keeps up to date) and registers every `metric_views/<name>.yml` as a metric view in
`workspace.dental_claims`, all as the deploy service principal. Grain reads that job's result on the merge
commit and records the deployment on the issue.

1. In this repo: **Settings → Secrets and variables → Actions**. Add `DATABRICKS_HOST` (a variable),
   and `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` (secrets) for the deploy service
   principal: the one that deploys Grain, or another one. Never Grain's app identity.
2. Let that principal write to the prod schema, in the SQL editor:

   ```sql
   GRANT USE CATALOG ON CATALOG workspace TO `<deploy-principal-application-id>`;
   GRANT USE SCHEMA, SELECT, CREATE TABLE, CREATE MATERIALIZED VIEW
     ON SCHEMA workspace.dental_claims TO `<deploy-principal-application-id>`;
   ```

   The pipeline runs as that principal, so it owns each model it builds and nobody else can read a
   new model at first. Grant a reader group SELECT on the schema once; it covers models added
   later. Grant to groups only, never to individual users: add people to the group instead.

   ```sql
   GRANT USE SCHEMA, SELECT ON SCHEMA workspace.dental_claims TO `<your team's group>`;
   ```

   Registering metric views also needs **Can use** on the SQL warehouse for that principal
   (**SQL Warehouses → Serverless Starter Warehouse → Permissions**), and the principal must own,
   or have MANAGE on, each metric view it replaces. `claims_trend_metrics` was first created by
   this repo's job, so as its owner grant MANAGE once (only a metastore admin can hand ownership to
   a service principal; the first deploy that replaces the view becomes its owner):

   ```sql
   GRANT MANAGE ON VIEW workspace.dental_claims.claims_trend_metrics TO `<deploy-principal-application-id>`;
   ```

   Grain's `bundle/scripts/grant-deploy.sh` does the grants in one go (with `WAREHOUSE` set for
   the warehouse); the MANAGE grant on the view is yours to make.

3. Run **Actions → Deploy to prod → Run workflow** once on `main`. Later merges deploy on their own.

The prod target deploys the whole bundle. Its jobs stay paused (`daily_pause_status`), so the dev
target's jobs keep generating the data.

## Free Edition constraints

This is appropriate for personal learning and prototyping, not commercial
production. Free Edition has no SLA, uses serverless-only compute, provides one
SQL warehouse limited to 2X-Small, allows at most five concurrent job tasks,
and can stop compute after fair-use quotas are exceeded. Keep the historical
and daily jobs at one concurrent run, as configured here.

## Databricks references

- [Free Edition capabilities](https://docs.databricks.com/aws/en/getting-started/free-edition)
- [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Declarative Automation Bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/)
- [Unity Catalog metric views](https://docs.databricks.com/aws/en/business-semantics/metric-views)
- [Create and manage a Genie Space](https://docs.databricks.com/aws/en/genie/set-up)
