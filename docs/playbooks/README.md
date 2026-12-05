# Databricks asset playbooks

These playbooks turn this repository into a repeatable delivery pattern for
Databricks data and analytics assets. They cover the full lifecycle: preparation,
build, QA, documentation, deployment, and maintenance.

## Playbooks

1. [Data pipeline](data-pipeline.md)
2. [Unity Catalog metric view](metric-view.md)
3. [Genie Space](genie-space.md)
4. [AI/BI dashboard](dashboard.md)
5. [Databricks with version control](version-control.md)

## How the assets fit together

```text
Generator and orchestration
          |
          v
Unity Catalog Delta tables
          |
          v
Unity Catalog metric view
        /   \
       v     v
Genie Space  AI/BI dashboard
```

Build and release in that order. A downstream asset is not ready merely because
it renders: its upstream contracts, permissions, and production data must also
be ready.

## Shared delivery gates

Every asset should pass these gates:

| Gate | Required evidence |
|---|---|
| Design | Owner, users, business purpose, dependencies, grain, security model, and success criteria |
| Build | Definition stored in Git where the product supports it; environment-specific values parameterized |
| QA | Automated checks plus a documented human acceptance test |
| Documentation | Purpose, owner, inputs, outputs, definitions, permissions, operating procedure, and known limits |
| Deploy | Reviewed commit, successful validation, non-production test, controlled production promotion |
| Operate | Monitoring, alert route, runbook, change log, review cadence, and deprecation plan |

## Definition of done

An asset is done when:

- its business result and technical behavior are both accepted;
- another person can deploy it from the repository;
- no production identifier, credential, or secret is embedded in source;
- permissions follow least privilege and have been tested as a consumer;
- failure, recovery, and rollback procedures are documented;
- monitoring has an owner and an actionable threshold;
- the deployed revision can be traced to a Git commit.

## Project example

This repository implements the pattern with:

- bundle configuration in `databricks.yml`;
- job resources in `resources/dental_claims_jobs.yml`;
- the job entry point in `databricks/dental_claims_job.py`;
- the dashboard resource in `resources/claims_explorer_dashboard.yml`;
- the dashboard definition in `databricks/claims_explorer.lvdash.json`;
- the Genie definition in `databricks/dental_claims.geniespace.json`;
- local and asset-level tests in `tests/`.

The project uses a Lakeflow Job to run custom Python. It is a data pipeline in
the general engineering sense, but it is not currently a Lakeflow Spark
Declarative Pipeline. That distinction matters when choosing quality,
monitoring, and deployment features.

## Official references

- [Declarative Automation Bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/)
- [Databricks CI/CD best practices](https://docs.databricks.com/aws/en/dev-tools/ci-cd/best-practices)
- [Unity Catalog metric views](https://docs.databricks.com/aws/en/business-semantics/metric-views)
- [Create and manage a Genie Space](https://docs.databricks.com/aws/en/genie/set-up)
- [AI/BI dashboards](https://docs.databricks.com/aws/en/dashboards/)
