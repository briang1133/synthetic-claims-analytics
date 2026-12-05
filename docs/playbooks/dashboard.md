# AI/BI dashboard playbook

A dashboard should support a defined set of decisions with trustworthy metrics,
predictable filters, and a clear reading order. It is not a collection of every
available chart.

## 1. Know before building

- Identify audience, decision, usage frequency, device, and expected data
  literacy.
- Write the questions each page must answer.
- Define the source of truth for every KPI before designing visuals.
- Confirm data grain, freshness, timezone, fiscal calendar, and security model.
- Decide whether each dataset should use a metric view, a table or view, or
  custom SQL. Prefer governed semantics for reusable metrics.
- Define global, page, widget, cross-filter, and fixed-filter behavior.
- Identify which KPIs remain anchored to the latest complete period and which
  respond to user filters.
- Set performance targets for initial load, filter interaction, query duration,
  and concurrency.
- Choose viewer credentials versus shared data permissions deliberately. Test
  row-level behavior with the selected model.
- Agree on accessibility, labeling, number formats, empty states, and export
  requirements.

This project's dashboard has Executive Summary, DSO Analysis, Independent
Practices, and Global Filters pages. Its latest-month cards and rolling
three-year leaderboards are intentionally stable while exploratory visuals
respond to page filters.

## 2. Build

1. Sketch the page hierarchy and reading order.
2. Build and validate datasets before widgets.
3. Use stable dataset names and avoid duplicated SQL definitions.
4. Put the most important KPIs and trend at the top-left.
5. Use chart types that match the question: line for trend, bar for comparison,
   table for precise ranking, and KPI for a single status.
6. Add units, denominators, time windows, and "as of" context to titles or
   descriptions.
7. Implement filters one scope at a time and document exceptions.
8. Add useful empty, null, and error behavior.
9. Limit result size and expensive queries; precompute reusable logic upstream.
10. Use the UI for authoring, then export or generate the dashboard definition
    into the repository and review the diff.
11. Parameterize warehouse, catalog, and schema in the bundle resource.

Project source:

- `databricks/claims_explorer.lvdash.json` is the dashboard definition;
- `resources/claims_explorer_dashboard.yml` configures deployment;
- `docs/claims-explorer-dashboard.md` describes content and publishing;
- `tests/test_databricks_job.py` verifies page names, critical datasets, and
  dataset references.

## 3. QA

### Data correctness

- Reconcile every KPI with an independent SQL query.
- Test current, prior, empty, and partial periods.
- Verify top-N ordering, ties, grouping, nulls, rounding, percentages, totals,
  and units.
- Confirm rejection and denial remain separate and use correct denominators.
- Confirm all widgets use the intended environment catalog and schema.

### Interaction

- Test every filter alone and in combinations.
- Verify global, page, and widget scope.
- Verify reset, bookmarks if used, cross-filter, drill-through, tooltips, and
  downloads.
- Confirm fixed KPIs and leaderboards intentionally ignore exploratory filters.
- Test no-result selections and long labels.

### Visual and accessibility

- Review at supported window sizes.
- Check reading order, alignment, contrast, color meaning, legends, truncation,
  number formats, date formats, and accessible text.
- Do not rely on color alone to distinguish status.
- Verify screenshots at a fixed test-data revision for regression review.

### Performance and security

- Measure cold and warm load time plus representative filter interactions.
- Inspect slow dataset queries and result sizes.
- Test concurrency at expected usage.
- Test as a viewer, not only as the dashboard owner.
- Confirm warehouse access and Unity Catalog privileges.
- If using shared data permissions, verify the implications for row-level
  security. If using viewer credentials, verify each user group can query.

### Release acceptance

Run the dashboard test in draft and published states. Draft changes save
automatically but do not update an existing published revision. Verify the
published artifact explicitly.

## 4. Document

Document:

- audience and decisions;
- page-by-page purpose;
- KPI definitions and source metric names;
- data freshness and "as of" behavior;
- filters, scope, fixed widgets, and known exceptions;
- credential and permission model;
- warehouse and environment dependencies;
- performance expectations;
- owner, support route, and change history;
- edit, export, deploy, publish, rollback, and deprecation procedures.

Keep `docs/claims-explorer-dashboard.md` synchronized with source changes. Add a
small data dictionary or link to the metric catalog instead of duplicating
definitions inconsistently.

## 5. Deploy

1. Deploy and validate tables and semantic assets.
2. Validate the bundle and deploy to dev.
3. Open the draft and execute every dataset.
4. Complete data, interaction, visual, performance, and security QA.
5. Pull any accepted UI edits back into source and review the JSON diff.
6. Deploy the reviewed commit to the target environment.
7. Publish the dashboard with the approved credential model.
8. Test the published URL as representative users.
9. Record dashboard ID, warehouse ID, commit SHA, publish time, and approver.
10. Announce the release with freshness, scope, and support information.

Project workflow:

```bash
databricks bundle validate -t dev
databricks bundle deploy -t dev
databricks bundle open -t dev claims_explorer
databricks bundle generate dashboard --resource claims_explorer --force
```

Use `--watch` during an intentional UI editing session. Stop it before changing
branches and review the generated diff before committing. Never redeploy over
unexported workspace edits.

## 6. Maintain

- Review refresh failures, dataset errors, slow queries, usage, subscriptions,
  and access issues.
- Reconcile critical KPIs after each upstream or metric-view change.
- Review stale pages, unused widgets, confusing filters, and feedback monthly.
- Re-test representative user permissions when groups or credential mode change.
- Capture all accepted UI edits in source control before the next deployment.
- Optimize upstream models before adding widget-specific query workarounds.
- Review visual accessibility and mobile or narrow-screen behavior after layout
  changes.
- Deprecate with a replacement link, communication period, archived source, and
  intentional permission removal.

Rollback means redeploying the last known-good source revision and publishing
that draft. Restoring source alone does not change the already published
revision.

## Exit checklist

- [ ] Every KPI reconciles to independent SQL.
- [ ] All filter scopes and fixed-widget exceptions pass.
- [ ] Draft and published tests pass.
- [ ] Performance and representative-user security tests pass.
- [ ] Accepted UI state is captured in Git.
- [ ] Owners and operating procedures are documented.
- [ ] Published dashboard maps to a reviewed commit.

## Official references

- [AI/BI dashboards](https://docs.databricks.com/aws/en/dashboards/)
- [Author dashboards](https://docs.databricks.com/aws/en/dashboards/manage/)
