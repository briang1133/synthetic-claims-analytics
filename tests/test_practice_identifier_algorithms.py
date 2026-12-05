import unittest

import pandas as pd


def claim_identifier_edges(
    claims,
    practices,
    organizations,
    practitioners,
    addresses,
):
    edges = claims.merge(
        practices[[
            "practice_key",
            "practice_name",
            "npi_type2",
        ]],
        left_on="submitting_practice_key",
        right_on="practice_key",
    )
    edges = edges.merge(
        organizations[[
            "organization_id",
            "organization_type",
            "organization_subtype",
            "size_tier",
        ]],
        left_on="submitting_organization_id",
        right_on="organization_id",
    )
    edges = edges.merge(
        practitioners[[
            "practitioner_key",
            "npi_type1",
            "specialty",
        ]],
        left_on="performing_practitioner_key",
        right_on="practitioner_key",
    )
    edges = edges.merge(
        addresses[["address_key", "state"]],
        left_on="service_address_key",
        right_on="address_key",
    )
    return edges.rename(columns={
        "npi_type2": "billing_npi",
        "npi_type1": "rendering_npi",
        "specialty": "rendering_specialty",
        "state": "service_state",
    })[[
        "claim_id",
        "service_date",
        "submitting_organization_id",
        "organization_type",
        "organization_subtype",
        "size_tier",
        "submitting_practice_id",
        "submitting_practice_key",
        "practice_name",
        "billing_npi",
        "performing_practitioner_key",
        "rendering_npi",
        "rendering_specialty",
        "service_address_key",
        "service_state",
        "payer_organization_id",
        "primary_cdt_code",
        "billed_amount",
        "allowed_amount",
        "paid_amount",
    ]]


def parent_organization_features(edges):
    return edges.groupby("submitting_organization_id").agg(
        observed_parent_type=("organization_type", "max"),
        observed_parent_subtype=("organization_subtype", "max"),
        observed_size_tier=("size_tier", "max"),
        claim_count=("claim_id", "count"),
        practice_count=("submitting_practice_id", "nunique"),
        rendering_provider_count=("rendering_npi", "nunique"),
        billing_npi_count=("billing_npi", "nunique"),
        service_location_count=("service_address_key", "nunique"),
        service_state_count=("service_state", "nunique"),
        payer_count=("payer_organization_id", "nunique"),
        billed_amount=("billed_amount", "sum"),
        paid_amount=("paid_amount", "sum"),
        first_service_date=("service_date", "min"),
        last_service_date=("service_date", "max"),
    ).reset_index().rename(columns={
        "submitting_organization_id": "parent_organization_id"
    })


def infer_practice_types(features):
    inferred = features.copy()

    def classify(row):
        if row.observed_parent_type == "dso":
            return "dso_supported_group"
        if row.practice_count == 1 and row.rendering_provider_count == 1:
            return "solo_practice"
        if row.practice_count == 1 and 2 <= row.rendering_provider_count <= 10:
            return "single_location_group"
        if 2 <= row.practice_count <= 9:
            return "multi_location_group"
        if row.practice_count >= 10:
            return "large_group_or_possible_dso"
        return "unknown"

    def confidence(row):
        if row.observed_parent_type in {"practice", "dso"}:
            return "high"
        if row.practice_count >= 10:
            return "medium"
        return "low"

    inferred["inferred_practice_type"] = inferred.apply(classify, axis=1)
    inferred["inference_confidence"] = inferred.apply(confidence, axis=1)
    return inferred


def provider_practice_association_features(edges):
    provider_totals = edges.groupby("rendering_npi").agg(
        provider_claim_count=("claim_id", "count"),
        provider_practice_count=("submitting_practice_id", "nunique"),
        provider_location_count=("service_address_key", "nunique"),
        provider_state_count=("service_state", "nunique"),
    ).reset_index()

    provider_parent = edges.groupby([
        "rendering_npi",
        "submitting_organization_id",
    ]).agg(
        parent_practice_count=("submitting_practice_id", "nunique"),
    ).reset_index().rename(columns={
        "submitting_organization_id": "parent_organization_id",
    })

    provider_practice = edges.groupby([
        "rendering_npi",
        "performing_practitioner_key",
        "submitting_practice_id",
        "submitting_organization_id",
    ]).agg(
        association_claim_count=("claim_id", "count"),
        association_location_count=("service_address_key", "nunique"),
        first_service_date=("service_date", "min"),
        last_service_date=("service_date", "max"),
    ).reset_index().rename(columns={
        "submitting_practice_id": "canonical_practice_id",
        "submitting_organization_id": "parent_organization_id",
    })

    associations = provider_practice.merge(
        provider_totals,
        on="rendering_npi",
    ).merge(
        provider_parent,
        on=["rendering_npi", "parent_organization_id"],
    )
    associations["provider_claim_share_at_practice"] = (
        associations["association_claim_count"]
        / associations["provider_claim_count"]
    )

    def classify(row):
        if row.provider_claim_share_at_practice >= 0.60:
            return "primary"
        if row.parent_practice_count > 1:
            return "float"
        if row.provider_practice_count >= 3:
            return "visiting_or_contractor"
        return "secondary"

    associations["inferred_affiliation_type"] = associations.apply(
        classify,
        axis=1,
    )
    return associations


def monthly_dominant_provider_practice(edges):
    monthly = edges.copy()
    monthly["service_month"] = (
        pd.to_datetime(monthly["service_date"]).dt.to_period("M").dt.to_timestamp()
    )
    counts = monthly.groupby([
        "rendering_npi",
        "service_month",
        "submitting_practice_id",
        "submitting_organization_id",
    ]).agg(
        claim_count=("claim_id", "count"),
    ).reset_index()
    counts = counts.sort_values([
        "rendering_npi",
        "service_month",
        "claim_count",
    ], ascending=[True, True, False])
    dominant = counts.drop_duplicates([
        "rendering_npi",
        "service_month",
    ])
    return dominant.rename(columns={
        "submitting_practice_id": "dominant_practice_id",
        "submitting_organization_id": "dominant_parent_organization_id",
        "claim_count": "dominant_claim_count",
    })


def fixture_tables():
    organizations = pd.DataFrame([
        ("ORG-SOLO", "practice", "solo_practice", "small"),
        ("ORG-GROUP", "practice", "small_group", "small"),
        ("ORG-MULTI", "practice", "medium_group", "medium"),
        ("ORG-DSO", "dso", "small_dso", "medium"),
        ("ORG-SPEC-A", "practice", "solo_practice", "small"),
        ("ORG-SPEC-B", "practice", "solo_practice", "small"),
        ("ORG-SPEC-C", "practice", "solo_practice", "small"),
    ], columns=[
        "organization_id",
        "organization_type",
        "organization_subtype",
        "size_tier",
    ])

    addresses = pd.DataFrame([
        ("ADDR-SOLO", "TX"),
        ("ADDR-GROUP", "TX"),
        ("ADDR-MULTI-1", "TX"),
        ("ADDR-MULTI-2", "OK"),
        ("ADDR-DSO-1", "CO"),
        ("ADDR-DSO-2", "CO"),
        ("ADDR-SPEC-A", "TX"),
        ("ADDR-SPEC-B", "TX"),
        ("ADDR-SPEC-C", "TX"),
    ], columns=["address_key", "state"])

    practices = pd.DataFrame([
        ("PKEY-SOLO", "PRC-SOLO", "Solo Dental", "NPI-BILL-SOLO", "ORG-SOLO", "ADDR-SOLO"),
        ("PKEY-GROUP", "PRC-GROUP", "Group Dental", "NPI-BILL-GROUP", "ORG-GROUP", "ADDR-GROUP"),
        ("PKEY-MULTI-1", "PRC-MULTI-1", "Multi Dental - 1", "NPI-BILL-MULTI-1", "ORG-MULTI", "ADDR-MULTI-1"),
        ("PKEY-MULTI-2", "PRC-MULTI-2", "Multi Dental - 2", "NPI-BILL-MULTI-2", "ORG-MULTI", "ADDR-MULTI-2"),
        ("PKEY-DSO-1", "PRC-DSO-1", "DSO Dental - 1", "NPI-BILL-DSO-1", "ORG-DSO", "ADDR-DSO-1"),
        ("PKEY-DSO-2", "PRC-DSO-2", "DSO Dental - 2", "NPI-BILL-DSO-2", "ORG-DSO", "ADDR-DSO-2"),
        ("PKEY-SPEC-A", "PRC-SPEC-A", "Spec A", "NPI-BILL-SPEC-A", "ORG-SPEC-A", "ADDR-SPEC-A"),
        ("PKEY-SPEC-B", "PRC-SPEC-B", "Spec B", "NPI-BILL-SPEC-B", "ORG-SPEC-B", "ADDR-SPEC-B"),
        ("PKEY-SPEC-C", "PRC-SPEC-C", "Spec C", "NPI-BILL-SPEC-C", "ORG-SPEC-C", "ADDR-SPEC-C"),
    ], columns=[
        "practice_key",
        "practice_id",
        "practice_name",
        "npi_type2",
        "organization_id",
        "address_key",
    ])

    practitioner_ids = [
        ("PROV-SOLO", "NPI-DR-SOLO", "General Dentistry"),
        ("PROV-G1", "NPI-DR-G1", "General Dentistry"),
        ("PROV-G2", "NPI-DR-G2", "General Dentistry"),
        ("PROV-G3", "NPI-DR-G3", "General Dentistry"),
        ("PROV-G4", "NPI-DR-G4", "General Dentistry"),
        ("PROV-M1", "NPI-DR-M1", "General Dentistry"),
        ("PROV-M2", "NPI-DR-M2", "General Dentistry"),
        ("PROV-D1", "NPI-DR-D1", "General Dentistry"),
        ("PROV-FLOAT", "NPI-DR-FLOAT", "General Dentistry"),
        ("PROV-VISIT", "NPI-DR-VISIT", "Endodontics"),
        ("PROV-SWITCH", "NPI-DR-SWITCH", "General Dentistry"),
    ]
    practitioners = pd.DataFrame(
        practitioner_ids,
        columns=["practitioner_key", "npi_type1", "specialty"],
    )

    claim_rows = []

    def add_claim(
        claim_id,
        service_date,
        organization_id,
        practice_key,
        practice_id,
        practitioner_key,
        address_key,
    ):
        claim_rows.append({
            "claim_id": claim_id,
            "service_date": service_date,
            "submitting_organization_id": organization_id,
            "submitting_practice_key": practice_key,
            "submitting_practice_id": practice_id,
            "performing_practitioner_key": practitioner_key,
            "service_address_key": address_key,
            "payer_organization_id": "PAYER-1",
            "primary_cdt_code": "D1110",
            "billed_amount": 100.0,
            "allowed_amount": 80.0,
            "paid_amount": 70.0,
        })

    add_claim("CLM-SOLO-1", "2024-01-05", "ORG-SOLO", "PKEY-SOLO", "PRC-SOLO", "PROV-SOLO", "ADDR-SOLO")
    add_claim("CLM-SOLO-2", "2024-02-05", "ORG-SOLO", "PKEY-SOLO", "PRC-SOLO", "PROV-SOLO", "ADDR-SOLO")

    for idx, provider_key in enumerate(["PROV-G1", "PROV-G2", "PROV-G3", "PROV-G4"], 1):
        add_claim(f"CLM-GROUP-{idx}", "2024-01-10", "ORG-GROUP", "PKEY-GROUP", "PRC-GROUP", provider_key, "ADDR-GROUP")

    add_claim("CLM-MULTI-1", "2024-01-11", "ORG-MULTI", "PKEY-MULTI-1", "PRC-MULTI-1", "PROV-M1", "ADDR-MULTI-1")
    add_claim("CLM-MULTI-2", "2024-01-12", "ORG-MULTI", "PKEY-MULTI-2", "PRC-MULTI-2", "PROV-M2", "ADDR-MULTI-2")

    add_claim("CLM-DSO-1", "2024-01-13", "ORG-DSO", "PKEY-DSO-1", "PRC-DSO-1", "PROV-D1", "ADDR-DSO-1")
    add_claim("CLM-DSO-F1", "2024-01-14", "ORG-DSO", "PKEY-DSO-1", "PRC-DSO-1", "PROV-FLOAT", "ADDR-DSO-1")
    add_claim("CLM-DSO-F2", "2024-01-15", "ORG-DSO", "PKEY-DSO-1", "PRC-DSO-1", "PROV-FLOAT", "ADDR-DSO-1")
    add_claim("CLM-DSO-F3", "2024-01-16", "ORG-DSO", "PKEY-DSO-2", "PRC-DSO-2", "PROV-FLOAT", "ADDR-DSO-2")
    add_claim("CLM-DSO-F4", "2024-01-17", "ORG-DSO", "PKEY-DSO-2", "PRC-DSO-2", "PROV-FLOAT", "ADDR-DSO-2")

    add_claim("CLM-VISIT-1", "2024-01-18", "ORG-SPEC-A", "PKEY-SPEC-A", "PRC-SPEC-A", "PROV-VISIT", "ADDR-SPEC-A")
    add_claim("CLM-VISIT-2", "2024-01-19", "ORG-SPEC-B", "PKEY-SPEC-B", "PRC-SPEC-B", "PROV-VISIT", "ADDR-SPEC-B")
    add_claim("CLM-VISIT-3", "2024-01-20", "ORG-SPEC-C", "PKEY-SPEC-C", "PRC-SPEC-C", "PROV-VISIT", "ADDR-SPEC-C")

    add_claim("CLM-SWITCH-1", "2024-01-21", "ORG-GROUP", "PKEY-GROUP", "PRC-GROUP", "PROV-SWITCH", "ADDR-GROUP")
    add_claim("CLM-SWITCH-2", "2024-01-22", "ORG-GROUP", "PKEY-GROUP", "PRC-GROUP", "PROV-SWITCH", "ADDR-GROUP")
    add_claim("CLM-SWITCH-3", "2024-03-02", "ORG-MULTI", "PKEY-MULTI-1", "PRC-MULTI-1", "PROV-SWITCH", "ADDR-MULTI-1")
    add_claim("CLM-SWITCH-4", "2024-03-03", "ORG-MULTI", "PKEY-MULTI-1", "PRC-MULTI-1", "PROV-SWITCH", "ADDR-MULTI-1")

    claims = pd.DataFrame(claim_rows)
    return claims, practices, organizations, practitioners, addresses


class PracticeIdentifierAlgorithmFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tables = fixture_tables()
        cls.edges = claim_identifier_edges(*tables)

    def test_claim_identifier_edges_preserve_claim_grain(self):
        self.assertEqual(len(self.edges), self.edges["claim_id"].nunique())
        self.assertFalse(self.edges["billing_npi"].isna().any())
        self.assertFalse(self.edges["rendering_npi"].isna().any())

    def test_practice_type_classifier_identifies_known_fixture_types(self):
        features = parent_organization_features(self.edges)
        inferred = infer_practice_types(features).set_index(
            "parent_organization_id"
        )
        self.assertEqual(
            inferred.loc["ORG-SOLO", "inferred_practice_type"],
            "solo_practice",
        )
        self.assertEqual(
            inferred.loc["ORG-GROUP", "inferred_practice_type"],
            "single_location_group",
        )
        self.assertEqual(
            inferred.loc["ORG-MULTI", "inferred_practice_type"],
            "multi_location_group",
        )
        self.assertEqual(
            inferred.loc["ORG-DSO", "inferred_practice_type"],
            "dso_supported_group",
        )
        self.assertTrue(inferred["inference_confidence"].eq("high").all())

    def test_provider_claim_shares_sum_to_one(self):
        associations = provider_practice_association_features(self.edges)
        shares = associations.groupby("rendering_npi")[
            "provider_claim_share_at_practice"
        ].sum()
        for rendering_npi, share in shares.items():
            self.assertAlmostEqual(
                share,
                1.0,
                places=6,
                msg=f"{rendering_npi} claim shares did not sum to one",
            )

    def test_provider_association_classifier_identifies_fixture_roles(self):
        associations = provider_practice_association_features(self.edges)
        by_provider_practice = associations.set_index([
            "rendering_npi",
            "canonical_practice_id",
        ])
        self.assertEqual(
            by_provider_practice.loc[
                ("NPI-DR-SOLO", "PRC-SOLO"),
                "inferred_affiliation_type",
            ],
            "primary",
        )
        self.assertEqual(
            by_provider_practice.loc[
                ("NPI-DR-FLOAT", "PRC-DSO-1"),
                "inferred_affiliation_type",
            ],
            "float",
        )
        self.assertEqual(
            by_provider_practice.loc[
                ("NPI-DR-FLOAT", "PRC-DSO-2"),
                "inferred_affiliation_type",
            ],
            "float",
        )
        self.assertEqual(
            by_provider_practice.loc[
                ("NPI-DR-VISIT", "PRC-SPEC-A"),
                "inferred_affiliation_type",
            ],
            "visiting_or_contractor",
        )

    def test_monthly_dominant_practice_detects_provider_movement(self):
        dominant = monthly_dominant_provider_practice(self.edges)
        switcher = dominant[
            dominant["rendering_npi"] == "NPI-DR-SWITCH"
        ].sort_values("service_month")

        self.assertEqual(
            switcher.iloc[0]["dominant_practice_id"],
            "PRC-GROUP",
        )
        self.assertEqual(
            switcher.iloc[0]["dominant_parent_organization_id"],
            "ORG-GROUP",
        )
        self.assertEqual(
            switcher.iloc[-1]["dominant_practice_id"],
            "PRC-MULTI-1",
        )
        self.assertEqual(
            switcher.iloc[-1]["dominant_parent_organization_id"],
            "ORG-MULTI",
        )


if __name__ == "__main__":
    unittest.main()
