# Setup

## Requirements

- [uv](https://docs.astral.sh/uv/)

uv installs Python 3.12 and the dependencies in `pyproject.toml`. Versions are
constrained to match Databricks serverless environment version 4, and
`databricks-connect` is installed as a dev dependency.

## Install

```bash
uv sync
```

## Generate a test dataset

```bash
make test
```

This writes eight data files and one state file to `output/test`:

```text
dim_address.csv
dim_organization.csv
dim_practice.csv
dim_practitioner.csv
dim_practitioner_affiliation.csv
dim_patient.csv
fact_claim.csv
fact_claim_transaction.csv
generator_state.json
```

## Adjust output size

`CLAIM_SAMPLING_RATE` controls the percentage of estimated claims materialized
as individual claim rows. It does not change the claim or transaction-event
grain.

```bash
make small \
  CLAIM_SAMPLING_RATE=0.02 \
  ORGANIZATION_CHURN_RATE=0.12
```

Generate Parquet instead of CSV:

```bash
make parquet
```

## Load with pandas

```python
import pandas as pd

claims = pd.read_csv("output/test/fact_claim.csv")
events = pd.read_csv(
    "output/test/fact_claim_transaction.csv",
    parse_dates=["event_timestamp"],
)
organizations = pd.read_csv("output/test/dim_organization.csv")
```

Join one claim to its lifecycle:

```python
claim_id = claims.iloc[0]["claim_id"]
lifecycle = (
    events[events["claim_id"] == claim_id]
    .sort_values("event_sequence")
)
```

## Run the analysis notebooks

The notebooks use `output/medium` by default. Override the location with
`DENTAL_DATA_DIR`:

```bash
DENTAL_DATA_DIR=output/test \
  uv run --with jupyter jupyter notebook notebooks/01_exploration.ipynb
```

The SQL DDL for all eight tables is available in `schema.sql`.

## Append daily activity

After a historical run, append the next sequential day with:

```bash
make daily
```

For an explicit date check:

```bash
make daily RUN_DATE=2026-01-01
```

The state file preserves pending lifecycles and historical trend parameters.
Back it up with the generated tables; daily mode requires both.
