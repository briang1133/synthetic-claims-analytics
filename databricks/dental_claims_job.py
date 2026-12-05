#!/usr/bin/env python3
"""Databricks job entry point for the dental claims data generator."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


TABLES = (
    "dim_address",
    "dim_organization",
    "dim_practice",
    "dim_practitioner",
    "dim_practitioner_affiliation",
    "dim_patient",
    "fact_claim",
    "fact_claim_transaction",
)

DAILY_TABLES = (
    "dim_patient",
    "fact_claim",
    "fact_claim_transaction",
)

DATE_COLUMNS = {
    "start_date",
    "end_date",
    "effective_date",
    "coverage_start_date",
    "coverage_end_date",
    "date_of_birth",
    "service_date",
    "clearinghouse_received_date",
    "payer_submission_date",
    "final_adjudication_date",
}

TIMESTAMP_COLUMNS = {"event_timestamp"}

INTEGER_COLUMNS = {
    "estimated_monthly_claim_volume",
    "num_locations",
    "event_sequence",
    "revision_number",
    "submission_count",
    "procedure_count",
    "days_service_to_received",
    "days_received_to_payer_submission",
    "days_to_adjudication",
    "days_service_to_adjudication",
}

DOUBLE_COLUMNS = {
    "billed_amount",
    "allowed_amount",
    "paid_amount",
    "patient_responsibility_amount",
    "response_time_hours",
    "adjustment_amount",
}

BOOLEAN_COLUMNS = {"is_current", "has_attachment"}

TABLE_COMMENTS = {
    "dim_address": "Synthetic dental service and practice addresses.",
    "dim_organization": (
        "Synthetic practices, DSOs, payers, PMS vendors, trading partners, "
        "and the clearinghouse."
    ),
    "dim_practice": "Synthetic SCD Type 2 dental practice dimension.",
    "dim_practitioner": "Synthetic individual dental practitioners.",
    "dim_practitioner_affiliation": (
        "Dated synthetic practitioner-to-practice affiliations."
    ),
    "dim_patient": "Synthetic patients and dental coverage identifiers.",
    "fact_claim": "One row per synthetic dental claim.",
    "fact_claim_transaction": (
        "One row per synthetic EDI event in a dental claim lifecycle."
    ),
}


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid Unity Catalog identifier: {value!r}")
    return value


def _generator_path(explicit_path: str | None = None) -> Path:
    if explicit_path:
        path = Path(explicit_path)
    else:
        module_path = globals().get("__file__")
        if not module_path:
            raise RuntimeError(
                "Generator path is unavailable; pass --generator-file."
            )
        path = (
            Path(module_path).resolve().parent.parent
            / "clearinghouse_data_generator.py"
        )
    if not path.exists():
        raise FileNotFoundError(f"Generator source was not deployed: {path}")
    return path


def _run_generator(
    arguments: list[str], generator_file: str | None = None
) -> None:
    command = [
        sys.executable,
        str(_generator_path(generator_file)),
        *arguments,
    ]
    subprocess.run(command, check=True)


def _three_year_start(end_date: date, years: int) -> date:
    try:
        anniversary = end_date.replace(year=end_date.year - years)
    except ValueError:
        anniversary = end_date.replace(
            year=end_date.year - years, month=2, day=28
        )
    return anniversary + timedelta(days=1)


def _spark_session():
    from pyspark.sql import SparkSession

    return SparkSession.builder.getOrCreate()


def _initialize_storage(spark, catalog: str, schema: str, volume: str) -> Path:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}`")
    spark.sql(
        f"CREATE VOLUME IF NOT EXISTS `{catalog}`.`{schema}`.`{volume}`"
    )
    raw_path = Path("/Volumes") / catalog / schema / volume / "generator"
    raw_path.mkdir(parents=True, exist_ok=True)
    return raw_path


def _typed_dataframe(spark, path: Path):
    from pyspark.sql import functions as F

    dataframe = spark.read.parquet(str(path))
    expressions = []
    for column in dataframe.columns:
        reference = F.col(column)
        if column in DATE_COLUMNS:
            expressions.append(reference.cast("date").alias(column))
        elif column in TIMESTAMP_COLUMNS:
            expressions.append(reference.cast("timestamp").alias(column))
        elif column in INTEGER_COLUMNS:
            expressions.append(reference.cast("long").alias(column))
        elif column in DOUBLE_COLUMNS:
            expressions.append(reference.cast("double").alias(column))
        elif column in BOOLEAN_COLUMNS:
            expressions.append(reference.cast("boolean").alias(column))
        else:
            expressions.append(reference.cast("string").alias(column))
    return dataframe.select(*expressions)


def _publish_delta_tables(
    spark,
    raw_path: Path,
    catalog: str,
    schema: str,
    table_names: tuple[str, ...],
) -> None:
    for table_name in table_names:
        source = raw_path / f"{table_name}.parquet"
        if not source.exists():
            raise FileNotFoundError(f"Expected generator output is missing: {source}")
        dataframe = _typed_dataframe(spark, source)
        target = f"`{catalog}`.`{schema}`.`{table_name}`"
        (
            dataframe.write.format("delta")
            .mode("overwrite")
            .option("overwriteSchema", "true")
            .saveAsTable(target)
        )
        comment = TABLE_COMMENTS[table_name].replace("'", "''")
        spark.sql(f"COMMENT ON TABLE {target} IS '{comment}'")
        print(f"Published {target}")


def _historical(args, spark, raw_path: Path) -> None:
    state_path = raw_path / "generator_state.json"
    if state_path.exists() and not args.reset:
        missing_outputs = [
            table_name
            for table_name in TABLES
            if not (raw_path / f"{table_name}.parquet").exists()
        ]
        if missing_outputs:
            raise RuntimeError(
                "Historical state exists but output files are missing for: "
                f"{', '.join(missing_outputs)}. Inspect the volume before "
                "using --reset."
            )
        print(
            "Historical checkpoint already exists; republishing its Delta "
            "tables without regenerating data."
        )
        _publish_delta_tables(
            spark, raw_path, args.catalog, args.schema, TABLES
        )
        return
    if args.reset:
        for table_name in TABLES:
            (raw_path / f"{table_name}.parquet").unlink(missing_ok=True)
        state_path.unlink(missing_ok=True)

    completed_through = (
        datetime.now(ZoneInfo(args.timezone)).date() - timedelta(days=1)
    )
    start_date = _three_year_start(completed_through, args.history_years)
    print(
        f"Generating historical data from {start_date} through "
        f"{completed_through}"
    )
    _run_generator(
        [
            "--mode",
            "historical",
            "--start-date",
            start_date.isoformat(),
            "--end-date",
            completed_through.isoformat(),
            "--scale",
            str(args.scale),
            "--claim-sampling-rate",
            str(args.claim_sampling_rate),
            "--format",
            "parquet",
            "--output-dir",
            str(raw_path),
            "--state-file",
            str(state_path),
        ],
        args.generator_file,
    )
    _publish_delta_tables(
        spark, raw_path, args.catalog, args.schema, TABLES
    )


def _daily(args, spark, raw_path: Path) -> None:
    state_path = raw_path / "generator_state.json"
    if not state_path.exists():
        raise RuntimeError(
            "No historical state exists. Run the three-year backfill job first."
        )

    completed_through = (
        datetime.now(ZoneInfo(args.timezone)).date() - timedelta(days=1)
    )
    generated_dates: list[str] = []
    while len(generated_dates) < args.max_catchup_days:
        state = json.loads(state_path.read_text())
        next_date = date.fromisoformat(state["last_run_date"]) + timedelta(days=1)
        if next_date > completed_through:
            break
        _run_generator(
            [
                "--mode",
                "daily",
                "--run-date",
                next_date.isoformat(),
                "--format",
                "parquet",
                "--output-dir",
                str(raw_path),
                "--state-file",
                str(state_path),
            ],
            args.generator_file,
        )
        generated_dates.append(next_date.isoformat())

    _publish_delta_tables(
        spark, raw_path, args.catalog, args.schema, DAILY_TABLES
    )
    if generated_dates:
        print(f"Generated dates: {', '.join(generated_dates)}")
    else:
        print(f"Data is already current through {completed_through}")

    state = json.loads(state_path.read_text())
    remaining_days = (
        completed_through - date.fromisoformat(state["last_run_date"])
    ).days
    if remaining_days > 0:
        raise RuntimeError(
            f"{remaining_days} catch-up day(s) remain. Run the daily job again "
            "or increase --max-catchup-days."
        )


def _metric_view_yaml(catalog: str, schema: str) -> str:
    source = f"{catalog}.{schema}"
    return f"""version: 1.1
comment: Claims trend metrics with separate pre-adjudication rejection and final denial definitions.
source: {source}.fact_claim
joins:
  - name: payer
    source: {source}.dim_organization
    on: source.payer_organization_id = payer.organization_id
  - name: submitter
    source: {source}.dim_organization
    on: source.submitting_organization_id = submitter.organization_id
  - name: patient
    source: {source}.dim_patient
    on: source.patient_key = patient.patient_key
  - name: practitioner
    source: {source}.dim_practitioner
    on: source.performing_practitioner_key = practitioner.practitioner_key
fields:
  - name: service_date
    expr: source.service_date
    comment: Date dental care was provided.
  - name: service_month
    expr: DATE_TRUNC('MONTH', source.service_date)
    comment: Calendar month of service.
  - name: service_year
    expr: YEAR(source.service_date)
    comment: Calendar year of service.
  - name: clearinghouse_received_date
    expr: source.clearinghouse_received_date
    comment: Date the practice transmitted the claim to the clearinghouse.
  - name: clearinghouse_received_month
    expr: DATE_TRUNC('MONTH', source.clearinghouse_received_date)
    comment: Calendar month the clearinghouse received the claim.
  - name: payer_submission_date
    expr: source.payer_submission_date
    comment: Date the clearinghouse first sent the claim to the payer; null while held at the clearinghouse.
  - name: payer_submission_month
    expr: DATE_TRUNC('MONTH', source.payer_submission_date)
    comment: Calendar month the claim was first sent to the payer.
  - name: payment_date
    expr: CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.final_adjudication_date END
    comment: Date of the paying 835 remittance; null for denied, rejected, pending, and held claims.
  - name: payment_month
    expr: DATE_TRUNC('MONTH', CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.final_adjudication_date END)
    comment: Calendar month of payment. Slice payment-lag measures by service_month or payment_month.
  - name: clearinghouse_release_method
    expr: source.clearinghouse_release_method
    comment: passed_edits, corrected_by_provider, or auto_released after the clearinghouse hold window; null while held.
  - name: clearinghouse_hold_reason
    expr: source.clearinghouse_hold_reason
    comment: Business category of the clearinghouse front-end edit that held the claim.
  - name: claim_status
    expr: source.claim_status
    comment: Current lifecycle status; held_at_clearinghouse has not reached the payer, rejected is pre-adjudication, and denied is final payer adjudication.
  - name: adverse_outcome_type
    expr: |
      CASE
        WHEN source.initial_rejection_category IS NOT NULL AND source.claim_status = 'denied'
          THEN 'rejected_then_denied'
        WHEN source.initial_rejection_category IS NOT NULL THEN 'initially_rejected'
        WHEN source.claim_status = 'denied' THEN 'denied'
        ELSE 'none'
      END
    comment: Separates initial rejection, final denial, and claims that experienced both.
  - name: initial_rejection_category
    expr: source.initial_rejection_category
    comment: Business category from the first rejected 277CA; remains populated after correction.
  - name: denial_reason_category
    expr: source.denial_reason_category
    comment: Business category for a final 835 denial.
  - name: denial_reason_code
    expr: source.denial_reason_code
    comment: X12 Claim Adjustment Reason Code for a final denial.
  - name: denial_adjustment_group_code
    expr: source.denial_adjustment_group_code
    comment: X12 adjustment group assigning denied-balance responsibility.
  - name: primary_cdt_code
    expr: source.primary_cdt_code
    comment: Representative CDT procedure code for the claim.
  - name: has_attachment
    expr: source.has_attachment
    comment: Whether the claim lifecycle includes or schedules a 275 attachment.
  - name: payer_name
    expr: payer.organization_name
    comment: Adjudicating dental payer.
  - name: payer_size_tier
    expr: payer.size_tier
    comment: Synthetic payer size segment.
  - name: submitting_organization_name
    expr: submitter.organization_name
    comment: Practice or DSO that submitted the claim.
  - name: submitting_organization_type
    expr: submitter.organization_type
    comment: Practice or DSO.
  - name: patient_state
    expr: patient.state
    comment: Synthetic patient and service state.
  - name: practitioner_specialty
    expr: practitioner.specialty
    comment: Performing practitioner's dental specialty.
measures:
  - name: claim_count
    expr: COUNT(1)
    comment: Number of claims at claim grain.
  - name: adjudicated_claim_count
    expr: SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid', 'denied') THEN 1 ELSE 0 END)
    comment: Claims with a final payer adjudication.
  - name: initial_rejection_count
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL THEN 1 ELSE 0 END)
    comment: Claims whose first 277CA acknowledgement was rejected, including later corrections.
  - name: initial_rejection_rate
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    comment: Initially rejected claims divided by all claims.
  - name: denial_count
    expr: SUM(CASE WHEN source.claim_status = 'denied' THEN 1 ELSE 0 END)
    comment: Claims with a final denied 835 adjudication.
  - name: denial_rate
    expr: SUM(CASE WHEN source.claim_status = 'denied' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid', 'denied') THEN 1 ELSE 0 END), 0)
    comment: Final denials divided by adjudicated claims; rejected and pending claims are excluded from the denominator.
  - name: combined_adverse_claim_count
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL OR source.claim_status = 'denied' THEN 1 ELSE 0 END)
    comment: Distinct claims with an initial rejection, a final denial, or both.
  - name: combined_adverse_claim_rate
    expr: SUM(CASE WHEN source.initial_rejection_category IS NOT NULL OR source.claim_status = 'denied' THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    comment: Distinct claims with any rejection or denial divided by all claims.
  - name: resubmission_rate
    expr: SUM(CASE WHEN source.submission_count > 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    comment: Claims with more than one 837D submission divided by all claims.
  - name: clean_submission_rate
    expr: SUM(CASE WHEN source.submission_count = 1 AND source.initial_rejection_category IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    comment: Claims accepted without correction divided by all claims.
  - name: average_days_to_adjudication
    expr: AVG(source.days_to_adjudication)
    comment: Average days from payer submission to final payer decision, including denials.
  - name: average_days_service_to_received
    expr: AVG(source.days_service_to_received)
    comment: Average days from service to clearinghouse receipt; reflects chart sign-off and RCM review at the practice.
  - name: median_days_service_to_received
    expr: MEDIAN(source.days_service_to_received)
    comment: Median days from service to clearinghouse receipt.
  - name: average_days_received_to_payer_submission
    expr: AVG(source.days_received_to_payer_submission)
    comment: Average days the clearinghouse held a claim before sending it to the payer; excludes claims still held.
  - name: average_days_service_to_payer_submission
    expr: AVG(DATEDIFF(source.payer_submission_date, source.service_date))
    comment: Average days from service to first payer submission; excludes claims still held.
  - name: payment_count
    expr: SUM(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN 1 ELSE 0 END)
    comment: Claims with a paying 835 remittance.
  - name: average_days_payer_submission_to_payment
    expr: AVG(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_to_adjudication END)
    comment: Average days from payer submission to payment for paid claims. Slice by service_month or payment_month; payer_submission_month understates lag for recent months.
  - name: average_days_service_to_payment
    expr: AVG(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_service_to_adjudication END)
    comment: Average days from service to payment for paid claims. Slice by service_month or payment_month.
  - name: median_days_service_to_payment
    expr: MEDIAN(CASE WHEN source.claim_status IN ('paid', 'partially_paid') THEN source.days_service_to_adjudication END)
    comment: Median days from service to payment for paid claims.
  - name: clearinghouse_hold_count
    expr: SUM(CASE WHEN source.clearinghouse_hold_reason IS NOT NULL THEN 1 ELSE 0 END)
    comment: Claims that failed a clearinghouse front-end edit.
  - name: clearinghouse_hold_rate
    expr: SUM(CASE WHEN source.clearinghouse_hold_reason IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(1), 0)
    comment: Claims held by a clearinghouse edit divided by all received claims.
  - name: auto_release_count
    expr: SUM(CASE WHEN source.clearinghouse_release_method = 'auto_released' THEN 1 ELSE 0 END)
    comment: Held claims the provider never corrected, sent to the payer by the clearinghouse auto-release rule.
  - name: auto_release_rate
    expr: SUM(CASE WHEN source.clearinghouse_release_method = 'auto_released' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN source.clearinghouse_release_method IN ('corrected_by_provider', 'auto_released') THEN 1 ELSE 0 END), 0)
    comment: Auto-released claims divided by held claims that have been released.
  - name: held_at_clearinghouse_count
    expr: SUM(CASE WHEN source.claim_status = 'held_at_clearinghouse' THEN 1 ELSE 0 END)
    comment: Claims currently held at the clearinghouse awaiting correction or auto-release.
  - name: total_billed_amount
    expr: SUM(source.billed_amount)
    comment: Total provider charges.
  - name: total_allowed_amount
    expr: SUM(source.allowed_amount)
    comment: Total payer-allowed amount.
  - name: total_paid_amount
    expr: SUM(source.paid_amount)
    comment: Total payer-paid amount.
"""


def _create_metric_view(args, spark) -> None:
    yaml_definition = _metric_view_yaml(args.catalog, args.schema)
    target = (
        f"`{args.catalog}`.`{args.schema}`.`claims_trend_metrics`"
    )
    spark.sql(
        f"CREATE OR REPLACE VIEW {target} WITH METRICS LANGUAGE YAML AS "
        f"$$\n{yaml_definition}\n$$"
    )
    print(f"Created metric view {target}")


def _parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=("historical", "daily", "metric-view"), required=True
    )
    parser.add_argument("--catalog", default="workspace")
    parser.add_argument("--schema", default="dental_claims")
    parser.add_argument("--volume", default="generator_state")
    parser.add_argument("--timezone", default="America/Chicago")
    parser.add_argument("--generator-file")
    parser.add_argument("--history-years", type=int, default=3)
    parser.add_argument("--scale", type=float, default=0.05)
    parser.add_argument("--claim-sampling-rate", type=float, default=0.01)
    parser.add_argument("--max-catchup-days", type=int, default=7)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    args.catalog = _identifier(args.catalog)
    args.schema = _identifier(args.schema)
    args.volume = _identifier(args.volume)
    if args.history_years < 1:
        parser.error("--history-years must be at least 1")
    if args.scale <= 0:
        parser.error("--scale must be greater than 0")
    if not 0 < args.claim_sampling_rate <= 1:
        parser.error("--claim-sampling-rate must be greater than 0 and at most 1")
    if args.max_catchup_days < 1:
        parser.error("--max-catchup-days must be at least 1")
    ZoneInfo(args.timezone)
    return args


def main() -> None:
    args = _parse_args()
    spark = _spark_session()
    raw_path = _initialize_storage(
        spark, args.catalog, args.schema, args.volume
    )
    if args.mode == "historical":
        _historical(args, spark, raw_path)
    elif args.mode == "daily":
        _daily(args, spark, raw_path)
    else:
        _create_metric_view(args, spark)


if __name__ == "__main__":
    main()
