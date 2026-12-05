# Claims Explorer dashboard

The bundle deploys a version-controlled Databricks AI/BI dashboard named
`[dev] Dental Claims Explorer`. It uses the Unity Catalog tables created by the
historical job and contains three analysis pages plus a global-filter page:

- **Executive Summary**: latest-month claims, year-over-year growth, DSO market
  share, claim timeline KPIs (days from service to clearinghouse receipt,
  clearinghouse hold rate, and days from service to payment), monthly claims,
  and DSO versus independent share.
- **DSO Analysis**: DSO practice and claim counters, organization trends, size
  tiers, and the rolling three-year top-25 practice table.
- **Independent Practices**: independent practice and claim counters, practice
  type mix, and the rolling three-year top-25 practice table.
- **Global Filters**: a date-range control shared across dashboard pages.

The date, organization, and state filters control the exploratory charts and
counters on their page. The top-25 tables are intentionally stable rolling
36-month leaderboards so rankings do not change when page filters are used.
The latest-month KPI cards also remain anchored to the latest data month.

The bundle also deploys the **Dental Claim Rejection Performance Analysis**
dashboard on the `claims_trend_metrics` metric view. Its **Claim Timeline** page
shows average days per stage (service to clearinghouse, clearinghouse to payer,
payer to payment), clearinghouse hold and auto-release rates, holds by edit
category, payer outcomes by release method, payment lag by payment month, and
practice claim-intake speed.

## Deploy

The dashboard resource looks up the automatically created
`Serverless Starter Warehouse`. After the historical job has created the
tables and metric view, deploy and open the dashboard:

```bash
databricks bundle validate -t dev
databricks bundle deploy -t dev
databricks bundle open -t dev claims_explorer
```

If the warehouse was renamed, pass its ID explicitly:

```bash
databricks bundle deploy -t dev --var warehouse_id=<warehouse-id>
```

The bundle sets the dashboard's dataset catalog and schema from the existing
`catalog` and `schema` variables. Deploying with a different catalog therefore
does not require editing the dashboard JSON:

```bash
databricks bundle deploy -t dev \
  --var catalog=<catalog> \
  --var schema=<schema> \
  --var warehouse_id=<warehouse-id>
```

## Publish and share

Open the draft dashboard, verify that all datasets execute, and publish it from
the Databricks UI. The dashboard uses each viewer's credentials
(`embed_credentials: false`), so viewers need access to the SQL warehouse and
`SELECT` on the underlying Unity Catalog objects.

All dashboard queries are read-only and all people and organizations shown are
synthetic.

## Keep UI edits in source control

The local `.lvdash.json` file is the deployment source of truth. Before
redeploying after a UI edit, pull the remote draft into the repository:

```bash
databricks bundle generate dashboard \
  --resource claims_explorer \
  --force
```

Use `--watch` during an editing session to keep the local dashboard file in
sync. Review the resulting JSON diff before committing it.
