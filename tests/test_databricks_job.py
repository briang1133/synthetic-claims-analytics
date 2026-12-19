import json
import importlib.util
import unittest
from datetime import date
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "databricks"
    / "dental_claims_job.py"
)
DASHBOARD_PATH = (
    Path(__file__).resolve().parents[1]
    / "databricks"
    / "claims_explorer.lvdash.json"
)
SPEC = importlib.util.spec_from_file_location(
    "dental_claims_job", MODULE_PATH
)
DATABRICKS_JOB = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DATABRICKS_JOB)


class DatabricksJobTests(unittest.TestCase):
    def test_three_year_range_starts_after_anniversary(self):
        self.assertEqual(
            DATABRICKS_JOB._three_year_start(date(2026, 7, 1), 3),
            date(2023, 7, 2),
        )

    def test_three_year_range_handles_leap_day(self):
        self.assertEqual(
            DATABRICKS_JOB._three_year_start(date(2024, 2, 29), 3),
            date(2021, 3, 1),
        )

    def test_catalog_identifiers_are_restricted(self):
        self.assertEqual(
            DATABRICKS_JOB._identifier("dental_claims"),
            "dental_claims",
        )
        with self.assertRaises(ValueError):
            DATABRICKS_JOB._identifier("workspace; DROP SCHEMA")

    def test_metric_view_preserves_rejection_denial_semantics(self):
        definition = DATABRICKS_JOB._metric_view_yaml(
            "workspace", "dental_claims"
        )
        self.assertIn("name: initial_rejection_rate", definition)
        self.assertIn("name: denial_rate", definition)
        self.assertIn("name: combined_adverse_claim_rate", definition)
        self.assertIn(
            "source: workspace.dental_claims.fact_claim", definition
        )
        self.assertIn(
            "source.claim_status IN ('paid', 'partially_paid', 'denied')",
            definition,
        )

    def test_metric_view_is_read_from_its_yaml_file(self):
        definition = DATABRICKS_JOB._metric_view_yaml(
            "workspace", "dental_claims"
        )
        self.assertTrue(definition.startswith("version: 1.1\n"))
        self.assertNotIn("# claims_trend_metrics", definition)

    def test_metric_view_points_at_another_catalog_and_schema(self):
        definition = DATABRICKS_JOB._metric_view_yaml("main", "claims")
        self.assertIn("source: main.claims.fact_claim", definition)
        self.assertIn("source: main.claims.dim_organization", definition)
        self.assertNotIn("workspace.dental_claims", definition)
        with self.assertRaises(ValueError):
            DATABRICKS_JOB._metric_view_yaml("main; DROP", "claims")

    def test_metric_view_has_clearinghouse_lag_measures(self):
        definition = DATABRICKS_JOB._metric_view_yaml(
            "workspace", "dental_claims"
        )
        for name in [
            "clearinghouse_received_month",
            "payer_submission_month",
            "payment_month",
            "average_days_service_to_received",
            "average_days_received_to_payer_submission",
            "average_days_payer_submission_to_payment",
            "average_days_service_to_payment",
            "auto_release_rate",
        ]:
            self.assertIn(f"name: {name}", definition)

    def test_claims_explorer_has_expected_pages_and_datasets(self):
        dashboard = json.loads(DASHBOARD_PATH.read_text())
        self.assertEqual(
            [page["displayName"] for page in dashboard["pages"]],
            [
                "Executive Summary",
                "DSO Analysis",
                "Independent Practices",
                "Global Filters",
            ],
        )
        datasets = {
            dataset["name"]: dataset for dataset in dashboard["datasets"]
        }
        self.assertIn("claims01", datasets)
        self.assertIn("share001", datasets)
        self.assertIn("topdso01", datasets)
        self.assertIn("topind01", datasets)
        dso_query = datasets["topdso01"].get("query") or "".join(
            datasets["topdso01"]["queryLines"]
        )
        independent_query = datasets["topind01"].get("query") or "".join(
            datasets["topind01"]["queryLines"]
        )
        self.assertIn(
            "o.organization_type = 'dso'",
            dso_query,
        )
        self.assertIn(
            "o.organization_type = 'practice'",
            independent_query,
        )

    def test_claims_explorer_references_only_declared_datasets(self):
        dashboard = json.loads(DASHBOARD_PATH.read_text())
        declared = {dataset["name"] for dataset in dashboard["datasets"]}
        referenced = {
            query["query"]["datasetName"]
            for page in dashboard["pages"]
            for item in page["layout"]
            for query in item["widget"].get("queries", [])
        }
        self.assertLessEqual(referenced, declared)


if __name__ == "__main__":
    unittest.main()
