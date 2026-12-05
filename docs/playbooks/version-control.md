# Databricks with version control playbook

Use Git as the authoritative history for code, declarative resource definitions,
tests, and portable analytics definitions. Use Databricks workspaces as execution
and authoring environments, not as the only copy of production logic.

Databricks now calls Asset Bundles **Declarative Automation Bundles**. Existing
`databricks bundle` commands and bundle projects remain the relevant workflow.

## 1. Know before starting

### Decide what is authoritative

| Asset | Git source of truth | Workspace state that also matters |
|---|---|---|
| Python and SQL | Source files | Run output and logs |
| Job or pipeline | Bundle YAML | Run history, task output, operational state |
| Unity Catalog objects | SQL/YAML/code plus bundle task | Data, history, grants, lineage, comments |
| Metric view | YAML or code that creates it | Deployed object and query history |
| AI/BI dashboard | `.lvdash.json` plus bundle YAML | Draft, published revision, permissions |
| Genie Space | Exported/API JSON or creation code | Space ID, chats, Monitor history, benchmarks, permissions |
| Secrets | Secret manager references only | Secret values |

If a product does not round-trip every workspace property, record the gap and
make its manual release step explicit.

### Establish controls

- Separate dev, test, and production environments, preferably with separate
  catalogs and production deployment identities.
- Define code owners for pipeline, semantics, BI, security, and production
  release paths.
- Protect the default branch and require review and passing checks.
- Use workload identity federation or a service principal for CI/CD. Do not put
  personal tokens in the repository.
- Decide promotion, rollback, hotfix, and emergency-access procedures.
- Define naming, tagging, ownership, and release-record standards.
- Keep generated data, local environment files, credentials, state files, and
  transient exports out of Git.

## 2. Repository structure

A practical layout is:

```text
databricks.yml                 bundle entry point and environment variables
resources/                     jobs, pipelines, dashboards, and other resources
databricks/                    deployed Python and portable UI/Genie definitions
tests/                         local unit and asset contract tests
docs/                          contracts, playbooks, runbooks, and user guides
notebooks/                     exploratory or reviewed notebook sources
```

Keep resource YAML small and grouped by lifecycle. Parameterize differences such
as catalog, schema, warehouse, compute, schedule state, and identity. Avoid
copying the entire resource definition per environment.

Add explicit `dev`, `test`, and `prod` targets. Development mode is useful for
personal isolation; production mode should use stable names, production paths,
and the production run identity.

## 3. Daily development workflow

1. Pull the default branch and create a short-lived feature branch.
2. Write or update the contract and acceptance criteria.
3. Make the smallest coherent source change.
4. Run fast local unit and contract tests.
5. Run `databricks bundle validate` for relevant targets.
6. Deploy to an isolated dev target or schema.
7. Run integration and human acceptance tests.
8. If the UI was used to edit a dashboard or another exportable asset, pull the
   accepted state back into the branch.
9. Review all diffs, especially generated JSON, resource names, grants, schedules,
   and environment identifiers.
10. Commit code, tests, and docs together.
11. Open a pull request that states behavior, evidence, deployment impact,
    compatibility, recovery, and required manual steps.
12. Delete or clean up ephemeral development resources after merge when policy
    requires it.

Never switch branches or deploy another revision while a dashboard watch/export
process is writing into the working tree.

## 4. Pull request and CI gates

### Required automated gates

- formatting, linting, and unit tests;
- schema and business-rule contract tests;
- parsing for JSON and YAML assets;
- bundle validation for every deployable target;
- checks for secrets and forbidden production identifiers;
- dependency and security scanning appropriate to the project;
- changed-file ownership rules;
- optional deployment to an ephemeral test target followed by integration tests.

### Required review questions

- Is the business contract clear and backward-compatible?
- Are catalog, schema, warehouse, identity, and schedule environment-safe?
- Can a retry duplicate, skip, or corrupt data?
- Do joins change grain or measures change meaning?
- Are permissions least-privilege?
- Are dashboard or Genie workspace edits captured?
- Are tests independent enough to catch a shared implementation error?
- Is rollback realistic for data and for metadata?
- Are documentation and runbooks updated?

Do not treat bundle validation as an integration test. It validates configuration
and references, not business results or live permissions.

## 5. Deployment and promotion

### Continuous integration

On every pull request:

1. install pinned dependencies;
2. run local tests and asset validation;
3. validate all bundle targets;
4. optionally deploy to an isolated test target;
5. run smoke and reconciliation tests;
6. publish evidence to the pull request.

### Continuous delivery

On merge or release:

1. identify the immutable commit SHA;
2. deploy that commit to test;
3. run integration, reconciliation, security, and acceptance tests;
4. require production approval;
5. deploy the same commit to production with production variables;
6. run post-deploy smoke tests in dependency order;
7. publish dashboards or apply workspace-only settings where required;
8. observe the first production run;
9. record commit, target, deployment identity, resource IDs, job runs, test
   evidence, approver, and time.

Use the CI/CD identity for production deployment so ownership and permissions do
not depend on an employee's account.

### Project dependency order

1. deploy bundle code and Job resources;
2. run historical data publication when initializing;
3. create and reconcile the metric view;
4. create or update the Genie Space and run benchmarks;
5. deploy, test, and publish the dashboard;
6. enable the daily schedule.

## 6. Workspace editing and drift

UI authoring is valid when the product is UI-first, but it creates a round-trip
obligation:

1. start from a clean branch and known deployed revision;
2. make one logical set of UI changes;
3. export or generate the definition immediately;
4. inspect semantic and environment-specific differences;
5. run tests and commit;
6. redeploy from Git before publishing production.

Detect drift by periodically exporting supported assets and comparing them with
the deployed commit. Also compare resource configuration through APIs or system
tables where practical. A zero Git diff does not prove that permissions,
schedules, published revisions, or workspace-only configuration match.

For this project:

- dashboard UI changes round-trip with
  `databricks bundle generate dashboard --resource claims_explorer --force`;
- the metric view is recreated from Python-generated YAML;
- the Genie JSON is portable configuration, but Space IDs, monitor history, and
  permissions remain operational state;
- the daily schedule is intentionally paused by default and enabled by a deploy
  variable only after baseline validation.

## 7. Rollback and recovery

Metadata rollback and data rollback are different:

- **Code/resources:** deploy the last known-good commit.
- **Dashboard:** deploy the prior `.lvdash.json`, then publish it.
- **Genie:** reapply the prior definition and rerun benchmarks; preserve incident
  evidence from Monitor.
- **Metric view:** recreate the prior YAML, then reconcile downstream results.
- **Delta data:** use the pipeline's documented replay, restore, clone, or table
  history procedure. Do not assume a code rollback reverses data already written.
- **Checkpointed pipeline:** stop scheduling and reconcile state with published
  intervals before modifying or restoring the checkpoint.

Test rollback in non-production. A rollback procedure that has never been run is
an assumption.

## 8. Maintenance

### Weekly

- review failed deployments and production runs;
- confirm scheduled state and deployed revision;
- resolve workspace drift and uncommitted UI changes.

### Monthly

- review dependencies, CLI and runtime support, cost, permissions, unused
  resources, stale branches, and environment parity;
- verify production resource ownership is non-personal;
- sample a deployment record and trace it back to a commit and tests.

### Quarterly

- rehearse rollback or disaster recovery;
- review code owners, service principals, secret rotation, and break-glass access;
- archive obsolete assets and update consumer inventories;
- reassess whether custom Jobs code, declarative pipelines, SQL, or another
  pattern remains the best implementation.

## Project command sequence

```bash
python -m unittest discover -s tests
databricks bundle validate -t dev
databricks bundle deploy -t dev
databricks bundle run -t dev dental_claims_historical
databricks bundle open -t dev claims_explorer
```

Before treating this as production-ready, add test and production targets,
production authentication, automated CI, alert destinations, and a release
record.

## Exit checklist

- [ ] Git authority and workspace-only state are documented per asset.
- [ ] Dev, test, and production targets are isolated and parameterized.
- [ ] Protected branches, reviewers, CI checks, and production approval exist.
- [ ] CI/CD uses non-personal authentication and no secrets are committed.
- [ ] UI round-trip and drift procedures are proven.
- [ ] Deployment records map resources to commits.
- [ ] Data and metadata rollback procedures are tested.

## Official references

- [Declarative Automation Bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/)
- [Databricks CI/CD](https://docs.databricks.com/aws/en/dev-tools/ci-cd)
- [CI/CD best practices](https://docs.databricks.com/aws/en/dev-tools/ci-cd/best-practices)
- [Bundle FAQs](https://docs.databricks.com/aws/en/dev-tools/bundles/faqs)
