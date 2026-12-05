import unittest
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from clearinghouse_data_generator import (
    CLAIM_DENIAL_REASONS,
    CLAIM_REJECTION_REASONS,
    CONFIG,
    apply_organization_scale,
    build_historical_state,
    build_provider_lookup,
    claim_risk_probabilities,
    generate_addresses,
    generate_affiliations,
    generate_claim_lifecycles,
    generate_clients,
    generate_practices,
    generate_practitioners,
    iter_month_windows,
    payer_assignment_probabilities,
    run_daily_generation,
    sample_clearinghouse_stage,
    sample_receipt_lag_days,
    validate_claim_lifecycles,
)


class ClaimLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = CONFIG.copy()
        config.update({
            "start_date": "2024-01-01",
            "end_date": "2024-02-29",
            "num_solo_practices": 2,
            "num_small_group_practices": 1,
            "num_medium_group_practices": 1,
            "num_small_dsos": 1,
            "num_medium_dsos": 0,
            "num_large_dsos": 0,
            "num_national_payers": 1,
            "num_regional_payers": 1,
            "num_small_payers": 1,
            "num_large_pms_vendors": 1,
            "num_medium_pms_vendors": 0,
            "num_small_pms_vendors": 0,
            "num_trading_partners": 1,
            "claim_sampling_rate": 0.003,
            "organization_churn_rate": 0.0,
        })
        rng = np.random.default_rng(42)

        internal_organizations = generate_clients(config, rng)
        practice_organizations = internal_organizations[
            internal_organizations["client_type"].isin(["practice", "dso"])
        ]
        location_count = practice_organizations["num_locations"].sum()
        addresses = generate_addresses(int(location_count * 1.3) + 20, rng)
        practices_internal, _ = generate_practices(
            practice_organizations, addresses, config, rng
        )
        practitioners, practitioner_map = generate_practitioners(
            practices_internal, config, rng
        )
        affiliations = generate_affiliations(
            practices_internal,
            practitioners,
            practitioner_map,
            config,
            rng,
            addresses,
        )
        patients, claims, transactions = generate_claim_lifecycles(
            internal_organizations,
            practices_internal,
            practitioners,
            affiliations,
            addresses,
            config,
            rng,
        )

        organizations = internal_organizations.rename(columns={
            "client_id": "organization_id",
            "client_name": "organization_name",
            "client_type": "organization_type",
            "client_subtype": "organization_subtype",
            "monthly_claim_volume_base": "estimated_monthly_claim_volume",
            "client_status": "status",
            "client_start_date": "start_date",
            "client_end_date": "end_date",
            "cancellation_reason": "exit_reason",
        })
        practices = practices_internal.rename(
            columns={"client_id": "organization_id"}
        )

        validate_claim_lifecycles(
            organizations,
            addresses,
            practices,
            practitioners,
            affiliations,
            patients,
            claims,
            transactions,
        )
        cls.claims = claims
        cls.transactions = transactions
        cls.config = config
        cls.organizations = organizations
        cls.addresses = addresses
        cls.practices = practices
        cls.practitioners = practitioners
        cls.affiliations = affiliations
        cls.patients = patients

    def test_claim_table_is_one_row_per_claim(self):
        self.assertFalse(self.claims["claim_id"].duplicated().any())

    def test_scale_retains_full_payer_catalog(self):
        config = CONFIG.copy()
        apply_organization_scale(config, 0.005)

        self.assertEqual(config["num_national_payers"], 6)
        self.assertEqual(config["num_regional_payers"], 18)
        self.assertEqual(config["num_small_payers"], 40)
        self.assertEqual(config["num_solo_practices"], 6)

    def test_payer_assignment_is_weighted_by_segment_and_within_segment(self):
        config = CONFIG.copy()
        config.update({
            "num_solo_practices": 0,
            "num_small_group_practices": 0,
            "num_medium_group_practices": 0,
            "num_small_dsos": 0,
            "num_medium_dsos": 0,
            "num_large_dsos": 0,
            "organization_churn_rate": 0.0,
        })
        payers = generate_clients(config, np.random.default_rng(7))
        payer_ids, probabilities = payer_assignment_probabilities(
            payers, config
        )
        probability_by_id = dict(zip(payer_ids, probabilities))
        payer_rows = payers[payers["client_type"] == "payer"]
        segment_totals = payer_rows.groupby("client_subtype")[
            "client_id"
        ].apply(
            lambda ids: sum(
                probability_by_id[payer_id] for payer_id in ids
            )
        )

        self.assertAlmostEqual(segment_totals["national_payer"], 0.72)
        self.assertAlmostEqual(segment_totals["regional_payer"], 0.23)
        self.assertAlmostEqual(segment_totals["small_payer"], 0.05)
        national_ids = payer_rows.loc[
            payer_rows["client_subtype"] == "national_payer", "client_id"
        ]
        national_probabilities = [
            probability_by_id[payer_id] for payer_id in national_ids
        ]
        self.assertGreater(
            national_probabilities[0], national_probabilities[-1]
        )

    def test_provider_lookup_accepts_open_ended_dates(self):
        affiliations = pd.DataFrame([{
            "practitioner_key": "PRV-1",
            "practice_id": "PRACTICE-1",
            "effective_date": "2024-01-01",
            "end_date": "9999-12-31",
        }])
        practices = pd.DataFrame([{
            "practice_key": "PRAC-1",
            "practice_id": "PRACTICE-1",
            "client_id": "ORG-1",
            "effective_date": "2024-01-01",
            "end_date": "9999-12-31",
        }])
        lookup = build_provider_lookup(affiliations, practices)
        self.assertIn("ORG-1", lookup)
        self.assertEqual(len(lookup["ORG-1"]), 1)

    def test_partial_first_month_is_included_and_prorated(self):
        windows = list(iter_month_windows(
            pd.Timestamp("2023-07-02"),
            pd.Timestamp("2023-08-15"),
        ))
        self.assertEqual(windows[0][0], pd.Timestamp("2023-07-02"))
        self.assertEqual(windows[0][1], pd.Timestamp("2023-07-31"))
        self.assertAlmostEqual(windows[0][2], 30 / 31)
        self.assertEqual(windows[1][0], pd.Timestamp("2023-08-01"))
        self.assertEqual(windows[1][1], pd.Timestamp("2023-08-15"))
        self.assertAlmostEqual(windows[1][2], 15 / 31)

    def test_every_claim_has_a_submission(self):
        event_types = self.transactions.groupby("claim_id")[
            "edi_transaction_type"
        ].agg(set)
        self.assertTrue(event_types.apply(lambda values: "837D" in values).all())

        finalized_claim_ids = self.claims.loc[
            ~self.claims["claim_status"].isin(
                ["pending", "held_at_clearinghouse"]
            ),
            "claim_id",
        ]
        finalized_event_types = event_types.reindex(finalized_claim_ids)
        self.assertTrue(
            finalized_event_types.apply(lambda values: "999" in values).all()
        )
        self.assertTrue(
            finalized_event_types.apply(lambda values: "277CA" in values).all()
        )

    def test_event_sequence_is_contiguous_and_chronological(self):
        for _, events in self.transactions.groupby("claim_id"):
            self.assertEqual(
                events["event_sequence"].tolist(),
                list(range(1, len(events) + 1)),
            )
            self.assertTrue(events["event_timestamp"].is_monotonic_increasing)

    def test_submission_count_matches_payer_837d_events(self):
        submissions = self.transactions[
            self.transactions["transaction_type"] == "claim_submission"
        ].groupby("claim_id").size()
        expected = self.claims.set_index("claim_id")["submission_count"]
        self.assertTrue(
            expected.eq(submissions.reindex(expected.index, fill_value=0)).all()
        )

    def test_every_claim_is_received_before_payer_submission(self):
        receipts = self.transactions[
            self.transactions["transaction_type"] == "clearinghouse_receipt"
        ]
        self.assertEqual(
            set(receipts["claim_id"]), set(self.claims["claim_id"])
        )
        submitted = self.claims.dropna(subset=["payer_submission_date"])
        self.assertTrue(
            (
                submitted["clearinghouse_received_date"]
                <= submitted["payer_submission_date"]
            ).all()
        )
        self.assertTrue(
            (
                self.claims["service_date"]
                <= self.claims["clearinghouse_received_date"]
            ).all()
        )

    def test_held_claims_have_not_reached_the_payer(self):
        held = self.claims[
            self.claims["claim_status"] == "held_at_clearinghouse"
        ]
        self.assertTrue(held["payer_submission_date"].isna().all())
        self.assertTrue(held["submission_count"].eq(0).all())
        self.assertTrue(held["clearinghouse_release_method"].isna().all())
        payer_events = self.transactions[
            self.transactions["claim_id"].isin(held["claim_id"])
            & self.transactions["transaction_type"].eq("claim_submission")
        ]
        self.assertTrue(payer_events.empty)

    def test_clearinghouse_hold_releases_by_correction_or_auto_release(self):
        rng = np.random.default_rng(3)
        received = pd.Timestamp("2024-03-01 10:00")
        stages = [
            sample_clearinghouse_stage(received, self.config, rng)
            for _ in range(4000)
        ]
        methods = {stage["release_method"] for stage in stages}
        self.assertEqual(
            methods,
            {"passed_edits", "corrected_by_provider", "auto_released"},
        )
        auto_release_days = self.config["clearinghouse_auto_release_days"]
        for stage in stages:
            days_held = (
                stage["payer_submission_time"].normalize()
                - received.normalize()
            ).days
            if stage["release_method"] == "auto_released":
                self.assertEqual(days_held, auto_release_days)
            elif stage["release_method"] == "corrected_by_provider":
                self.assertLess(days_held, auto_release_days)
                self.assertIsNotNone(stage["hold_reason"])
            else:
                self.assertIsNone(stage["hold_reason"])
                self.assertGreater(
                    stage["payer_submission_time"],
                    received + pd.Timedelta(minutes=15),
                )

    def test_receipt_lag_depends_on_practice(self):
        def median_lag(practice_id):
            rng = np.random.default_rng(11)
            return np.median([
                sample_receipt_lag_days(practice_id, self.config, rng)
                for _ in range(500)
            ])

        lags = [median_lag(f"PRACTICE-{index}") for index in range(20)]
        self.assertGreater(max(lags), min(lags) * 2)
        self.assertEqual(median_lag("PRACTICE-1"), median_lag("PRACTICE-1"))

    def test_auto_released_claims_carry_more_payer_risk(self):
        clean = claim_risk_probabilities(
            self.config, "D2391", "payer-1", "practice-1",
            True, True, False, "passed_edits",
        )
        auto_released = claim_risk_probabilities(
            self.config, "D2391", "payer-1", "practice-1",
            True, True, False, "auto_released",
        )
        self.assertGreater(auto_released[0], clean[0])
        self.assertGreater(auto_released[1], clean[1])

    def test_clearinghouse_billing_fields_are_absent(self):
        billing_fields = {
            "fee_per_transaction",
            "total_amount",
            "revenue_code",
            "accounting_system_id",
            "client_payment_type",
        }
        self.assertFalse(billing_fields.intersection(self.transactions.columns))

    def test_277ca_uses_valid_claim_level_acknowledgement_codes(self):
        acknowledgements = self.transactions[
            self.transactions["edi_transaction_type"] == "277CA"
        ]
        accepted = acknowledgements[acknowledgements["outcome"] == "accepted"]
        self.assertTrue(
            accepted["claim_status_category_code"].eq("A2").all()
        )
        self.assertTrue(accepted["claim_status_code"].eq("20").all())
        self.assertTrue(accepted["response_code"].eq("A2:20").all())

        allowed_rejections = {
            (
                reason["category_code"],
                reason["status_code"],
                reason["entity_identifier_code"],
            )
            for reason in CLAIM_REJECTION_REASONS
        }
        rejected = acknowledgements[
            acknowledgements["outcome"] == "rejected"
        ]
        actual_rejections = {
            (
                row["claim_status_category_code"],
                row["claim_status_code"],
                (
                    None if pd.isna(row["entity_identifier_code"])
                    else row["entity_identifier_code"]
                ),
            )
            for _, row in rejected.iterrows()
        }
        self.assertTrue(actual_rejections.issubset(allowed_rejections))
        self.assertFalse(rejected["response_code"].eq("A3:21").any())

    def test_277_pending_response_has_category_and_status(self):
        responses = self.transactions[
            self.transactions["edi_transaction_type"] == "277"
        ]
        self.assertTrue(
            responses["claim_status_category_code"].eq("P1").all()
        )
        self.assertTrue(responses["claim_status_code"].eq("20").all())
        self.assertTrue(responses["response_code"].eq("P1:20").all())

    def test_835_separates_payment_status_from_denial_reason(self):
        remittances = self.transactions[
            self.transactions["edi_transaction_type"] == "835"
        ]
        denied = remittances[remittances["outcome"] == "denied"]
        paid = remittances[
            remittances["outcome"].isin(["paid", "partially_paid"])
        ]

        self.assertTrue(denied["claim_payment_status_code"].eq("4").all())
        self.assertTrue(paid["claim_payment_status_code"].eq("1").all())
        self.assertTrue(
            denied["claim_adjustment_group_code"].notna().all()
        )
        self.assertTrue(
            denied["claim_adjustment_reason_code"].notna().all()
        )
        self.assertTrue(
            paid["claim_adjustment_reason_code"].isna().all()
        )

        allowed_denials = {
            (
                reason["group_code"],
                reason["reason_code"],
                reason["remark_code"],
            )
            for reason in CLAIM_DENIAL_REASONS
        }
        actual_denials = {
            (
                row["claim_adjustment_group_code"],
                row["claim_adjustment_reason_code"],
                (
                    None if pd.isna(row["remittance_advice_remark_code"])
                    else row["remittance_advice_remark_code"]
                ),
            )
            for _, row in denied.iterrows()
        }
        self.assertTrue(actual_denials.issubset(allowed_denials))

        remarks_required = denied[
            denied["claim_adjustment_reason_code"].isin(["16", "96", "252"])
        ]
        self.assertTrue(
            remarks_required["remittance_advice_remark_code"].notna().all()
        )

    def test_dental_procedure_context_changes_denial_risk(self):
        preventive_risk = claim_risk_probabilities(
            self.config,
            "D1110",
            "payer-1",
            "practice-1",
            True,
            True,
            True,
        )[1]
        periodontal_risk = claim_risk_probabilities(
            self.config,
            "D4341",
            "payer-1",
            "practice-1",
            True,
            True,
            False,
        )[1]
        self.assertGreater(periodontal_risk, preventive_risk)

    def test_historical_state_can_advance_one_day(self):
        with tempfile.TemporaryDirectory() as output_dir:
            tables = {
                "dim_address": self.addresses,
                "dim_organization": self.organizations,
                "dim_practice": self.practices,
                "dim_practitioner": self.practitioners,
                "dim_practitioner_affiliation": self.affiliations,
                "dim_patient": self.patients,
                "fact_claim": self.claims,
                "fact_claim_transaction": self.transactions,
            }
            for name, dataframe in tables.items():
                dataframe.to_csv(
                    Path(output_dir) / f"{name}.csv", index=False
                )

            config = self.config.copy()
            config.update({
                "output_dir": output_dir,
                "output_format": "csv",
            })
            state_path = Path(output_dir) / "generator_state.json"
            state = build_historical_state(
                self.claims, self.transactions, config
            )
            state_path.write_text(json.dumps(state))

            summary = run_daily_generation(config, None, state_path)
            updated_state = json.loads(state_path.read_text())
            expected_date = (
                pd.Timestamp(self.config["end_date"])
                + pd.Timedelta(days=1)
            ).strftime("%Y-%m-%d")

            self.assertEqual(summary["run_date"], expected_date)
            self.assertEqual(
                updated_state["last_run_date"], expected_date
            )
            updated_claims = pd.read_csv(
                Path(output_dir) / "fact_claim.csv"
            )
            updated_transactions = pd.read_csv(
                Path(output_dir) / "fact_claim_transaction.csv"
            )
            self.assertFalse(updated_claims["claim_id"].duplicated().any())
            new_claims = updated_claims[
                updated_claims["clearinghouse_received_date"]
                == expected_date
            ]
            self.assertTrue(
                (new_claims["service_date"] <= expected_date).all()
            )
            self.assertFalse(
                updated_transactions["transaction_id"].duplicated().any()
            )


if __name__ == "__main__":
    unittest.main()
