#!/usr/bin/env python3
"""
Dental Claims Lifecycle Synthetic Data Generator
================================================
Generates claim-grain records and the related EDI transaction events that form
each claim lifecycle.

OUTPUT TABLES:
  dim_address                  — Normalized service/practice addresses
  dim_organization             — Practices, DSOs, payers, PMS vendors, trading partners, and the clearinghouse
  dim_practice                 — SCD2 practices (NPI Type 2) that can change address
  dim_practitioner             — Individual providers (NPI Type 1)
  dim_practitioner_affiliation — Bridge: which practitioners work where and when
  dim_patient                  — Synthetic patients and coverage identifiers
  fact_claim                   — One row per dental claim
  fact_claim_transaction       — Ordered EDI events related to each claim

NPI TYPES:
  Type 1 = Individual provider (the human). One per person. → dim_practitioner
  Type 2 = Organization (the practice/business). Used for billing. → dim_practice
"""

import pandas as pd
import numpy as np
from datetime import timedelta
import argparse
import hashlib
import json
import os
from pathlib import Path

# ==============================================================================
# CONFIGURATION
# ==============================================================================
CONFIG = {
    "start_date": "2024-01-01", "end_date": "2025-12-31",
    "num_solo_practices": 1200, "num_small_group_practices": 600,
    "num_medium_group_practices": 150,
    "num_small_dsos": 30, "num_medium_dsos": 12, "num_large_dsos": 4,
    "num_national_payers": 6, "num_regional_payers": 18, "num_small_payers": 40,
    # Synthetic claim share by payer segment. Payer counts describe the market
    # catalog and are intentionally not reduced by --scale.
    "payer_claim_share_by_subtype": {
        "national_payer": 0.72,
        "regional_payer": 0.23,
        "small_payer": 0.05,
    },
    "payer_concentration_by_subtype": {
        "national_payer": 0.70,
        "regional_payer": 0.90,
        "small_payer": 1.10,
    },
    "num_large_pms_vendors": 3, "num_medium_pms_vendors": 5, "num_small_pms_vendors": 10,
    "num_trading_partners": 5,
    "annual_growth_rate": 0.06, "weekend_volume_factor": 0.05,
    "seasonal_amplitude": 0.12,
    # Claim sampling and lifecycle
    "claim_sampling_rate": 0.01,
    "pct_claims_with_eligibility": 0.85,
    # The default 4% pre-adjudication rejection plus 6.5% denial among accepted
    # claims produces about 10.2% combined initial adverse outcomes. This is a
    # labeled industry prior, not an authoritative national statistic.
    "pct_claims_rejected_initially": 0.04,
    "pct_initial_rejections_corrected": 0.85,
    "pct_claims_denied": 0.065,
    "pct_claims_partially_paid": 0.12,
    "pct_claims_with_attachment": 0.14,
    "pct_claims_with_status_inquiry": 0.25,
    "pct_claims_routed_via_intermediary": 0.60,
    # Clearinghouse intake. Days from service to clearinghouse receipt reflect
    # chart sign-off and RCM review; each practice has a stable speed factor.
    "receipt_lag_median_days": 2.5,
    "receipt_lag_sigma": 0.75,
    "receipt_lag_practice_factor_range": (0.5, 2.5),
    "pct_claims_with_late_charting": 0.03,
    "max_receipt_lag_days": 120,
    # Claims failing clearinghouse front-end edits are held until the provider
    # corrects them or the clearinghouse auto-releases them to the payer.
    "pct_claims_failing_clearinghouse_edits": 0.12,
    "pct_clearinghouse_holds_corrected": 0.70,
    "clearinghouse_auto_release_days": 30,
    # Auto-released claims still carry the edit error to the payer.
    "auto_release_rejection_multiplier": 3.0,
    "auto_release_denial_multiplier": 1.5,
    "trend_prior_strength": 250,
    "daily_profile_lookback_days": 180,
    # Organization lifecycle
    "organization_churn_rate": 0.08,
    # Provider mobility rates
    "pct_practices_that_move": 0.08,        # 8% of practices change address
    "pct_practitioners_who_switch": 0.15,    # 15% of practitioners change primary practice
    "pct_practitioners_concurrent": 0.10,    # 10% work at 2+ practices concurrently (DSO float)
    "output_dir": ".", "output_format": "csv", "seed": 42,
}

# ==============================================================================
# NAME / REFERENCE POOLS
# ==============================================================================
PRACTICE_PREFIXES = [
    "Bright","Smile","Premier","Family","Advanced","Gentle","Care","Healthy",
    "Perfect","Modern","Elite","Comfort","Valley","Summit","Heritage","Lakeside",
    "Coastal","Mountain","Metro","Downtown","Sunrise","Horizon","Pinnacle",
    "Legacy","Harmony","Riverstone","Crestview","Pacific","Meadow","Oakwood",
    "Ridgeview","Birchwood","Willow","Cedarpoint","Maplewood","Clearwater",
    "Stonebridge","Westshore","Eastview","Northgate","Southpark","Golden",
    "Silver","Diamond","Crystal","Emerald","Royal","Noble","Grand","Prestige",
]
PRACTICE_SUFFIXES = [
    "Dental","Dentistry","Dental Care","Dental Group","Dental Arts",
    "Dental Studio","Dental Clinic","Oral Health","Dental Associates",
    "Dental Center","Dental Practice","Smile Center","Dental Wellness",
]
DSO_NAMES = [
    "Aspen Dental Management","Pacific Dental Services","Heartland Dental",
    "Smile Brands","Dental Care Alliance","Great Expressions Dental",
    "Affordable Care","MB2 Dental","Mortenson Dental Partners","InterDent",
    "Sage Dental","Western Dental","Benevis","Tend","Jefferson Dental",
    "Rodeo Dental","Risas Dental","Kool Smiles","Corus Orthodontists",
    "OrthoSynetics","American Dental Partners","Birner Dental","Castle Dental",
    "Coast Dental","Comfort Dental","Dental Associates Group",
    "DentalOne Partners","EmBrace Dental","Familia Dental","Frontier Dental",
    "Guardian Dental","Liberty Dental Holdings","Marquee Dental","Midwest Dental",
    "North American Dental","Oral Arts Dental","Pacific Smiles Group",
    "Peak Dental Services","Perfect Teeth Management","ProSmile Holdings",
    "Quality Dental Plan","Refresh Dental","Summit Healthcare Group",
    "Unified Smiles","Vista Dental Partners",
]
NATIONAL_PAYER_NAMES = [
    "Delta Dental Plans Association","MetLife Dental","Cigna Dental",
    "United Concordia Dental","Aetna Dental","Guardian Dental",
    "Humana Dental","Anthem Blue Cross Dental","Principal Dental",
]
REGIONAL_PAYER_NAMES = [
    "Premera Blue Cross Dental","BlueCross BlueShield of IL Dental",
    "Independence Blue Cross Dental","BCBS of Texas Dental",
    "Regence BlueCross Dental","CareFirst Dental","Highmark Dental",
    "Molina Healthcare Dental","Centene Dental","WellCare Dental",
    "Meridian Health Plan Dental","Community Health Plan Dental",
    "Neighborhood Health Dental","Tufts Dental","Harvard Pilgrim Dental",
    "SelectHealth Dental","Priority Health Dental","Medical Mutual Dental",
    "Excellus BCBS Dental","MVP Health Care Dental",
]
SMALL_PAYER_NAMES = [f"Regional Dental Plan {chr(65+i)}{j}" for i in range(26) for j in range(1,4)]
PMS_L = ["Dentrix (Henry Schein)","Eaglesoft (Patterson)","Open Dental"]
PMS_M = ["Curve Dental","Denticon (Planet DDS)","tab32","Carestack","Oryx Dental"]
PMS_S = ["Dovetail Dental","ABELDent","DentiMax","MacPractice DDS","Practice-Web",
         "Lighthouse 360","Dental Intelligence","RevenueWell","Weave Dental","NexHealth Dental"]
TECH_N = ["Vyne Dental (formerly NEA)","DentalXChange Analytics Platform","Bola AI",
          "Overjet","Dental Intelligence","Legwork (by Planet DDS)",
          "Zuub Revenue Cycle","ClaimX Analytics","DentaCloud RCM","PracticeByNumbers"]
TP_N = ["Availity","Change Healthcare (Optum)","Tesia Clearinghouse","Apex EDI",
        "Office Ally","EDS Dental","ClaimConnect","Emdeon Legacy","Gateway EDI","Inmediata Health"]

FIRST_NAMES = [
    "James","Robert","John","Michael","David","William","Richard","Joseph","Thomas","Charles",
    "Christopher","Daniel","Matthew","Anthony","Mark","Steven","Paul","Andrew","Joshua","Kenneth",
    "Mary","Patricia","Jennifer","Linda","Barbara","Elizabeth","Susan","Jessica","Sarah","Karen",
    "Lisa","Nancy","Betty","Margaret","Sandra","Ashley","Dorothy","Kimberly","Emily","Donna",
    "Raj","Priya","Wei","Ming","Hiroshi","Yuki","Carlos","Maria","Ahmed","Fatima",
    "Olga","Dmitri","Kenji","Soo-jin","Anika","Tariq","Leila","Omar","Natasha","Diego",
]
LAST_NAMES = [
    "Smith","Johnson","Williams","Brown","Jones","Garcia","Miller","Davis","Rodriguez","Martinez",
    "Hernandez","Lopez","Gonzalez","Wilson","Anderson","Thomas","Taylor","Moore","Jackson","Martin",
    "Lee","Perez","Thompson","White","Harris","Sanchez","Clark","Ramirez","Lewis","Robinson",
    "Walker","Young","Allen","King","Wright","Scott","Torres","Nguyen","Hill","Flores",
    "Patel","Kim","Chen","Shah","Park","Singh","Gupta","Tanaka","Yamamoto","Suzuki",
    "Ivanova","Popov","Santos","Costa","Mueller","Schmidt","Johansson","Eriksson","Dubois","Bernard",
]
SPECIALTIES = [
    ("General Dentistry", "DDS", 0.60),
    ("General Dentistry", "DMD", 0.15),
    ("Orthodontics", "DDS", 0.08),
    ("Oral Surgery", "DDS", 0.05),
    ("Oral Surgery", "DMD", 0.02),
    ("Pediatric Dentistry", "DDS", 0.04),
    ("Periodontics", "DDS", 0.03),
    ("Endodontics", "DDS", 0.02),
    ("Prosthodontics", "DDS", 0.01),
]
STREETS = [
    "Main St","Oak Ave","Elm St","Park Blvd","Maple Dr","Cedar Ln","Pine St",
    "Washington Ave","Lincoln Blvd","Commerce Dr","Medical Center Pkwy","Health Way",
    "Professional Dr","Dental Plaza","Smile Ln","First Ave","Second St","Third Ave",
    "Market St","Broadway","Highland Ave","Lake Rd","River Rd","Valley View Dr",
]
CITIES_STATES = [
    ("Phoenix","AZ"),("Los Angeles","CA"),("San Diego","CA"),("San Francisco","CA"),
    ("Denver","CO"),("Hartford","CT"),("Wilmington","DE"),("Jacksonville","FL"),
    ("Miami","FL"),("Tampa","FL"),("Atlanta","GA"),("Chicago","IL"),
    ("Indianapolis","IN"),("Des Moines","IA"),("Louisville","KY"),("New Orleans","LA"),
    ("Baltimore","MD"),("Boston","MA"),("Detroit","MI"),("Minneapolis","MN"),
    ("Kansas City","MO"),("St. Louis","MO"),("Omaha","NE"),("Las Vegas","NV"),
    ("Charlotte","NC"),("Raleigh","NC"),("Columbus","OH"),("Cleveland","OH"),
    ("Portland","OR"),("Philadelphia","PA"),("Pittsburgh","PA"),("Nashville","TN"),
    ("Memphis","TN"),("Dallas","TX"),("Houston","TX"),("San Antonio","TX"),
    ("Austin","TX"),("Salt Lake City","UT"),("Seattle","WA"),("Milwaukee","WI"),
]

STATE_NEIGHBORS = {
    "AL": ["FL","GA","MS","TN"],
    "AK": [],
    "AZ": ["CA","CO","NM","NV","UT"],
    "AR": ["LA","MO","MS","OK","TN","TX"],
    "CA": ["AZ","NV","OR"],
    "CO": ["AZ","KS","NE","NM","OK","UT","WY"],
    "CT": ["MA","NY","RI"],
    "DE": ["MD","NJ","PA"],
    "FL": ["AL","GA"],
    "GA": ["AL","FL","NC","SC","TN"],
    "HI": [],
    "ID": ["MT","NV","OR","UT","WA","WY"],
    "IL": ["IA","IN","KY","MO","WI"],
    "IN": ["IL","KY","MI","OH"],
    "IA": ["IL","MN","MO","NE","SD","WI"],
    "KS": ["CO","MO","NE","OK"],
    "KY": ["IL","IN","MO","OH","TN","VA","WV"],
    "LA": ["AR","MS","TX"],
    "ME": ["NH"],
    "MD": ["DE","PA","VA","WV"],
    "MA": ["CT","NH","NY","RI","VT"],
    "MI": ["IN","OH","WI"],
    "MN": ["IA","ND","SD","WI"],
    "MS": ["AL","AR","LA","TN"],
    "MO": ["AR","IA","IL","KS","KY","NE","OK","TN"],
    "MT": ["ID","ND","SD","WY"],
    "NE": ["CO","IA","KS","MO","SD","WY"],
    "NV": ["AZ","CA","ID","OR","UT"],
    "NH": ["MA","ME","VT"],
    "NJ": ["DE","NY","PA"],
    "NM": ["AZ","CO","OK","TX","UT"],
    "NY": ["CT","MA","NJ","PA","VT"],
    "NC": ["GA","SC","TN","VA"],
    "ND": ["MN","MT","SD"],
    "OH": ["IN","KY","MI","PA","WV"],
    "OK": ["AR","CO","KS","MO","NM","TX"],
    "OR": ["CA","ID","NV","WA"],
    "PA": ["DE","MD","NJ","NY","OH","WV"],
    "RI": ["CT","MA"],
    "SC": ["GA","NC"],
    "SD": ["IA","MN","MT","ND","NE","WY"],
    "TN": ["AL","AR","GA","KY","MO","MS","NC","VA"],
    "TX": ["AR","LA","NM","OK"],
    "UT": ["AZ","CO","ID","NV","NM","WY"],
    "VT": ["MA","NH","NY"],
    "VA": ["KY","MD","NC","TN","WV"],
    "WA": ["ID","OR"],
    "WV": ["KY","MD","OH","PA","VA"],
    "WI": ["IL","IA","MI","MN"],
    "WY": ["CO","ID","MT","NE","SD","UT"],
    "DC": ["MD","VA"],
}

REVENUE_CODES = {
    "REV-CLM-PRAC":  {"product":"claim",       "direction":"inbound", "has_provider":True,  "desc":"Claim submission fee from practice"},
    "REV-CLM-PMS":   {"product":"claim",       "direction":"inbound", "has_provider":True,  "desc":"Claim routing fee from PMS vendor"},
    "REV-CLM-PAY":   {"product":"claim",       "direction":"outbound","has_provider":True,  "desc":"Claim receipt fee from payer"},
    "REV-CLM-TP":    {"product":"claim",       "direction":"outbound","has_provider":True,  "desc":"Routing fee from trading partner"},
    "COST-CLM-TP":   {"product":"claim",       "direction":"outbound","has_provider":True,  "desc":"Routing cost to trading partner"},
    "REV-STS-PRAC":  {"product":"claim_status","direction":"inbound", "has_provider":True,  "desc":"Claim status fee from practice"},
    "REV-STS-PMS":   {"product":"claim_status","direction":"inbound", "has_provider":True,  "desc":"Claim status fee from PMS vendor"},
    "REV-STS-PAY":   {"product":"claim_status","direction":"outbound","has_provider":True,  "desc":"Claim status fee from payer"},
    "REV-ERA-PAY":   {"product":"era",         "direction":"inbound", "has_provider":True,  "desc":"ERA distribution fee from payer"},
    "REV-ERA-PRAC":  {"product":"era",         "direction":"outbound","has_provider":True,  "desc":"ERA receipt fee from practice"},
    "REV-ERA-PMS":   {"product":"era",         "direction":"outbound","has_provider":True,  "desc":"ERA delivery fee from PMS vendor"},
    "REV-ERA-TECH":  {"product":"era",         "direction":"outbound","has_provider":False, "desc":"ERA data feed fee from tech vendor"},
    "REV-ELIG-PRAC": {"product":"eligibility", "direction":"inbound", "has_provider":"practice_only","desc":"Eligibility fee from practice"},
    "REV-ELIG-PMS":  {"product":"eligibility", "direction":"inbound", "has_provider":"practice_only","desc":"Eligibility fee from PMS vendor"},
    "REV-ELIG-TECH": {"product":"eligibility", "direction":"outbound","has_provider":False, "desc":"Eligibility feed fee from tech vendor"},
    "REV-ATT-PRAC":  {"product":"attachment",  "direction":"inbound", "has_provider":True,  "desc":"Attachment fee from practice"},
    "REV-ATT-PMS":   {"product":"attachment",  "direction":"inbound", "has_provider":True,  "desc":"Attachment fee from PMS vendor"},
    "REV-ATT-PAY":   {"product":"attachment",  "direction":"outbound","has_provider":True,  "desc":"Attachment fee from payer"},
}
ACCT = {"practice":"ACCT-AR-PROV","dso":"ACCT-AR-DSO","payer":"ACCT-AR-PAYR",
        "pms_vendor":"ACCT-AR-PMS","tech_vendor":"ACCT-AR-TECH","trading_partner":"ACCT-AR-TP"}
ACCT_COST="ACCT-AP-TP"
FEE = {
    "REV-CLM-PRAC":(0.25,0.55),"REV-CLM-PMS":(0.10,0.35),"REV-CLM-PAY":(0.05,0.25),
    "REV-CLM-TP":(0.10,0.30),"COST-CLM-TP":(0.10,0.30),
    "REV-STS-PRAC":(0.05,0.15),"REV-STS-PMS":(0.03,0.10),"REV-STS-PAY":(0.02,0.08),
    "REV-ERA-PAY":(0.05,0.20),"REV-ERA-PRAC":(0.05,0.15),"REV-ERA-PMS":(0.03,0.10),
    "REV-ERA-TECH":(0.05,0.25),
    "REV-ELIG-PRAC":(0.10,0.50),"REV-ELIG-PMS":(0.05,0.30),"REV-ELIG-TECH":(0.05,0.15),
    "REV-ATT-PRAC":(0.50,2.00),"REV-ATT-PMS":(0.25,1.00),"REV-ATT-PAY":(0.10,0.50),
}
VOL = {"claim":1.0,"eligibility":1.7,"claim_status":0.55,"era":0.85,"attachment":0.14}
CMAP = {
    "practice":       ["REV-CLM-PRAC","REV-STS-PRAC","REV-ERA-PRAC","REV-ELIG-PRAC","REV-ATT-PRAC"],
    "dso":            ["REV-CLM-PRAC","REV-STS-PRAC","REV-ERA-PRAC","REV-ELIG-PRAC","REV-ATT-PRAC"],
    "payer":          ["REV-CLM-PAY","REV-STS-PAY","REV-ERA-PAY","REV-ATT-PAY"],
    "pms_vendor":     ["REV-CLM-PMS","REV-STS-PMS","REV-ERA-PMS","REV-ELIG-PMS","REV-ATT-PMS"],
    "tech_vendor":    ["REV-ERA-TECH","REV-ELIG-TECH"],
    "trading_partner":["REV-CLM-TP","COST-CLM-TP"],
}

CDT_CODES = [
    "D0120", "D0140", "D0150", "D0210", "D1110", "D1120", "D2140",
    "D2391", "D2740", "D2751", "D2950", "D3310", "D4341", "D4910",
    "D7140", "D7210", "D8080",
]

# Clearinghouse front-end edits. These are internal clearinghouse holds, not
# X12 transactions; a held claim is not sent to the payer until the provider
# corrects it or the auto-release rule submits it as-is.
CLEARINGHOUSE_EDIT_REASONS = [
    {
        "edit_code": "CH-TOOTH",
        "reason_category": "coding",
        "description": "Tooth number or surface missing for CDT procedure",
        "weight": 0.30,
    },
    {
        "edit_code": "CH-SUBID",
        "reason_category": "eligibility",
        "description": "Subscriber identifier format invalid",
        "weight": 0.22,
    },
    {
        "edit_code": "CH-NPI",
        "reason_category": "provider",
        "description": "Rendering or billing provider NPI missing",
        "weight": 0.18,
    },
    {
        "edit_code": "CH-PAYID",
        "reason_category": "payer_routing",
        "description": "Payer identifier missing or not recognized",
        "weight": 0.12,
    },
    {
        "edit_code": "CH-NARR",
        "reason_category": "documentation",
        "description": "Narrative or attachment reference required",
        "weight": 0.18,
    },
]

CLEARINGHOUSE_NAME = "Synthetic Dental Clearinghouse"

# ASC X12 277CA claim-level rejection details. A6 means missing information,
# A7 means invalid information, and the status code identifies the data in
# error. Entity identifiers are included when required by the status code.
CLAIM_REJECTION_REASONS = [
    {
        "category_code": "A7",
        "status_code": "33",
        "entity_identifier_code": None,
        "reason_category": "eligibility",
        "description": "Subscriber identifier not found",
    },
    {
        "category_code": "A7",
        "status_code": "116",
        "entity_identifier_code": None,
        "reason_category": "eligibility",
        "description": "Claim submitted to incorrect payer",
    },
    {
        "category_code": "A6",
        "status_code": "562",
        "entity_identifier_code": "85",
        "reason_category": "provider",
        "description": "Billing provider NPI missing",
    },
    {
        "category_code": "A7",
        "status_code": "562",
        "entity_identifier_code": "82",
        "reason_category": "provider",
        "description": "Rendering provider NPI invalid",
    },
    {
        "category_code": "A7",
        "status_code": "145",
        "entity_identifier_code": "82",
        "reason_category": "provider",
        "description": "Rendering provider taxonomy invalid",
    },
    {
        "category_code": "A6",
        "status_code": "737",
        "entity_identifier_code": None,
        "reason_category": "coding",
        "description": "CDT procedure code missing",
    },
    {
        "category_code": "A7",
        "status_code": "737",
        "entity_identifier_code": None,
        "reason_category": "coding",
        "description": "CDT procedure code invalid",
    },
]

# Claim-level 835 denial adjustments. These are current, active CARCs that are
# plausible for dental claims. RARCs are supplied where the selected CARC
# requires a non-alert remark code.
CLAIM_DENIAL_REASONS = [
    {
        "group_code": "OA",
        "reason_code": "18",
        "remark_code": None,
        "reason_category": "duplicate",
        "description": "Exact duplicate claim or service",
    },
    {
        "group_code": "CO",
        "reason_code": "27",
        "remark_code": None,
        "reason_category": "eligibility",
        "description": "Coverage terminated before the service date",
    },
    {
        "group_code": "CO",
        "reason_code": "29",
        "remark_code": None,
        "reason_category": "timely_filing",
        "description": "Filing time limit expired",
    },
    {
        "group_code": "PI",
        "reason_code": "50",
        "remark_code": None,
        "reason_category": "clinical",
        "description": "Service not deemed medically necessary",
    },
    {
        "group_code": "CO",
        "reason_code": "96",
        "remark_code": "N130",
        "reason_category": "coverage",
        "description": "Non-covered service under plan guidelines",
    },
    {
        "group_code": "CO",
        "reason_code": "97",
        "remark_code": None,
        "reason_category": "bundling",
        "description": "Benefit included in another adjudicated service",
    },
    {
        "group_code": "CO",
        "reason_code": "119",
        "remark_code": None,
        "reason_category": "benefit_maximum",
        "description": "Benefit maximum reached for the period",
    },
    {
        "group_code": "CO",
        "reason_code": "149",
        "remark_code": None,
        "reason_category": "benefit_maximum",
        "description": "Lifetime benefit maximum reached",
    },
    {
        "group_code": "PI",
        "reason_code": "151",
        "remark_code": None,
        "reason_category": "frequency",
        "description": "Frequency of services not supported",
    },
    {
        "group_code": "CO",
        "reason_code": "197",
        "remark_code": None,
        "reason_category": "authorization",
        "description": "Pre-treatment authorization absent",
    },
    {
        "group_code": "CO",
        "reason_code": "254",
        "remark_code": None,
        "reason_category": "coordination",
        "description": "Service belongs under the medical plan",
    },
    {
        "group_code": "CO",
        "reason_code": "289",
        "remark_code": None,
        "reason_category": "coordination",
        "description": "Dental and medical plan benefits unavailable",
    },
    {
        "group_code": "CO",
        "reason_code": "299",
        "remark_code": None,
        "reason_category": "provider",
        "description": "Billing provider not eligible for payment",
    },
    {
        "group_code": "CO",
        "reason_code": "16",
        "remark_code": "N39",
        "reason_category": "coding",
        "description": "Procedure code incompatible with tooth number",
    },
    {
        "group_code": "CO",
        "reason_code": "252",
        "remark_code": "N40",
        "reason_category": "documentation",
        "description": "Required radiographic image missing",
    },
    {
        "group_code": "CO",
        "reason_code": "252",
        "remark_code": "N401",
        "reason_category": "documentation",
        "description": "Required periodontal charting missing",
    },
    {
        "group_code": "CO",
        "reason_code": "252",
        "remark_code": "N850",
        "reason_category": "documentation",
        "description": "Required clinical narrative missing",
    },
]

INDUSTRY_TREND_PRIOR = {
    "profile_name": "us_dental_working_prior_2026",
    "initial_rejection_rate": 0.04,
    "denial_rate_after_acceptance": 0.065,
    "rejection_correction_rate": 0.85,
    "partial_payment_rate_after_acceptance": 0.12,
    "combined_initial_adverse_rate": 0.1024,
    "reason_category_weights": {
        "eligibility": 0.29,
        "documentation": 0.22,
        "coding_or_frequency": 0.19,
        "coordination": 0.16,
        "timely_filing": 0.14,
    },
    "notes": (
        "Quantitative rates are transparent working priors because no "
        "authoritative national dental 277CA-versus-835 benchmark is "
        "published. Forward runs use empirical-Bayes updates from the "
        "generated history."
    ),
}

CDT_TREND_PROFILES = {
    "D0120": {"family": "preventive", "denial_multiplier": 0.55},
    "D0140": {"family": "diagnostic", "denial_multiplier": 0.65},
    "D0150": {"family": "diagnostic", "denial_multiplier": 0.60},
    "D0210": {"family": "radiographs", "denial_multiplier": 1.10},
    "D1110": {"family": "preventive", "denial_multiplier": 0.65},
    "D1120": {"family": "preventive", "denial_multiplier": 0.60},
    "D2140": {"family": "restorative", "denial_multiplier": 0.80},
    "D2391": {"family": "restorative", "denial_multiplier": 0.85},
    "D2740": {"family": "crown", "denial_multiplier": 1.35},
    "D2751": {"family": "crown", "denial_multiplier": 1.35},
    "D2950": {"family": "core_buildup", "denial_multiplier": 1.55},
    "D3310": {"family": "endodontic", "denial_multiplier": 1.25},
    "D4341": {"family": "periodontal", "denial_multiplier": 1.75},
    "D4910": {"family": "periodontal", "denial_multiplier": 1.60},
    "D7140": {"family": "oral_surgery", "denial_multiplier": 1.05},
    "D7210": {"family": "oral_surgery", "denial_multiplier": 1.25},
    "D8080": {"family": "orthodontic", "denial_multiplier": 1.65},
}

ATTACHMENT_SENSITIVE_CDT_CODES = {
    "D0210", "D2740", "D2751", "D2950", "D3310", "D4341", "D4910",
    "D7210", "D8080",
}


def stable_risk_multiplier(identifier, seed, lower=0.75, upper=1.25):
    """Return a reproducible risk multiplier for a payer or submitter."""
    digest = hashlib.sha256(f"{seed}:{identifier}".encode()).digest()
    unit_value = int.from_bytes(digest[:8], "big") / (2**64 - 1)
    return lower + (upper - lower) * unit_value


def weighted_record_choice(records, weights, rng):
    """Choose one record after normalizing non-negative weights."""
    probabilities = np.asarray(weights, dtype=float)
    probabilities = np.clip(probabilities, 0, None)
    if probabilities.sum() == 0:
        probabilities = np.ones(len(records), dtype=float)
    probabilities /= probabilities.sum()
    return records[int(rng.choice(len(records), p=probabilities))]


def choose_rejection_reason(
    rng,
    primary_cdt_code,
    eligibility_checked,
    eligible,
    historical_distribution=None,
):
    """Choose a 277CA reason consistent with known claim attributes."""
    weights = []
    for reason in CLAIM_REJECTION_REASONS:
        category = reason["reason_category"]
        weight = {
            "eligibility": 0.42,
            "provider": 0.33,
            "coding": 0.25,
        }[category]
        if eligibility_checked and not eligible:
            weight *= 5.0 if category == "eligibility" else 0.35
        elif eligibility_checked:
            weight *= 0.70 if category == "eligibility" else 1.15
        if primary_cdt_code in ATTACHMENT_SENSITIVE_CDT_CODES:
            weight *= 1.25 if category == "coding" else 1.0
        if historical_distribution:
            composite = ":".join(
                value for value in [
                    reason["category_code"],
                    reason["status_code"],
                    reason["entity_identifier_code"],
                ] if value
            )
            weight *= 0.5 + 5.0 * historical_distribution.get(
                composite, 0.0
            )
        weights.append(weight)
    return weighted_record_choice(CLAIM_REJECTION_REASONS, weights, rng)


def choose_denial_reason(
    rng,
    primary_cdt_code,
    has_attachment,
    historical_distribution=None,
    eligibility_checked=True,
    eligible=True,
):
    """Choose an 835 CARC/RARC combination using dental procedure context."""
    family = CDT_TREND_PROFILES.get(
        primary_cdt_code, {"family": "other"}
    )["family"]
    family_weights = {
        "preventive": {
            "frequency": 4.0, "coverage": 2.5, "benefit_maximum": 1.5,
        },
        "diagnostic": {
            "frequency": 3.0, "coverage": 2.0, "coding": 1.5,
        },
        "radiographs": {
            "frequency": 4.5, "documentation": 2.0, "coverage": 1.5,
        },
        "restorative": {
            "coverage": 2.0, "frequency": 1.5, "coding": 1.5,
        },
        "crown": {
            "documentation": 3.0, "clinical": 2.5, "authorization": 2.0,
            "coverage": 1.5,
        },
        "core_buildup": {
            "bundling": 5.0, "documentation": 2.5, "clinical": 1.5,
        },
        "endodontic": {
            "documentation": 3.0, "clinical": 2.0, "authorization": 1.5,
        },
        "periodontal": {
            "frequency": 4.0, "documentation": 3.5, "clinical": 2.5,
            "coverage": 1.5,
        },
        "oral_surgery": {
            "documentation": 2.5, "clinical": 2.0, "coordination": 1.5,
        },
        "orthodontic": {
            "authorization": 3.0, "benefit_maximum": 3.0,
            "coverage": 2.0,
        },
        "other": {},
    }
    category_weights = family_weights.get(family, {})
    industry_category_weights = {
        "eligibility": 1.45,
        "documentation": 1.10,
        "coding": 0.48,
        "frequency": 0.48,
        "coordination": 0.80,
        "timely_filing": 0.70,
    }
    weights = []
    for reason in CLAIM_DENIAL_REASONS:
        category = reason["reason_category"]
        weight = category_weights.get(
            category,
            industry_category_weights.get(category, 0.45),
        )
        if category == "documentation":
            if primary_cdt_code not in ATTACHMENT_SENSITIVE_CDT_CODES:
                weight *= 0.10
            elif has_attachment:
                weight *= 0.20
            else:
                weight *= 4.0
            if reason["remark_code"] == "N401":
                weight *= 4.0 if family == "periodontal" else 0.15
            elif reason["remark_code"] == "N40":
                weight *= 2.5 if family in {
                    "radiographs", "crown", "endodontic", "oral_surgery"
                } else 0.5
            elif reason["remark_code"] == "N850":
                weight *= 2.0 if family in {
                    "crown", "core_buildup", "orthodontic"
                } else 0.75
        if reason["reason_code"] == "149":
            weight *= 3.0 if family == "orthodontic" else 0.35
        if reason["reason_code"] == "97":
            weight *= 4.0 if family == "core_buildup" else 0.4
        if reason["reason_code"] == "18":
            weight *= 0.55
        if reason["reason_code"] == "29":
            weight *= 0.70
        if category == "eligibility":
            if eligibility_checked and not eligible:
                weight *= 7.0
            elif eligibility_checked:
                weight *= 0.25
        if historical_distribution:
            weight *= 0.5 + 5.0 * historical_distribution.get(
                reason["reason_code"], 0.0
            )
        weights.append(weight)
    return weighted_record_choice(CLAIM_DENIAL_REASONS, weights, rng)


def claim_risk_probabilities(
    config,
    primary_cdt_code,
    payer_id,
    submitting_organization_id,
    eligibility_checked,
    eligible,
    has_attachment,
    clearinghouse_release_method=None,
):
    """Calculate bounded rejection and denial probabilities for a claim."""
    seed = config["seed"]
    payer_factor = stable_risk_multiplier(payer_id, seed)
    submitter_factor = stable_risk_multiplier(
        submitting_organization_id, seed, 0.80, 1.20
    )
    rejection_probability = (
        config["pct_claims_rejected_initially"]
        * payer_factor
        * submitter_factor
    )
    if eligibility_checked:
        rejection_probability *= 0.75 if eligible else 3.25
    else:
        rejection_probability *= 1.15

    procedure_factor = CDT_TREND_PROFILES.get(
        primary_cdt_code, {"denial_multiplier": 1.0}
    )["denial_multiplier"]
    denial_probability = (
        config["pct_claims_denied"]
        * payer_factor
        * procedure_factor
    )
    if eligibility_checked:
        denial_probability *= 0.90 if eligible else 2.75
    else:
        denial_probability *= 1.10
    if primary_cdt_code in ATTACHMENT_SENSITIVE_CDT_CODES:
        denial_probability *= 0.72 if has_attachment else 1.35
    if clearinghouse_release_method == "auto_released":
        rejection_probability *= config["auto_release_rejection_multiplier"]
        denial_probability *= config["auto_release_denial_multiplier"]

    return (
        float(np.clip(rejection_probability, 0.005, 0.25)),
        float(np.clip(denial_probability, 0.01, 0.35)),
    )


def sample_receipt_lag_days(practice_id, config, rng):
    """Days from service until the claim reaches the clearinghouse."""
    lower, upper = config["receipt_lag_practice_factor_range"]
    practice_factor = stable_risk_multiplier(
        f"receipt:{practice_id}", config["seed"], lower, upper
    )
    lag_days = rng.lognormal(
        np.log(config["receipt_lag_median_days"] * practice_factor),
        config["receipt_lag_sigma"],
    )
    if rng.random() < config["pct_claims_with_late_charting"]:
        lag_days += rng.integers(14, 46)
    return int(np.clip(round(lag_days), 0, config["max_receipt_lag_days"]))


def sample_clearinghouse_stage(received_time, config, rng):
    """Decide whether a received claim is held and when it reaches the payer."""
    received_time = pd.Timestamp(received_time)
    if rng.random() >= config["pct_claims_failing_clearinghouse_edits"]:
        return {
            "hold_reason": None,
            "release_method": "passed_edits",
            "release_time": None,
            # Clean claims leave in the next outbound batch, after the
            # clearinghouse's own 999 acknowledgement to the submitter.
            "payer_submission_time": received_time + timedelta(
                hours=float(rng.uniform(0.25, 4.0))
            ),
        }

    hold_reason = weighted_record_choice(
        CLEARINGHOUSE_EDIT_REASONS,
        [reason["weight"] for reason in CLEARINGHOUSE_EDIT_REASONS],
        rng,
    )
    auto_release_days = config["clearinghouse_auto_release_days"]
    if rng.random() < config["pct_clearinghouse_holds_corrected"]:
        correction_days = min(
            auto_release_days - 1, int(rng.geometric(0.30))
        )
        release_time = received_time.normalize() + timedelta(
            days=correction_days,
            hours=int(rng.integers(8, 18)),
            minutes=int(rng.integers(0, 60)),
        )
        release_method = "corrected_by_provider"
    else:
        release_time = received_time.normalize() + timedelta(
            days=auto_release_days,
            hours=2,
            minutes=int(rng.integers(0, 30)),
        )
        release_method = "auto_released"
    return {
        "hold_reason": hold_reason,
        "release_method": release_method,
        "release_time": release_time,
        "payer_submission_time": release_time + timedelta(
            minutes=int(rng.integers(5, 60))
        ),
    }


def clearinghouse_organization_id(organizations, id_column, type_column):
    ids = organizations.loc[
        organizations[type_column] == "clearinghouse", id_column
    ].astype(str).tolist()
    if len(ids) != 1:
        raise ValueError(
            "Exactly one clearinghouse organization is required; "
            "regenerate the historical load."
        )
    return ids[0]


# ==============================================================================
# ADDRESS GENERATION
# ==============================================================================

def generate_addresses(n, rng):
    """Generate n unique addresses."""
    rows = []
    for i in range(n):
        num = rng.integers(100, 9999)
        street = rng.choice(STREETS)
        suite = f"Ste {rng.integers(100,999)}" if rng.random() < 0.4 else ""
        city, state = CITIES_STATES[rng.integers(0, len(CITIES_STATES))]
        zipcode = f"{rng.integers(10000, 99999)}"
        rows.append({
            "address_key": f"ADDR-{i+1:06d}",
            "street_line_1": f"{num} {street}",
            "street_line_2": suite,
            "city": city, "state": state, "zip_code": zipcode,
            "full_address": f"{num} {street}{', '+suite if suite else ''}, {city}, {state} {zipcode}",
        })
    return pd.DataFrame(rows)


# ==============================================================================
# PRACTICE GENERATION (SCD2 — NPI Type 2)
# ==============================================================================

def generate_practices(client_practices, addresses_df, config, rng):
    """
    Generate dim_practice as an SCD2 dimension.
    Each practice gets an NPI Type 2, linked to an address.
    Some practices change address during the period (triggering a new SCD2 row).
    """
    start_dt = pd.to_datetime(config["start_date"])
    end_dt = pd.to_datetime(config["end_date"])
    move_pct = config["pct_practices_that_move"]
    addr_keys = addresses_df["address_key"].tolist()

    rows = []
    practice_key_ctr = 0
    practice_natural_ids = {}  # practice_id → list of practice_keys (SCD2 versions)

    for _, cl in client_practices.iterrows():
        n_locs = cl["num_locations"]
        cid = cl["client_id"]

        for loc in range(n_locs):
            practice_id = f"PRC-{cid[-6:]}-{loc+1:03d}"
            npi_type2 = f"2{rng.integers(100000000, 999999999)}"

            if cl["client_type"] == "dso":
                pname = f"{cl['client_name']} - Location {loc+1}"
            elif n_locs > 1:
                pname = f"{cl['client_name']} - Office {loc+1}"
            else:
                pname = cl["client_name"]

            # Assign initial address
            addr = rng.choice(addr_keys)
            practice_key_ctr += 1
            pk = f"PRCK-{practice_key_ctr:07d}"

            will_move = rng.random() < move_pct
            if will_move:
                # Move happens at a random point in the date range
                move_day = rng.integers(30, max(31, (end_dt - start_dt).days - 30))
                move_date = start_dt + timedelta(days=int(move_day))

                # Original row (now expired)
                rows.append({
                    "practice_key": pk, "practice_id": practice_id,
                    "practice_name": pname, "npi_type2": npi_type2,
                    "client_id": cid,
                    "address_key": addr,
                    "effective_date": start_dt.strftime("%Y-%m-%d"),
                    "end_date": (move_date - timedelta(days=1)).strftime("%Y-%m-%d"),
                    "is_current": False,
                })

                # New row with new address
                new_addr = rng.choice(addr_keys)
                while new_addr == addr and len(addr_keys) > 1:
                    new_addr = rng.choice(addr_keys)
                practice_key_ctr += 1
                pk2 = f"PRCK-{practice_key_ctr:07d}"
                rows.append({
                    "practice_key": pk2, "practice_id": practice_id,
                    "practice_name": pname, "npi_type2": npi_type2,
                    "client_id": cid,
                    "address_key": new_addr,
                    "effective_date": move_date.strftime("%Y-%m-%d"),
                    "end_date": "9999-12-31",
                    "is_current": True,
                })
                practice_natural_ids[practice_id] = [pk, pk2]
            else:
                rows.append({
                    "practice_key": pk, "practice_id": practice_id,
                    "practice_name": pname, "npi_type2": npi_type2,
                    "client_id": cid,
                    "address_key": addr,
                    "effective_date": start_dt.strftime("%Y-%m-%d"),
                    "end_date": "9999-12-31",
                    "is_current": True,
                })
                practice_natural_ids[practice_id] = [pk]

    return pd.DataFrame(rows), practice_natural_ids


# ==============================================================================
# PRACTITIONER GENERATION (NPI Type 1)
# ==============================================================================

def generate_practitioners(practices_df, config, rng):
    """
    Generate dim_practitioner (NPI Type 1 individuals).
    Number of practitioners per practice depends on practice size.
    """
    rows = []
    prac_ctr = 0
    spec_names = [s[0] for s in SPECIALTIES]
    spec_creds = [s[1] for s in SPECIALTIES]
    spec_weights = np.array([s[2] for s in SPECIALTIES])
    spec_weights = spec_weights / spec_weights.sum()

    # Group practices by client to determine size
    client_practices = practices_df[practices_df["is_current"]].groupby("client_id")

    used_npi = set()
    practitioner_map = {}  # practice_id → list of practitioner_keys

    for cid, grp in client_practices:
        n_practices = len(grp)
        for _, prac in grp.iterrows():
            pid = prac["practice_id"]
            # Determine practitioners per practice
            if "dso" in prac.get("client_id", "").lower() or n_practices > 5:
                n_docs = rng.integers(3, 12)
            elif n_practices > 1:
                n_docs = rng.integers(2, 6)
            else:
                n_docs = rng.integers(1, 4)

            prac_practitioners = []
            for _ in range(n_docs):
                prac_ctr += 1
                while True:
                    npi = f"1{rng.integers(100000000, 999999999)}"
                    if npi not in used_npi: used_npi.add(npi); break

                si = rng.choice(len(SPECIALTIES), p=spec_weights)
                fn = rng.choice(FIRST_NAMES)
                ln = rng.choice(LAST_NAMES)
                pk = f"PROV-{prac_ctr:07d}"

                rows.append({
                    "practitioner_key": pk,
                    "npi_type1": npi,
                    "first_name": fn, "last_name": ln,
                    "full_name": f"{fn} {ln}, {spec_creds[si]}",
                    "credential": spec_creds[si],
                    "specialty": spec_names[si],
                    "taxonomy_code": f"1223{'G' if 'General' in spec_names[si] else 'S' if 'Oral' in spec_names[si] else 'P' if 'Pedia' in spec_names[si] else 'D'}0001X",
                })
                prac_practitioners.append(pk)

            practitioner_map[pid] = prac_practitioners

    return pd.DataFrame(rows), practitioner_map


# ==============================================================================
# PRACTITIONER AFFILIATION (models mobility)
# ==============================================================================

def generate_affiliations(practices_df, practitioners_df, practitioner_map, config, rng, addresses_df=None):
    """
    Generate dim_practitioner_affiliation.
    Models:
    - Primary affiliations (where each practitioner mainly works)
    - Practitioner switches (leaves one practice, joins another)
    - Concurrent affiliations (floaters in DSOs working at 2+ locations)
    """
    start_dt = pd.to_datetime(config["start_date"])
    end_dt = pd.to_datetime(config["end_date"])
    switch_rate = config["pct_practitioners_who_switch"]
    concurrent_rate = config["pct_practitioners_concurrent"]

    rows = []
    aff_ctr = 0

    # Build reverse map: practitioner_key → original practice_id
    prov_to_practice = {}
    for pid, provs in practitioner_map.items():
        for pk in provs:
            prov_to_practice[pk] = pid

    # All practice IDs for reassignment
    current_practices = practices_df[practices_df["is_current"]]
    all_practice_ids = current_practices["practice_id"].tolist()
    # DSO practice IDs for concurrent floating
    dso_practices = current_practices[current_practices["client_id"].str.contains("CLT-")]
    # Group by client for DSO floating
    client_practice_map = current_practices.groupby("client_id")["practice_id"].apply(list).to_dict()

    # Build state-constrained practice lookup for geographic realism
    # practice_id → state, then state → list of practice_ids
    practice_state_map = {}
    state_practice_map = {}
    if addresses_df is not None:
        addr_state = addresses_df.set_index("address_key")["state"].to_dict()
        for _, row in current_practices.iterrows():
            state = addr_state.get(row["address_key"])
            if state:
                practice_state_map[row["practice_id"]] = state
                state_practice_map.setdefault(state, []).append(row["practice_id"])

    def nearby_practice_ids(origin_pid):
        """Return practice IDs in the same state or a neighboring state."""
        state = practice_state_map.get(origin_pid)
        if not state:
            return all_practice_ids
        allowed_states = {state} | set(STATE_NEIGHBORS.get(state, []))
        candidates = [pid for s in allowed_states for pid in state_practice_map.get(s, [])]
        return candidates if candidates else all_practice_ids

    for pk, orig_pid in prov_to_practice.items():
        aff_ctr += 1
        roll_switch = rng.random()
        roll_concurrent = rng.random()

        if roll_switch < switch_rate:
            # Practitioner switches practices mid-period
            switch_day = rng.integers(30, max(31, (end_dt - start_dt).days - 30))
            switch_date = start_dt + timedelta(days=int(switch_day))

            # Old affiliation
            rows.append({
                "affiliation_key": f"AFF-{aff_ctr:08d}",
                "practitioner_key": pk,
                "practice_id": orig_pid,
                "affiliation_type": "primary",
                "effective_date": start_dt.strftime("%Y-%m-%d"),
                "end_date": (switch_date - timedelta(days=1)).strftime("%Y-%m-%d"),
                "is_current": False,
            })

            # New practice (different from original, constrained to nearby states)
            candidates = [p for p in nearby_practice_ids(orig_pid) if p != orig_pid]
            if not candidates:
                candidates = [p for p in all_practice_ids if p != orig_pid]
            new_pid = rng.choice(candidates)

            aff_ctr += 1
            rows.append({
                "affiliation_key": f"AFF-{aff_ctr:08d}",
                "practitioner_key": pk,
                "practice_id": new_pid,
                "affiliation_type": "primary",
                "effective_date": switch_date.strftime("%Y-%m-%d"),
                "end_date": "9999-12-31",
                "is_current": True,
            })

        elif roll_concurrent < concurrent_rate:
            # Practitioner floats at 2+ locations (common in DSOs)
            rows.append({
                "affiliation_key": f"AFF-{aff_ctr:08d}",
                "practitioner_key": pk,
                "practice_id": orig_pid,
                "affiliation_type": "primary",
                "effective_date": start_dt.strftime("%Y-%m-%d"),
                "end_date": "9999-12-31",
                "is_current": True,
            })

            # Find sibling practices (same client) for floating
            orig_client = current_practices.loc[
                current_practices["practice_id"] == orig_pid, "client_id"
            ]
            if len(orig_client) > 0:
                cid = orig_client.iloc[0]
                siblings = client_practice_map.get(cid, [])
                other_siblings = [s for s in siblings if s != orig_pid]
                if other_siblings:
                    float_pid = rng.choice(other_siblings)
                else:
                    candidates = [p for p in nearby_practice_ids(orig_pid) if p != orig_pid]
                    float_pid = rng.choice(candidates if candidates else all_practice_ids)
            else:
                candidates = [p for p in nearby_practice_ids(orig_pid) if p != orig_pid]
                float_pid = rng.choice(candidates if candidates else all_practice_ids)

            aff_ctr += 1
            float_start_day = rng.integers(0, max(1, (end_dt - start_dt).days // 2))
            rows.append({
                "affiliation_key": f"AFF-{aff_ctr:08d}",
                "practitioner_key": pk,
                "practice_id": float_pid,
                "affiliation_type": "float",
                "effective_date": (start_dt + timedelta(days=int(float_start_day))).strftime("%Y-%m-%d"),
                "end_date": "9999-12-31",
                "is_current": True,
            })
        else:
            # Normal: stays at one practice the whole time
            rows.append({
                "affiliation_key": f"AFF-{aff_ctr:08d}",
                "practitioner_key": pk,
                "practice_id": orig_pid,
                "affiliation_type": "primary",
                "effective_date": start_dt.strftime("%Y-%m-%d"),
                "end_date": "9999-12-31",
                "is_current": True,
            })

    return pd.DataFrame(rows)


# ==============================================================================
# ORGANIZATION GENERATION
# ==============================================================================

def generate_clients(config, rng):
    rows=[]; c=1000
    def a(nm,ct,su,sz,v,l=1):
        nonlocal c; c+=1
        rows.append(dict(client_id=f"ORG-{c:06d}",client_name=nm,client_type=ct,
                         client_subtype=su,size_tier=sz,monthly_claim_volume_base=v,num_locations=l))
    u=set()
    def un():
        while True:
            n=f"{rng.choice(PRACTICE_PREFIXES)} {rng.choice(PRACTICE_SUFFIXES)}"
            if n not in u: u.add(n); return n
    for _ in range(config["num_solo_practices"]): a(un(),"practice","solo_practice","small",int(rng.uniform(250,650)))
    for _ in range(config["num_small_group_practices"]): a(un(),"practice","small_group","small",int(rng.uniform(600,2000)),int(rng.choice([1,1,1,2,2,3])))
    for _ in range(config["num_medium_group_practices"]): a(un(),"practice","medium_group","medium",int(rng.uniform(2000,6000)),int(rng.uniform(2,8)))
    dp=list(DSO_NAMES);rng.shuffle(dp);di=0
    for _ in range(config["num_small_dsos"]): l=int(rng.uniform(10,30));a(dp[di%len(dp)],"dso","small_dso","medium",l*int(rng.uniform(350,550)),l);di+=1
    for _ in range(config["num_medium_dsos"]): l=int(rng.uniform(30,150));a(dp[di%len(dp)],"dso","medium_dso","large",l*int(rng.uniform(350,500)),l);di+=1
    for _ in range(config["num_large_dsos"]): l=int(rng.uniform(150,500));a(dp[di%len(dp)],"dso","large_dso","enterprise",l*int(rng.uniform(300,480)),l);di+=1
    pp=list(NATIONAL_PAYER_NAMES);rng.shuffle(pp)
    for i in range(config["num_national_payers"]): a(pp[i%len(pp)],"payer","national_payer","enterprise",0)
    pp=list(REGIONAL_PAYER_NAMES);rng.shuffle(pp)
    for i in range(config["num_regional_payers"]): a(pp[i%len(pp)],"payer","regional_payer","large",0)
    for i in range(config["num_small_payers"]): a(SMALL_PAYER_NAMES[i%len(SMALL_PAYER_NAMES)],"payer","small_payer","small",0)
    for i in range(config["num_large_pms_vendors"]): a(PMS_L[i%len(PMS_L)],"pms_vendor","large_pms","enterprise",0)
    for i in range(config["num_medium_pms_vendors"]): a(PMS_M[i%len(PMS_M)],"pms_vendor","medium_pms","large",0)
    for i in range(config["num_small_pms_vendors"]): a(PMS_S[i%len(PMS_S)],"pms_vendor","small_pms","medium",0)
    tp=list(TP_N);rng.shuffle(tp)
    for i in range(config["num_trading_partners"]): a(tp[i%len(tp)],"trading_partner","trading_partner","large",0)
    a(CLEARINGHOUSE_NAME,"clearinghouse","clearinghouse","enterprise",0)
    clients = pd.DataFrame(rows)
    return apply_client_lifecycle(clients, config, rng)


def apply_organization_scale(config, scale):
    """Scale operating organizations while retaining the full payer market."""
    for key in config:
        if (
            key.startswith("num_")
            and not key.endswith("_payers")
            and isinstance(config[key], int)
        ):
            config[key] = max(1, int(config[key] * scale))


def payer_assignment_probabilities(organizations, config):
    """Return payer IDs and synthetic market-share probabilities.

    Segment shares control the national/regional/small mix. A power-law curve
    within each segment prevents payers of the same tier from receiving equal
    claim counts. Names are shuffled during organization generation, so these
    weights are synthetic and do not imply market share for a named company.
    """
    id_column = (
        "client_id"
        if "client_id" in organizations.columns
        else "organization_id"
    )
    type_column = (
        "client_type"
        if "client_type" in organizations.columns
        else "organization_type"
    )
    subtype_column = (
        "client_subtype"
        if "client_subtype" in organizations.columns
        else "organization_subtype"
    )
    payers = organizations.loc[
        organizations[type_column] == "payer",
        [id_column, subtype_column],
    ].copy()
    if payers.empty:
        raise ValueError("At least one payer organization is required")

    segment_shares = config["payer_claim_share_by_subtype"]
    concentration = config["payer_concentration_by_subtype"]
    present_subtypes = payers[subtype_column].unique()
    present_share = sum(
        segment_shares.get(subtype, 0) for subtype in present_subtypes
    )
    if present_share <= 0:
        raise ValueError("Payer segment claim shares must sum to more than zero")

    probabilities = pd.Series(0.0, index=payers.index)
    for subtype, segment in payers.groupby(subtype_column, sort=False):
        segment_share = segment_shares.get(subtype, 0) / present_share
        exponent = concentration.get(subtype, 1.0)
        ranks = np.arange(1, len(segment) + 1, dtype=float)
        within_segment = np.power(ranks, -exponent)
        within_segment /= within_segment.sum()
        probabilities.loc[segment.index] = segment_share * within_segment

    probabilities /= probabilities.sum()
    return payers[id_column].tolist(), probabilities.to_numpy()


def apply_client_lifecycle(clients_df, config, rng):
    """
    Add organization-level lifecycle fields.

    Churn is modeled for independent practices and DSOs. The configured rate is
    applied independently to each eligible organization type.
    """
    churn_rate = config["organization_churn_rate"]
    if not 0 <= churn_rate <= 1:
        raise ValueError("organization_churn_rate must be between 0 and 1")

    clients = clients_df.copy()
    clients["client_status"] = "active"
    clients["client_start_date"] = config["start_date"]
    clients["client_end_date"] = "9999-12-31"
    clients["cancellation_reason"] = None

    start_dt = pd.to_datetime(config["start_date"])
    end_dt = pd.to_datetime(config["end_date"])
    period_days = (end_dt - start_dt).days
    if period_days < 2 or churn_rate == 0:
        return clients

    earliest_day = max(1, int(period_days * 0.20))
    latest_day = max(earliest_day, int(period_days * 0.90))
    reasons = {
        "practice": [
            "practice_closed",
            "switched_clearinghouse",
            "price",
            "service_dissatisfaction",
        ],
        "dso": [
            "dso_consolidation",
            "switched_clearinghouse",
            "price",
            "service_dissatisfaction",
        ],
    }

    for client_type, type_reasons in reasons.items():
        eligible = clients.index[clients["client_type"] == client_type].to_numpy()
        churn_count = min(len(eligible), int(round(len(eligible) * churn_rate)))
        if churn_count == 0:
            continue

        churned_indices = rng.choice(eligible, size=churn_count, replace=False)
        for idx in churned_indices:
            churn_day = int(rng.integers(earliest_day, latest_day + 1))
            clients.at[idx, "client_status"] = "cancelled"
            clients.at[idx, "client_end_date"] = (
                start_dt + timedelta(days=churn_day)
            ).strftime("%Y-%m-%d")
            clients.at[idx, "cancellation_reason"] = rng.choice(type_reasons)

    return clients


# ==============================================================================
# CONTRACT GENERATION
# ==============================================================================

def generate_contracts(clients_df, config, rng):
    payer_paid_pct = config["pct_independent_practices_payer_paid"]
    if not 0 <= payer_paid_pct <= 1:
        raise ValueError("pct_independent_practices_payer_paid must be between 0 and 1")

    payer_paid_products = ("claim", "eligibility", "attachment")
    independent_practices = clients_df.loc[
        clients_df["client_type"] == "practice", "client_id"
    ].to_numpy()
    sponsored_count = min(
        len(independent_practices),
        int(round(len(independent_practices) * payer_paid_pct)),
    )
    sponsored_clients = (
        rng.choice(independent_practices, size=sponsored_count, replace=False)
        if sponsored_count
        else []
    )

    free_client_products = set()
    for client_id in sponsored_clients:
        product_count = int(rng.integers(1, len(payer_paid_products) + 1))
        free_products = rng.choice(
            payer_paid_products, size=product_count, replace=False
        )
        free_client_products.update((client_id, product) for product in free_products)

    rows=[]; ctr=0; s=config["start_date"]
    for _,cl in clients_df.iterrows():
        ct=cl["client_type"];sz=cl["size_tier"]
        for rc in CMAP.get(ct,[]):
            lo,hi=FEE[rc];ic=rc.startswith("COST-");m=REVENUE_CODES[rc]
            payment_type = (
                "free_to_client"
                if (cl["client_id"], m["product"]) in free_client_products
                else "paid_by_client"
            )
            nt={"enterprise":rng.choice([3,4,5]),"large":rng.choice([2,3,4]),
                "medium":rng.choice([1,2,3]),"small":rng.choice([1,1,2])}[sz]
            sf={"enterprise":0.65,"large":0.75,"medium":0.85,"small":1.0}[sz]
            if ic: sf={"enterprise":0.7,"large":0.8,"medium":0.9,"small":1.0}[sz]
            bf=round(rng.uniform(lo,hi)*sf,4); mv=cl["monthly_claim_volume_base"]
            px=f"{'CST' if ic else 'REV'}-{ct[:3].upper()}"
            for t in range(nt):
                ctr+=1
                if nt==1: fl,ce,tf=0,999999999,bf
                else:
                    fl=int(mv*(t/nt));ce=int(mv*((t+1)/nt)) if t<nt-1 else 999999999
                    d=rng.uniform(0.08,0.15); tf=round(bf*(1+d*t) if ic else bf*(1-d*t),4)
                rows.append(dict(
                    contract_key=f"CTR-{ctr:08d}",client_id=cl["client_id"],
                    client_name=cl["client_name"],client_type=ct,
                    client_subtype=cl["client_subtype"],size_tier=sz,
                    product=m["product"],transaction_direction=m["direction"],
                    revenue_code=rc,revenue_code_desc=m["desc"],
                    contract_code=f"{px}-{cl['client_id'][-6:]}-T{t+1}",
                    tier_level=t+1,tier_volume_floor=fl,tier_volume_ceiling=ce,
                    fee_per_transaction=tf,fee_type="cost" if ic else "revenue",
                    client_payment_type=payment_type,
                    effective_date=s,expiration_date=cl["client_end_date"]))
    return pd.DataFrame(rows)


def generate_client_product_subscriptions(clients_df, contracts_df):
    """
    Build one subscription row per client and revenue-generating product.

    Product availability, payment type, and start date come from dim_contract.
    Client lifecycle fields determine whether the subscription remains active or
    was cancelled.
    """
    client_lookup = clients_df.set_index("client_id").to_dict("index")
    revenue_contracts = contracts_df[contracts_df["fee_type"] == "revenue"]
    rows = []

    grouped = revenue_contracts.groupby(["client_id", "product"], sort=True)
    for subscription_ctr, ((client_id, product), product_contracts) in enumerate(
        grouped, start=1
    ):
        client = client_lookup[client_id]
        payment_types = product_contracts["client_payment_type"].unique()
        if len(payment_types) != 1:
            raise ValueError(
                f"Inconsistent client_payment_type for {client_id}/{product}"
            )

        rows.append({
            "subscription_key": f"SUB-{subscription_ctr:08d}",
            "client_id": client_id,
            "client_name": client["client_name"],
            "client_type": client["client_type"],
            "product": product,
            "client_payment_type": payment_types[0],
            "status": client["client_status"],
            "start_date": product_contracts["effective_date"].min(),
            "end_date": client["client_end_date"],
            "cancellation_reason": client["cancellation_reason"],
        })

    return pd.DataFrame(rows)


# ==============================================================================
# VOLUME + TIER HELPERS
# ==============================================================================

def get_weekday_volume_factor(date, config):
    dow=date.weekday()
    if dow>=5: return config["weekend_volume_factor"]
    if dow==4: return 0.90
    if dow==0: return 1.08
    return 1.0


def get_calendar_trend_factor(date, config):
    doy=date.timetuple().tm_yday; a=config["seasonal_amplitude"]
    s=1.0+a*(0.5*np.sin(2*np.pi*(doy-90)/365)+0.5*np.sin(2*np.pi*(doy-245)/365))
    start=pd.to_datetime(config["start_date"])
    g=(1+config["annual_growth_rate"])**((date-start).days/365.25)
    return s*g


def get_daily_volume_factor(date, config):
    return (
        get_weekday_volume_factor(date, config)
        * get_calendar_trend_factor(date, config)
    )

def resolve_tier(tl, mv):
    for t in tl:
        if t["tier_volume_floor"]<=mv<t["tier_volume_ceiling"]: return t
    return tl[-1]


# ==============================================================================
# PROVIDER LOOKUP FOR TRANSACTIONS
# ==============================================================================

def build_provider_lookup(affiliations_df, practices_df):
    """
    Build a lookup: for a given client_id + date → list of
    (practitioner_key, practice_key, service_address_key).
    Returns a dict: client_id → list of affiliation records with resolved practice_keys.
    """
    # Merge affiliations with practice SCD2 to get practice_key and address_key
    aff = affiliations_df.copy()
    aff["effective_date"] = pd.to_datetime(aff["effective_date"])
    aff["end_date"] = pd.to_datetime(
        aff["end_date"], errors="coerce"
    ).fillna(pd.Timestamp.max.normalize())

    prac = practices_df.copy()
    prac["effective_date"] = pd.to_datetime(prac["effective_date"])
    prac["end_date"] = pd.to_datetime(
        prac["end_date"], errors="coerce"
    ).fillna(pd.Timestamp.max.normalize())

    # Index by client for fast lookup
    prac_by_pid = {}
    for _, p in prac.iterrows():
        prac_by_pid.setdefault(p["practice_id"], []).append(p.to_dict())

    # Build: client_id → list of {practitioner_key, practice_id, aff_eff, aff_end, ...}
    client_providers = {}
    for _, a in aff.iterrows():
        pid = a["practice_id"]
        prac_records = prac_by_pid.get(pid, [])
        if not prac_records:
            continue
        # Get client_id from practice
        cid = prac_records[0].get("client_id")
        if not cid:
            continue
        client_providers.setdefault(cid, []).append({
            "practitioner_key": a["practitioner_key"],
            "practice_id": pid,
            "aff_eff": a["effective_date"],
            "aff_end": a["end_date"],
            "prac_records": prac_records,  # SCD2 rows
        })

    return client_providers


def pick_provider_for_date(provider_list, date, rng):
    """Pick a random active practitioner and resolve practice_key + address for the date."""
    active = []
    for p in provider_list:
        if p["aff_eff"] <= date <= p["aff_end"]:
            # Resolve SCD2 practice row
            for pr in p["prac_records"]:
                if pd.to_datetime(pr["effective_date"]) <= date <= pd.to_datetime(pr["end_date"]):
                    active.append({
                        "practitioner_key": p["practitioner_key"],
                        "practice_key": pr["practice_key"],
                        "practice_id": pr["practice_id"],
                        "npi_type2": pr["npi_type2"],
                        "service_address_key": pr["address_key"],
                    })
                    break
    if not active:
        return None
    return active[rng.integers(0, len(active))]


def iter_month_windows(start_date, end_date):
    """Yield bounded monthly windows and their share of the full month."""
    start_date = pd.Timestamp(start_date).normalize()
    end_date = pd.Timestamp(end_date).normalize()
    first_month = start_date.replace(day=1)
    for month_start in pd.date_range(first_month, end_date, freq="MS"):
        full_month_end = month_start + pd.offsets.MonthEnd(0)
        window_start = max(month_start, start_date)
        window_end = min(full_month_end, end_date)
        if window_end < window_start:
            continue
        fraction = (
            (window_end - window_start).days + 1
        ) / full_month_end.day
        yield window_start, window_end, fraction


# ==============================================================================
# TRANSACTION GENERATION (daily aggregate grain with provider context)
# ==============================================================================

def generate_transactions(clients_df, contracts_df, config, rng,
                          client_providers, practices_df):
    start_dt = pd.to_datetime(config["start_date"])
    end_dt = pd.to_datetime(config["end_date"])
    dates = pd.date_range(start_dt, end_dt, freq="D")

    ci = {}
    for _, c in contracts_df.iterrows():
        k = (c["client_id"], c["revenue_code"])
        ci.setdefault(k, []).append(c.to_dict())
    for k in ci: ci[k].sort(key=lambda x: x["tier_level"])

    transactions = []
    txn_ctr = 0

    months = pd.date_range(start_dt, end_dt, freq="MS")
    print(f"  Processing {len(months)} months for {len(clients_df)} clients...")

    for mi, ms in enumerate(months):
        me = min(ms + pd.offsets.MonthEnd(0), end_dt)
        mdates = pd.date_range(ms, me, freq="D")
        if mi % 3 == 0:
            print(f"    [{mi+1}/{len(months)}] {ms.strftime('%Y-%m')} ({txn_ctr:,} rows)")

        for _, cl in clients_df.iterrows():
            cid = cl["client_id"]; ctype = cl["client_type"]
            bv = cl["monthly_claim_volume_base"]
            client_active_end = (
                end_dt
                if cl["client_status"] == "active"
                else min(pd.to_datetime(cl["client_end_date"]), end_dt)
            )
            if ms > client_active_end:
                continue
            client_dates = mdates[mdates <= client_active_end]
            mid_m = ms + timedelta(days=14)
            mf = get_daily_volume_factor(mid_m, config)
            est_mc = int(bv * mf)

            ckeys = [k for k in ci if k[0] == cid]
            prov_list = client_providers.get(cid, [])

            for (_, rc) in ckeys:
                meta = REVENUE_CODES[rc]; prod = meta["product"]
                dirn = meta["direction"]; is_cost = rc.startswith("COST-")
                has_prov = meta.get("has_provider", False)

                vr = VOL.get(prod, 1.0)
                if ctype == "trading_partner": vr *= config["trading_partner_routing_pct"]
                if ctype == "tech_vendor":
                    if prod == "era": vr *= config["tech_vendor_copy_pct_era"]
                    elif prod == "eligibility": vr *= config["tech_vendor_copy_pct_elig"]

                est_mv = int(est_mc * vr)
                tier = resolve_tier(ci[(cid, rc)], est_mv)
                fee = tier["fee_per_transaction"]
                acct = ACCT_COST if is_cost else ACCT.get(ctype, "ACCT-AR-OTHER")

                for date in client_dates:
                    dvf = get_daily_volume_factor(date, config)
                    raw = (bv * vr * dvf) / 22.0
                    noise = rng.uniform(0.85, 1.15)
                    dc = max(1, int(raw * noise))

                    if date.weekday() >= 5 and dc < 2 and rng.random() > 0.3:
                        continue

                    # Resolve provider info if applicable
                    prov_key = None; prac_key = None; prac_id = None
                    npi2 = None; svc_addr = None

                    if has_prov is True and prov_list:
                        prov = pick_provider_for_date(prov_list, date, rng)
                        if prov:
                            prov_key = prov["practitioner_key"]
                            prac_key = prov["practice_key"]
                            prac_id = prov["practice_id"]
                            npi2 = prov["npi_type2"]
                            svc_addr = prov["service_address_key"]
                    elif has_prov == "practice_only" and prov_list:
                        # Eligibility: submitting practice only, no performing provider
                        prov = pick_provider_for_date(prov_list, date, rng)
                        if prov:
                            prac_key = prov["practice_key"]
                            prac_id = prov["practice_id"]
                            npi2 = prov["npi_type2"]
                            svc_addr = prov["service_address_key"]

                    txn_ctr += 1
                    total = round(dc * fee, 2)
                    transactions.append({
                        "transaction_key": f"TXN-{txn_ctr:012d}",
                        "contract_key": tier["contract_key"],
                        "client_id": cid,
                        "client_name": cl["client_name"],
                        "client_type": ctype,
                        "client_subtype": cl["client_subtype"],
                        "product": prod,
                        "transaction_direction": dirn,
                        "revenue_code": rc,
                        "contract_code": tier["contract_code"],
                        "tier_level": tier["tier_level"],
                        "client_payment_type": tier["client_payment_type"],
                        "transaction_date": date.strftime("%Y-%m-%d"),
                        "transaction_month": date.strftime("%Y-%m"),
                        "day_of_week": date.strftime("%A"),
                        "accounting_system_id": acct,
                        "transaction_count": dc,
                        "fee_per_transaction": fee,
                        "total_amount": total,
                        "fee_type": "cost" if is_cost else "revenue",
                        "performing_practitioner_key": prov_key,
                        "submitting_practice_key": prac_key,
                        "submitting_practice_id": prac_id,
                        "submitting_npi_type2": npi2,
                        "service_address_key": svc_addr,
                    })

    print(f"  Generated {txn_ctr:,} rows.")
    return pd.DataFrame(transactions)


# ==============================================================================
# VALIDATION
# ==============================================================================

def validate_generated_data(
    addresses,
    practices,
    practitioners,
    affiliations,
    clients,
    contracts,
    subscriptions,
    transactions,
):
    """Validate keys, lifecycle rules, sponsorship rules, and billing cutoffs."""
    def assert_unique(df, column, table_name):
        if df[column].duplicated().any():
            raise ValueError(f"{table_name}.{column} contains duplicate values")

    def assert_fk(child, child_column, parent, parent_column, relationship):
        child_values = set(child[child_column].dropna())
        parent_values = set(parent[parent_column].dropna())
        orphans = child_values - parent_values
        if orphans:
            raise ValueError(
                f"{relationship} contains {len(orphans)} orphaned key values"
            )

    for df, column, table_name in [
        (addresses, "address_key", "dim_address"),
        (practices, "practice_key", "dim_practice"),
        (practitioners, "practitioner_key", "dim_practitioner"),
        (affiliations, "affiliation_key", "dim_practitioner_affiliation"),
        (clients, "client_id", "dim_client"),
        (contracts, "contract_key", "dim_contract"),
        (subscriptions, "subscription_key", "client_product_subscription"),
        (transactions, "transaction_key", "fact_daily_billing"),
    ]:
        assert_unique(df, column, table_name)

    for child, child_column, parent, parent_column, relationship in [
        (practices, "address_key", addresses, "address_key", "practice/address"),
        (practices, "client_id", clients, "client_id", "practice/client"),
        (
            affiliations,
            "practitioner_key",
            practitioners,
            "practitioner_key",
            "affiliation/practitioner",
        ),
        (
            affiliations,
            "practice_id",
            practices,
            "practice_id",
            "affiliation/practice",
        ),
        (contracts, "client_id", clients, "client_id", "contract/client"),
        (
            subscriptions,
            "client_id",
            clients,
            "client_id",
            "subscription/client",
        ),
        (
            transactions,
            "contract_key",
            contracts,
            "contract_key",
            "billing/contract",
        ),
        (transactions, "client_id", clients, "client_id", "billing/client"),
        (
            transactions,
            "performing_practitioner_key",
            practitioners,
            "practitioner_key",
            "billing/practitioner",
        ),
        (
            transactions,
            "submitting_practice_key",
            practices,
            "practice_key",
            "billing/practice",
        ),
        (
            transactions,
            "service_address_key",
            addresses,
            "address_key",
            "billing/address",
        ),
    ]:
        assert_fk(child, child_column, parent, parent_column, relationship)

    allowed_payment_types = {"free_to_client", "paid_by_client"}
    if not set(contracts["client_payment_type"]).issubset(allowed_payment_types):
        raise ValueError("dim_contract contains an invalid client_payment_type")
    if not set(subscriptions["client_payment_type"]).issubset(allowed_payment_types):
        raise ValueError(
            "client_product_subscription contains an invalid client_payment_type"
        )

    free_contracts = contracts[
        contracts["client_payment_type"] == "free_to_client"
    ]
    if not free_contracts["client_type"].eq("practice").all():
        raise ValueError("Only independent practices may have free_to_client contracts")
    if not free_contracts["product"].isin(
        ["claim", "eligibility", "attachment"]
    ).all():
        raise ValueError(
            "free_to_client is limited to claim, eligibility, and attachment"
        )

    payment_counts = contracts.groupby(["client_id", "product"])[
        "client_payment_type"
    ].nunique()
    if payment_counts.gt(1).any():
        raise ValueError("A client/product has inconsistent contract payment types")

    if subscriptions.duplicated(["client_id", "product"]).any():
        raise ValueError(
            "client_product_subscription must have one row per client/product"
        )
    expected_subscriptions = set(
        map(
            tuple,
            contracts.loc[
                contracts["fee_type"] == "revenue", ["client_id", "product"]
            ].drop_duplicates().to_numpy(),
        )
    )
    actual_subscriptions = set(
        map(tuple, subscriptions[["client_id", "product"]].to_numpy())
    )
    if actual_subscriptions != expected_subscriptions:
        raise ValueError(
            "client_product_subscription does not match revenue contract products"
        )

    cancelled_clients = clients[clients["client_status"] == "cancelled"]
    if cancelled_clients["cancellation_reason"].isna().any():
        raise ValueError("Cancelled clients must have a cancellation reason")
    if clients.loc[
        clients["client_status"] == "active", "cancellation_reason"
    ].notna().any():
        raise ValueError("Active clients cannot have a cancellation reason")

    lifecycle = clients.set_index("client_id")[
        ["client_status", "client_end_date"]
    ]
    subscription_lifecycle = subscriptions.join(
        lifecycle, on="client_id", rsuffix="_client"
    )
    if not subscription_lifecycle["status"].eq(
        subscription_lifecycle["client_status"]
    ).all():
        raise ValueError("Subscription status does not match client lifecycle")
    if not subscription_lifecycle["end_date"].eq(
        subscription_lifecycle["client_end_date"]
    ).all():
        raise ValueError("Subscription end date does not match client lifecycle")

    billing_lifecycle = transactions.join(
        lifecycle["client_end_date"], on="client_id"
    )
    if (
        billing_lifecycle["transaction_date"]
        > billing_lifecycle["client_end_date"]
    ).any():
        raise ValueError("Billing transactions exist after client churn")

    contract_expirations = contracts.set_index("contract_key")["expiration_date"]
    billing_contracts = transactions.join(
        contract_expirations, on="contract_key"
    )
    if (
        billing_contracts["transaction_date"]
        > billing_contracts["expiration_date"]
    ).any():
        raise ValueError("Billing transactions exist after contract expiration")


# ==============================================================================
# MAIN
# ==============================================================================

def main():
    p = argparse.ArgumentParser(description="Dental clearinghouse synthetic data with provider dimensions")
    p.add_argument("--start-date", type=str)
    p.add_argument("--end-date", type=str)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--output-dir", type=str, default=".")
    p.add_argument("--format", choices=["csv", "parquet"], default="csv")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--client-churn-rate", type=float)
    p.add_argument("--payer-paid-practice-pct", type=float)
    a = p.parse_args()

    cfg = CONFIG.copy()
    if a.start_date: cfg["start_date"] = a.start_date
    if a.end_date:   cfg["end_date"] = a.end_date
    if a.output_dir: cfg["output_dir"] = a.output_dir
    if a.format:     cfg["output_format"] = a.format
    if a.client_churn_rate is not None:
        cfg["client_churn_rate"] = a.client_churn_rate
    if a.payer_paid_practice_pct is not None:
        cfg["pct_independent_practices_payer_paid"] = a.payer_paid_practice_pct
    cfg["seed"] = a.seed
    sc = a.scale
    apply_organization_scale(cfg, sc)

    rng = np.random.default_rng(cfg["seed"])
    os.makedirs(cfg["output_dir"], exist_ok=True)

    print("=" * 65)
    print("DENTAL CLEARINGHOUSE DATA GENERATOR")
    print("  With provider dimensions & practitioner mobility")
    print("=" * 65)
    print(f"Date range: {cfg['start_date']} → {cfg['end_date']}")
    print(f"Scale:      {sc}x")
    print(f"Client churn rate: {cfg['client_churn_rate']:.1%}")
    print(
        "Payer-paid independent practices: "
        f"{cfg['pct_independent_practices_payer_paid']:.1%}\n"
    )

    # 1. Clients
    print("Step 1: Clients...")
    clients = generate_clients(cfg, rng)
    print(f"  {len(clients):,} clients")
    for ct, n in clients["client_type"].value_counts().sort_index().items():
        print(f"    {ct}: {n:,}")
    print(f"  {(clients['client_status'] == 'cancelled').sum():,} churned clients")

    # 2. Addresses
    print("\nStep 2: Addresses...")
    total_locs = clients.loc[clients["client_type"].isin(["practice","dso"]), "num_locations"].sum()
    # Generate more addresses than locations (extras for movers)
    n_addr = int(total_locs * 1.3) + 50
    addresses = generate_addresses(n_addr, rng)
    print(f"  {len(addresses):,} addresses")

    # 3. Practices (SCD2, NPI Type 2)
    print("\nStep 3: Practices (SCD2, NPI Type 2)...")
    practice_clients = clients[clients["client_type"].isin(["practice", "dso"])]
    practices, practice_nat_ids = generate_practices(practice_clients, addresses, cfg, rng)
    n_moved = sum(1 for v in practice_nat_ids.values() if len(v) > 1)
    print(f"  {len(practices):,} practice rows ({practices['practice_id'].nunique()} unique practices)")
    print(f"  {n_moved} practices changed address (SCD2 versioned)")

    # 4. Practitioners (NPI Type 1)
    print("\nStep 4: Practitioners (NPI Type 1)...")
    practitioners, prac_map = generate_practitioners(practices, cfg, rng)
    print(f"  {len(practitioners):,} practitioners")
    for spec, n in practitioners["specialty"].value_counts().head(5).items():
        print(f"    {spec}: {n:,}")

    # 5. Affiliations (mobility bridge)
    print("\nStep 5: Practitioner affiliations (mobility)...")
    affiliations = generate_affiliations(practices, practitioners, prac_map, cfg, rng, addresses)
    switched = affiliations[affiliations["is_current"] == False]
    floaters = affiliations[affiliations["affiliation_type"] == "float"]
    print(f"  {len(affiliations):,} affiliation records")
    print(f"  {len(switched)} expired (practitioners who moved)")
    print(f"  {len(floaters)} concurrent float affiliations")

    # 6. Contracts
    print("\nStep 6: Contracts...")
    contracts = generate_contracts(clients, cfg, rng)
    print(f"  {len(contracts):,} contract rows")
    free_contracts = contracts[
        contracts["client_payment_type"] == "free_to_client"
    ]
    print(
        f"  {free_contracts['client_id'].nunique():,} independent practices "
        "with payer-paid products"
    )

    # 7. Client product subscriptions
    print("\nStep 7: Client product subscriptions...")
    subscriptions = generate_client_product_subscriptions(clients, contracts)
    print(f"  {len(subscriptions):,} subscription rows")
    print(
        f"  {(subscriptions['status'] == 'cancelled').sum():,} "
        "cancelled subscriptions"
    )

    # 8. Provider lookup
    print("\nStep 8: Building provider lookup...")
    client_prov = build_provider_lookup(affiliations, practices)
    print(f"  {len(client_prov)} clients with provider data")

    # 9. Transactions
    print("\nStep 9: Transactions...")
    txns = generate_transactions(clients, contracts, cfg, rng, client_prov, practices)

    print("\nValidating generated data...")
    validate_generated_data(
        addresses,
        practices,
        practitioners,
        affiliations,
        clients,
        contracts,
        subscriptions,
        txns,
    )
    print("  All key, lifecycle, sponsorship, and billing checks passed.")

    # Summary
    print("\n" + "=" * 65)
    print("SUMMARY")
    print("=" * 65)
    rev = txns[txns["fee_type"] == "revenue"]["total_amount"].sum()
    cost = txns[txns["fee_type"] == "cost"]["total_amount"].sum()
    has_perf = txns["performing_practitioner_key"].notna().sum()
    has_sub = txns["submitting_practice_key"].notna().sum()
    print(f"  Total rows:          {len(txns):,}")
    print(f"  Revenue:             ${rev:,.2f}")
    print(f"  Cost:                ${cost:,.2f}")
    print(f"  Net:                 ${rev + cost:,.2f}")
    print(f"  Rows w/ performing provider: {has_perf:,} ({has_perf/len(txns)*100:.1f}%)")
    print(f"  Rows w/ submitting practice: {has_sub:,} ({has_sub/len(txns)*100:.1f}%)")

    # Save
    print("\nSaving...")
    out = cfg["output_dir"]; fmt = cfg["output_format"]
    tables = {
        "dim_address": addresses,
        "dim_practice": practices,
        "dim_practitioner": practitioners,
        "dim_practitioner_affiliation": affiliations,
        "dim_client": clients,
        "dim_contract": contracts,
        "client_product_subscription": subscriptions,
        "fact_daily_billing": txns,
    }
    for name, df in tables.items():
        fp = os.path.join(out, f"{name}.{fmt}")
        if fmt == "parquet": df.to_parquet(fp, index=False)
        else: df.to_csv(fp, index=False)
        print(f"  ✓ {name}.{fmt} ({len(df):,} rows)")

    print(f"""
{"="*65}
DATA MODEL
{"="*65}
  dim_address.address_key ←── dim_practice.address_key
  dim_practice.practice_id ←── dim_practitioner_affiliation.practice_id
  dim_practitioner.practitioner_key ←── dim_practitioner_affiliation.practitioner_key
  dim_client.client_id ←── dim_practice.client_id
  dim_client.client_id ──1:M──→ dim_contract.client_id
  dim_client.client_id ──1:M──→ client_product_subscription.client_id
  dim_contract.contract_key ──1:M──→ fact_daily_billing.contract_key
  dim_practitioner.practitioner_key ←── fact_daily_billing.performing_practitioner_key
  dim_practice.practice_key ←── fact_daily_billing.submitting_practice_key
  dim_address.address_key ←── fact_daily_billing.service_address_key

  dim_practice is SCD2: practice_key (surrogate PK), practice_id (natural key)
    When a practice moves, old row gets end_date, new row created.

  Provider on transactions:
    Claims/Status/ERA/Attach: performing_practitioner_key + submitting_practice_key + service_address_key
    Eligibility:              submitting_practice_key + service_address_key only (no performer)
    Tech vendor/TP feeds:     NULL (no provider context in data feeds)

Done!
""")


def generate_claim_lifecycles(
    organizations,
    practices,
    practitioners,
    affiliations,
    addresses,
    config,
    rng,
):
    """Generate one claim row and an ordered set of EDI events per lifecycle."""
    start_dt = pd.to_datetime(config["start_date"])
    end_dt = pd.to_datetime(config["end_date"])
    provider_lookup = build_provider_lookup(affiliations, practices)
    payer_ids, payer_probabilities = payer_assignment_probabilities(
        organizations, config
    )
    intermediary_ids = organizations.loc[
        organizations["client_type"].isin(["pms_vendor", "trading_partner"]),
        "client_id",
    ].tolist()
    clearinghouse_id = clearinghouse_organization_id(
        organizations, "client_id", "client_type"
    )
    end_of_range = end_dt + timedelta(hours=23, minutes=59, seconds=59)
    submitting_organizations = organizations[
        organizations["client_type"].isin(["practice", "dso"])
    ]
    address_state = addresses.set_index("address_key")["state"].to_dict()

    patient_rows = []
    claim_rows = []
    transaction_rows = []
    patients_by_organization = {}
    patient_counter = 0
    claim_counter = 0
    transaction_counter = 0

    def new_patient(organization_id, payer_id, state):
        nonlocal patient_counter
        patient_counter += 1
        patient_key = f"PAT-{patient_counter:09d}"
        birth_date = pd.Timestamp("1940-01-01") + timedelta(
            days=int(rng.integers(0, (pd.Timestamp("2018-12-31") - pd.Timestamp("1940-01-01")).days))
        )
        patient = {
            "patient_key": patient_key,
            "originating_organization_id": organization_id,
            "member_id": f"MBR-{rng.integers(100000000, 999999999)}",
            "date_of_birth": birth_date.strftime("%Y-%m-%d"),
            "gender": rng.choice(["female", "male", "unknown"], p=[0.49, 0.49, 0.02]),
            "state": state,
            "payer_organization_id": payer_id,
            "coverage_start_date": config["start_date"],
            "coverage_end_date": "9999-12-31",
        }
        patient_rows.append(patient)
        patients_by_organization.setdefault(organization_id, []).append(patient)
        return patient

    for _, organization in submitting_organizations.iterrows():
        organization_id = organization["client_id"]
        provider_list = provider_lookup.get(organization_id, [])
        if not provider_list:
            continue

        active_end = (
            end_dt
            if organization["client_status"] == "active"
            else min(pd.to_datetime(organization["client_end_date"]), end_dt)
        )
        for month_start, bounded_month_end, month_fraction in (
            iter_month_windows(start_dt, end_dt)
        ):
            if month_start > active_end:
                continue
            month_end = min(bounded_month_end, active_end)
            if month_end < month_start:
                continue

            service_days = pd.date_range(month_start, month_end, freq="D")
            service_day_weights = np.asarray([
                get_daily_volume_factor(day, config)
                for day in service_days
            ])
            service_day_weights /= service_day_weights.sum()
            calendar_trend = float(np.mean([
                get_calendar_trend_factor(day, config)
                for day in service_days
            ]))
            monthly_volume = max(
                1,
                int(
                    organization["monthly_claim_volume_base"]
                    * config["claim_sampling_rate"]
                    * calendar_trend
                    * month_fraction
                ),
            )

            for _ in range(monthly_volume):
                service_date = pd.Timestamp(
                    rng.choice(service_days, p=service_day_weights)
                )
                provider = pick_provider_for_date(provider_list, service_date, rng)
                if not provider:
                    continue

                received_date = service_date + timedelta(
                    days=sample_receipt_lag_days(
                        provider["practice_id"], config, rng
                    )
                )
                if received_date > active_end or received_date > end_dt:
                    continue

                existing_patients = patients_by_organization.get(organization_id, [])
                if existing_patients and rng.random() < 0.70:
                    patient = existing_patients[int(rng.integers(0, len(existing_patients)))]
                    payer_id = patient["payer_organization_id"]
                else:
                    payer_id = rng.choice(
                        payer_ids, p=payer_probabilities
                    )
                    patient = new_patient(
                        organization_id,
                        payer_id,
                        address_state.get(provider["service_address_key"], "NA"),
                    )

                claim_counter += 1
                claim_id = f"CLM-{claim_counter:012d}"
                primary_cdt_code = str(rng.choice(CDT_CODES))
                intermediary_id = (
                    rng.choice(intermediary_ids)
                    if intermediary_ids
                    and rng.random() < config["pct_claims_routed_via_intermediary"]
                    else None
                )
                local_events = []
                eligibility_checked = False
                eligible = True

                def add_event(
                    transaction_type,
                    edi_type,
                    timestamp,
                    sender_id,
                    receiver_id,
                    outcome,
                    response_code=None,
                    parent_local_id=None,
                    revision_number=0,
                    response_time_hours=None,
                    claim_status_category_code=None,
                    claim_status_code=None,
                    entity_identifier_code=None,
                    claim_payment_status_code=None,
                    claim_adjustment_group_code=None,
                    claim_adjustment_reason_code=None,
                    remittance_advice_remark_code=None,
                    adjustment_amount=None,
                ):
                    local_id = f"L{len(local_events) + 1}"
                    local_events.append({
                        "_local_id": local_id,
                        "_parent_local_id": parent_local_id,
                        "claim_id": claim_id,
                        "patient_key": patient["patient_key"],
                        "transaction_type": transaction_type,
                        "edi_transaction_type": edi_type,
                        "event_timestamp": pd.Timestamp(timestamp),
                        "sender_organization_id": sender_id,
                        "receiver_organization_id": receiver_id,
                        "intermediary_organization_id": intermediary_id,
                        "revision_number": revision_number,
                        "outcome": outcome,
                        "response_code": response_code,
                        "response_time_hours": response_time_hours,
                        "claim_status_category_code":
                            claim_status_category_code,
                        "claim_status_code": claim_status_code,
                        "entity_identifier_code": entity_identifier_code,
                        "claim_payment_status_code":
                            claim_payment_status_code,
                        "claim_adjustment_group_code":
                            claim_adjustment_group_code,
                        "claim_adjustment_reason_code":
                            claim_adjustment_reason_code,
                        "remittance_advice_remark_code":
                            remittance_advice_remark_code,
                        "adjustment_amount": adjustment_amount,
                    })
                    return local_id

                if rng.random() < config["pct_claims_with_eligibility"]:
                    eligibility_checked = True
                    eligibility_time = max(
                        start_dt,
                        service_date - timedelta(days=int(rng.integers(1, 31))),
                    ) + timedelta(hours=int(rng.integers(8, 17)))
                    eligibility_request = add_event(
                        "eligibility_request",
                        "270",
                        eligibility_time,
                        organization_id,
                        payer_id,
                        "submitted",
                    )
                    eligibility_hours = round(float(rng.uniform(0.1, 24.0)), 2)
                    eligible = rng.random() < 0.97
                    add_event(
                        "eligibility_response",
                        "271",
                        eligibility_time + timedelta(hours=eligibility_hours),
                        payer_id,
                        organization_id,
                        "eligible" if eligible else "inactive_coverage",
                        "1" if eligible else "6",
                        eligibility_request,
                        response_time_hours=eligibility_hours,
                    )

                received_time = received_date + timedelta(
                    hours=int(rng.integers(7, 20)),
                    minutes=int(rng.integers(0, 60)),
                )
                receipt = add_event(
                    "clearinghouse_receipt",
                    "837D",
                    received_time,
                    organization_id,
                    clearinghouse_id,
                    "received",
                )
                receipt_ack_minutes = int(rng.integers(1, 15))
                add_event(
                    "syntax_acknowledgement",
                    "999",
                    received_time + timedelta(minutes=receipt_ack_minutes),
                    clearinghouse_id,
                    organization_id,
                    "accepted",
                    "A",
                    receipt,
                    response_time_hours=round(receipt_ack_minutes / 60, 2),
                )

                stage = sample_clearinghouse_stage(received_time, config, rng)
                hold_reason = stage["hold_reason"]
                submission_parent = receipt
                if hold_reason:
                    hold = add_event(
                        "clearinghouse_edit_hold",
                        "INTERNAL",
                        received_time
                        + timedelta(minutes=receipt_ack_minutes + 1),
                        clearinghouse_id,
                        organization_id,
                        "held",
                        hold_reason["edit_code"],
                        receipt,
                    )
                    corrected_by_provider = (
                        stage["release_method"] == "corrected_by_provider"
                    )
                    submission_parent = add_event(
                        "clearinghouse_release",
                        "INTERNAL",
                        stage["release_time"],
                        organization_id
                        if corrected_by_provider else clearinghouse_id,
                        clearinghouse_id
                        if corrected_by_provider else payer_id,
                        stage["release_method"],
                        hold_reason["edit_code"],
                        hold,
                    )

                submission_time = stage["payer_submission_time"]
                held_at_clearinghouse = submission_time > end_of_range
                release_method = (
                    None if held_at_clearinghouse else stage["release_method"]
                )
                billed_amount = round(
                    float(np.clip(rng.lognormal(mean=5.8, sigma=0.8), 50, 7500)),
                    2,
                )
                procedure_count = int(rng.integers(1, 6))
                claim_status = "held_at_clearinghouse"
                submission_count = 0
                rejection_reason = None
                has_attachment = False
                final_adjudication_date = None
                days_to_adjudication = None
                allowed_amount = 0.0
                paid_amount = 0.0
                patient_responsibility = 0.0
                denial_reason = None

                if not held_at_clearinghouse:
                    first_submission = add_event(
                        "claim_submission",
                        "837D",
                        submission_time,
                        clearinghouse_id,
                        payer_id,
                        "submitted",
                        parent_local_id=submission_parent,
                        revision_number=0,
                    )
                    ack_hours = round(float(rng.uniform(0.05, 8.0)), 2)
                    add_event(
                        "syntax_acknowledgement",
                        "999",
                        submission_time + timedelta(hours=ack_hours),
                        payer_id,
                        clearinghouse_id,
                        "accepted",
                        "A",
                        first_submission,
                        response_time_hours=ack_hours,
                    )

                    rejection_probability, _ = claim_risk_probabilities(
                        config,
                        primary_cdt_code,
                        payer_id,
                        organization_id,
                        eligibility_checked,
                        eligible,
                        False,
                        clearinghouse_release_method=release_method,
                    )
                    initially_rejected = rng.random() < rejection_probability
                    rejection_reason = None
                    if initially_rejected:
                        rejection_reason = choose_rejection_reason(
                            rng,
                            primary_cdt_code,
                            eligibility_checked,
                            eligible,
                        )
                    ca_hours = round(
                        ack_hours + float(rng.uniform(0.5, 28.0)), 2
                    )
                    if rejection_reason:
                        rejection_response_code = ":".join(
                            value for value in [
                                rejection_reason["category_code"],
                                rejection_reason["status_code"],
                                rejection_reason["entity_identifier_code"],
                            ] if value
                        )
                    else:
                        rejection_response_code = "A2:20"
                    first_ca = add_event(
                        "claim_acknowledgement",
                        "277CA",
                        submission_time + timedelta(hours=ca_hours),
                        payer_id,
                        organization_id,
                        "rejected" if initially_rejected else "accepted",
                        rejection_response_code,
                        first_submission,
                        response_time_hours=ca_hours,
                        claim_status_category_code=(
                            rejection_reason["category_code"]
                            if rejection_reason else "A2"
                        ),
                        claim_status_code=(
                            rejection_reason["status_code"]
                            if rejection_reason else "20"
                        ),
                        entity_identifier_code=(
                            rejection_reason["entity_identifier_code"]
                            if rejection_reason else None
                        ),
                    )

                    submission_count = 1
                    accepted_submission = first_submission
                    accepted_time = submission_time + timedelta(hours=ca_hours)
                    permanently_rejected = False

                    if initially_rejected:
                        corrected = (
                            rng.random()
                            < config["pct_initial_rejections_corrected"]
                        )
                        if corrected:
                            correction_time = accepted_time + timedelta(
                                days=int(rng.integers(1, 8))
                            )
                            if correction_time <= end_dt:
                                submission_count = 2
                                accepted_submission = add_event(
                                    "claim_submission",
                                    "837D",
                                    correction_time,
                                    clearinghouse_id,
                                    payer_id,
                                    "resubmitted",
                                    parent_local_id=first_ca,
                                    revision_number=1,
                                )
                                corrected_ack_hours = round(
                                    float(rng.uniform(0.05, 8.0)), 2
                                )
                                add_event(
                                    "syntax_acknowledgement",
                                    "999",
                                    correction_time
                                    + timedelta(hours=corrected_ack_hours),
                                    payer_id,
                                    clearinghouse_id,
                                    "accepted",
                                    "A",
                                    accepted_submission,
                                    revision_number=1,
                                    response_time_hours=corrected_ack_hours,
                                )
                                corrected_ca_hours = round(
                                    corrected_ack_hours
                                    + float(rng.uniform(0.5, 16.0)),
                                    2,
                                )
                                add_event(
                                    "claim_acknowledgement",
                                    "277CA",
                                    correction_time
                                    + timedelta(hours=corrected_ca_hours),
                                    payer_id,
                                    organization_id,
                                    "accepted",
                                    "A2:20",
                                    accepted_submission,
                                    revision_number=1,
                                    response_time_hours=corrected_ca_hours,
                                    claim_status_category_code="A2",
                                    claim_status_code="20",
                                )
                                accepted_time = correction_time + timedelta(
                                    hours=corrected_ca_hours
                                )
                            else:
                                permanently_rejected = True
                        else:
                            permanently_rejected = True

                    has_attachment = False
                    final_adjudication_date = None
                    days_to_adjudication = None
                    allowed_amount = 0.0
                    paid_amount = 0.0
                    patient_responsibility = 0.0
                    denial_reason = None

                    if permanently_rejected:
                        claim_status = "rejected"
                    else:
                        attachment_probability = config[
                            "pct_claims_with_attachment"
                        ]
                        if primary_cdt_code in ATTACHMENT_SENSITIVE_CDT_CODES:
                            attachment_probability = min(
                                0.80, attachment_probability * 2.5
                            )
                        else:
                            attachment_probability *= 0.35
                        has_attachment = rng.random() < attachment_probability
                        if has_attachment:
                            add_event(
                                "attachment_submission",
                                "275",
                                accepted_time + timedelta(
                                    days=int(rng.integers(1, 4))
                                ),
                                organization_id,
                                payer_id,
                                "received",
                                parent_local_id=accepted_submission,
                                revision_number=submission_count - 1,
                            )

                        adjudication_time = accepted_time + timedelta(
                            days=int(rng.integers(5, 46))
                        )
                        if (
                            rng.random()
                            < config["pct_claims_with_status_inquiry"]
                            and adjudication_time - accepted_time > timedelta(days=4)
                        ):
                            status_time = accepted_time + timedelta(
                                days=int(
                                    rng.integers(
                                        3,
                                        max(4, (adjudication_time - accepted_time).days),
                                    )
                                )
                            )
                            status_request = add_event(
                                "claim_status_request",
                                "276",
                                status_time,
                                organization_id,
                                payer_id,
                                "submitted",
                                parent_local_id=accepted_submission,
                            )
                            status_hours = round(float(rng.uniform(0.1, 12.0)), 2)
                            add_event(
                                "claim_status_response",
                                "277",
                                status_time + timedelta(hours=status_hours),
                                payer_id,
                                organization_id,
                                "pending",
                                "P1:20",
                                status_request,
                                response_time_hours=status_hours,
                                claim_status_category_code="P1",
                                claim_status_code="20",
                            )

                        if adjudication_time > end_dt:
                            claim_status = "pending"
                        else:
                            final_adjudication_date = adjudication_time.strftime(
                                "%Y-%m-%d"
                            )
                            days_to_adjudication = (
                                adjudication_time.normalize()
                                - submission_time.normalize()
                            ).days
                            outcome_roll = rng.random()
                            _, denial_probability = claim_risk_probabilities(
                                config,
                                primary_cdt_code,
                                payer_id,
                                organization_id,
                                eligibility_checked,
                                eligible,
                                has_attachment,
                                clearinghouse_release_method=release_method,
                            )
                            if outcome_roll < denial_probability:
                                claim_status = "denied"
                                denial_reason = choose_denial_reason(
                                    rng,
                                    primary_cdt_code,
                                    has_attachment,
                                    eligibility_checked=eligibility_checked,
                                    eligible=eligible,
                                )
                            elif outcome_roll < (
                                denial_probability
                                + config["pct_claims_partially_paid"]
                            ):
                                claim_status = "partially_paid"
                                allowed_amount = round(
                                    billed_amount * float(rng.uniform(0.55, 0.90)), 2
                                )
                                paid_amount = round(
                                    allowed_amount * float(rng.uniform(0.55, 0.90)), 2
                                )
                                patient_responsibility = round(
                                    allowed_amount - paid_amount, 2
                                )
                            else:
                                claim_status = "paid"
                                allowed_amount = round(
                                    billed_amount * float(rng.uniform(0.65, 0.95)), 2
                                )
                                paid_amount = allowed_amount

                            add_event(
                                "electronic_remittance",
                                "835",
                                adjudication_time,
                                payer_id,
                                organization_id,
                                claim_status,
                                "1" if claim_status != "denied" else "4",
                                accepted_submission,
                                revision_number=submission_count - 1,
                                claim_payment_status_code=(
                                    "4" if claim_status == "denied" else "1"
                                ),
                                claim_adjustment_group_code=(
                                    denial_reason["group_code"]
                                    if denial_reason else None
                                ),
                                claim_adjustment_reason_code=(
                                    denial_reason["reason_code"]
                                    if denial_reason else None
                                ),
                                remittance_advice_remark_code=(
                                    denial_reason["remark_code"]
                                    if denial_reason else None
                                ),
                                adjustment_amount=(
                                    billed_amount if denial_reason else None
                                ),
                            )


                claim_rows.append({
                    "claim_id": claim_id,
                    "patient_key": patient["patient_key"],
                    "payer_organization_id": payer_id,
                    "submitting_organization_id": organization_id,
                    "submitting_practice_key": provider["practice_key"],
                    "submitting_practice_id": provider["practice_id"],
                    "performing_practitioner_key": provider["practitioner_key"],
                    "service_address_key": provider["service_address_key"],
                    "service_date": service_date.strftime("%Y-%m-%d"),
                    "clearinghouse_received_date":
                        received_date.strftime("%Y-%m-%d"),
                    "payer_submission_date": (
                        None if held_at_clearinghouse
                        else submission_time.strftime("%Y-%m-%d")
                    ),
                    "final_adjudication_date": final_adjudication_date,
                    "claim_status": claim_status,
                    "submission_count": submission_count,
                    "primary_cdt_code": primary_cdt_code,
                    "procedure_count": procedure_count,
                    "has_attachment": has_attachment,
                    "billed_amount": billed_amount,
                    "allowed_amount": allowed_amount,
                    "paid_amount": paid_amount,
                    "patient_responsibility_amount": patient_responsibility,
                    "days_service_to_received": (
                        received_date - service_date
                    ).days,
                    "days_received_to_payer_submission": (
                        None if held_at_clearinghouse
                        else (submission_time.normalize() - received_date).days
                    ),
                    "days_to_adjudication": days_to_adjudication,
                    "days_service_to_adjudication": (
                        None if final_adjudication_date is None
                        else (
                            pd.Timestamp(final_adjudication_date)
                            - service_date
                        ).days
                    ),
                    "clearinghouse_release_method": release_method,
                    "clearinghouse_hold_reason": (
                        hold_reason["reason_category"]
                        if hold_reason else None
                    ),
                    "initial_rejection_category": (
                        rejection_reason["reason_category"]
                        if rejection_reason else None
                    ),
                    "denial_adjustment_group_code": (
                        denial_reason["group_code"]
                        if denial_reason else None
                    ),
                    "denial_reason_code": (
                        denial_reason["reason_code"]
                        if denial_reason else None
                    ),
                    "denial_remark_code": (
                        denial_reason["remark_code"]
                        if denial_reason else None
                    ),
                    "denial_reason_category": (
                        denial_reason["reason_category"]
                        if denial_reason else None
                    ),
                })

                visible_events = [
                    event
                    for event in local_events
                    if event["event_timestamp"] <= end_of_range
                ]
                visible_events.sort(key=lambda event: event["event_timestamp"])
                local_to_transaction = {}
                for sequence, event in enumerate(visible_events, start=1):
                    transaction_counter += 1
                    transaction_id = f"EVT-{transaction_counter:013d}"
                    local_to_transaction[event["_local_id"]] = transaction_id
                    transaction_rows.append({
                        "transaction_id": transaction_id,
                        "claim_id": event["claim_id"],
                        "patient_key": event["patient_key"],
                        "event_sequence": sequence,
                        "transaction_type": event["transaction_type"],
                        "edi_transaction_type": event["edi_transaction_type"],
                        "event_timestamp": event["event_timestamp"].strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                        "sender_organization_id": event[
                            "sender_organization_id"
                        ],
                        "receiver_organization_id": event[
                            "receiver_organization_id"
                        ],
                        "intermediary_organization_id": event[
                            "intermediary_organization_id"
                        ],
                        "parent_transaction_id": local_to_transaction.get(
                            event["_parent_local_id"]
                        ),
                        "revision_number": event["revision_number"],
                        "outcome": event["outcome"],
                        "response_code": event["response_code"],
                        "response_time_hours": event["response_time_hours"],
                        "claim_status_category_code": event[
                            "claim_status_category_code"
                        ],
                        "claim_status_code": event["claim_status_code"],
                        "entity_identifier_code": event[
                            "entity_identifier_code"
                        ],
                        "claim_payment_status_code": event[
                            "claim_payment_status_code"
                        ],
                        "claim_adjustment_group_code": event[
                            "claim_adjustment_group_code"
                        ],
                        "claim_adjustment_reason_code": event[
                            "claim_adjustment_reason_code"
                        ],
                        "remittance_advice_remark_code": event[
                            "remittance_advice_remark_code"
                        ],
                        "adjustment_amount": event["adjustment_amount"],
                    })

    return (
        pd.DataFrame(patient_rows),
        pd.DataFrame(claim_rows),
        pd.DataFrame(transaction_rows),
    )


def validate_claim_lifecycles(
    organizations,
    addresses,
    practices,
    practitioners,
    affiliations,
    patients,
    claims,
    transactions,
):
    """Validate keys, claim grain, event ordering, lineage, and lifecycle rules."""
    def assert_unique(df, column, table_name):
        if df[column].duplicated().any():
            raise ValueError(f"{table_name}.{column} contains duplicate values")

    def assert_fk(child, child_column, parent, parent_column, relationship):
        orphans = set(child[child_column].dropna()) - set(
            parent[parent_column].dropna()
        )
        if orphans:
            raise ValueError(
                f"{relationship} contains {len(orphans)} orphaned key values"
            )

    for df, column, table_name in [
        (organizations, "organization_id", "dim_organization"),
        (addresses, "address_key", "dim_address"),
        (practices, "practice_key", "dim_practice"),
        (practitioners, "practitioner_key", "dim_practitioner"),
        (affiliations, "affiliation_key", "dim_practitioner_affiliation"),
        (patients, "patient_key", "dim_patient"),
        (claims, "claim_id", "fact_claim"),
        (transactions, "transaction_id", "fact_claim_transaction"),
    ]:
        assert_unique(df, column, table_name)

    for child, child_column, parent, parent_column, relationship in [
        (practices, "organization_id", organizations, "organization_id", "practice/organization"),
        (practices, "address_key", addresses, "address_key", "practice/address"),
        (affiliations, "practitioner_key", practitioners, "practitioner_key", "affiliation/practitioner"),
        (affiliations, "practice_id", practices, "practice_id", "affiliation/practice"),
        (patients, "payer_organization_id", organizations, "organization_id", "patient/payer"),
        (patients, "originating_organization_id", organizations, "organization_id", "patient/originating organization"),
        (claims, "patient_key", patients, "patient_key", "claim/patient"),
        (claims, "payer_organization_id", organizations, "organization_id", "claim/payer"),
        (claims, "submitting_organization_id", organizations, "organization_id", "claim/submitter"),
        (claims, "submitting_practice_key", practices, "practice_key", "claim/practice"),
        (claims, "performing_practitioner_key", practitioners, "practitioner_key", "claim/practitioner"),
        (claims, "service_address_key", addresses, "address_key", "claim/address"),
        (transactions, "claim_id", claims, "claim_id", "transaction/claim"),
        (transactions, "patient_key", patients, "patient_key", "transaction/patient"),
        (transactions, "sender_organization_id", organizations, "organization_id", "transaction/sender"),
        (transactions, "receiver_organization_id", organizations, "organization_id", "transaction/receiver"),
        (transactions, "intermediary_organization_id", organizations, "organization_id", "transaction/intermediary"),
        (transactions, "parent_transaction_id", transactions, "transaction_id", "transaction/parent"),
    ]:
        assert_fk(child, child_column, parent, parent_column, relationship)

    if claims.empty or transactions.empty:
        raise ValueError("Claims and claim transactions cannot be empty")
    if transactions.groupby("claim_id")["event_sequence"].min().ne(1).any():
        raise ValueError("Every claim lifecycle must begin at event_sequence 1")
    sequence_check = transactions.groupby("claim_id")["event_sequence"].apply(
        lambda values: list(values) == list(range(1, len(values) + 1))
    )
    if not sequence_check.all():
        raise ValueError("Claim event sequences must be contiguous and ordered")

    event_time = pd.to_datetime(transactions["event_timestamp"])
    time_check = transactions.assign(_time=event_time).groupby("claim_id")[
        "_time"
    ].apply(lambda values: values.is_monotonic_increasing)
    if not time_check.all():
        raise ValueError("Claim events are not in chronological order")

    parent_rows = transactions[
        transactions["parent_transaction_id"].notna()
    ].merge(
        transactions[
            ["transaction_id", "claim_id", "event_sequence"]
        ].rename(columns={
            "transaction_id": "parent_transaction_id",
            "claim_id": "parent_claim_id",
            "event_sequence": "parent_event_sequence",
        }),
        on="parent_transaction_id",
        how="left",
    )
    if not parent_rows["claim_id"].eq(parent_rows["parent_claim_id"]).all():
        raise ValueError("A parent transaction belongs to a different claim")
    if not (
        parent_rows["parent_event_sequence"] < parent_rows["event_sequence"]
    ).all():
        raise ValueError("A parent transaction must precede its child event")

    submission_counts = transactions[
        transactions["transaction_type"] == "claim_submission"
    ].groupby("claim_id").size()
    claim_submission_counts = claims.set_index("claim_id")["submission_count"]
    if not claim_submission_counts.eq(
        submission_counts.reindex(claim_submission_counts.index, fill_value=0)
    ).all():
        raise ValueError(
            "Claim submission_count does not match payer 837D events"
        )

    _validate_clearinghouse_stage(claims, transactions)

    if (claims["paid_amount"] > claims["allowed_amount"]).any():
        raise ValueError("A claim paid amount exceeds its allowed amount")
    if (claims["allowed_amount"] > claims["billed_amount"]).any():
        raise ValueError("A claim allowed amount exceeds its billed amount")

    rejection_keys = {
        (
            reason["category_code"],
            reason["status_code"],
            reason["entity_identifier_code"],
        )
        for reason in CLAIM_REJECTION_REASONS
    }
    denial_keys = {
        (
            reason["group_code"],
            reason["reason_code"],
            reason["remark_code"],
        )
        for reason in CLAIM_DENIAL_REASONS
    }
    denial_categories = {
        (
            reason["group_code"],
            reason["reason_code"],
            reason["remark_code"],
        ): reason["reason_category"]
        for reason in CLAIM_DENIAL_REASONS
    }

    claim_acknowledgements = transactions[
        transactions["edi_transaction_type"] == "277CA"
    ]
    accepted_acknowledgements = claim_acknowledgements[
        claim_acknowledgements["outcome"] == "accepted"
    ]
    if not (
        accepted_acknowledgements["claim_status_category_code"].eq("A2")
        & accepted_acknowledgements["claim_status_code"].eq("20")
        & accepted_acknowledgements["entity_identifier_code"].isna()
        & accepted_acknowledgements["response_code"].eq("A2:20")
    ).all():
        raise ValueError("Accepted 277CA events must use claim-level A2:20")

    rejected_acknowledgements = claim_acknowledgements[
        claim_acknowledgements["outcome"] == "rejected"
    ]
    rejected_keys = {
        (
            row["claim_status_category_code"],
            row["claim_status_code"],
            (
                None if pd.isna(row["entity_identifier_code"])
                else row["entity_identifier_code"]
            ),
        )
        for _, row in rejected_acknowledgements.iterrows()
    }
    if not rejected_keys.issubset(rejection_keys):
        raise ValueError("A 277CA rejection contains an unsupported code set")
    expected_rejection_response = rejected_acknowledgements.apply(
        lambda row: ":".join(
            str(value) for value in [
                row["claim_status_category_code"],
                row["claim_status_code"],
                row["entity_identifier_code"],
            ] if pd.notna(value)
        ),
        axis=1,
    )
    if not rejected_acknowledgements["response_code"].eq(
        expected_rejection_response
    ).all():
        raise ValueError("A 277CA response_code does not match its STC codes")

    status_responses = transactions[
        transactions["edi_transaction_type"] == "277"
    ]
    if not (
        status_responses["claim_status_category_code"].eq("P1")
        & status_responses["claim_status_code"].eq("20")
        & status_responses["response_code"].eq("P1:20")
    ).all():
        raise ValueError("Pending 277 responses must use P1:20")

    remittances = transactions[
        transactions["edi_transaction_type"] == "835"
    ]
    denied_remittances = remittances[remittances["outcome"] == "denied"]
    non_denied_remittances = remittances[
        remittances["outcome"].isin(["paid", "partially_paid"])
    ]
    if not denied_remittances["claim_payment_status_code"].eq("4").all():
        raise ValueError("Denied 835 events must use CLP02 code 4")
    if not non_denied_remittances["claim_payment_status_code"].eq("1").all():
        raise ValueError("Primary paid 835 events must use CLP02 code 1")

    remittance_denial_keys = {
        (
            row["claim_adjustment_group_code"],
            row["claim_adjustment_reason_code"],
            (
                None if pd.isna(row["remittance_advice_remark_code"])
                else row["remittance_advice_remark_code"]
            ),
        )
        for _, row in denied_remittances.iterrows()
    }
    if not remittance_denial_keys.issubset(denial_keys):
        raise ValueError("An 835 denial contains an unsupported CARC/RARC set")
    if not denied_remittances["adjustment_amount"].eq(
        denied_remittances["claim_id"].map(
            claims.set_index("claim_id")["billed_amount"]
        )
    ).all():
        raise ValueError("A denied 835 must adjust the full billed amount")

    denied_claims = claims[claims["claim_status"] == "denied"]
    denied_claim_codes = denied_claims[
        [
            "claim_id",
            "denial_adjustment_group_code",
            "denial_reason_code",
            "denial_remark_code",
            "denial_reason_category",
        ]
    ].merge(
        denied_remittances[[
            "claim_id",
            "claim_adjustment_group_code",
            "claim_adjustment_reason_code",
            "remittance_advice_remark_code",
        ]],
        on="claim_id",
        how="left",
        validate="one_to_one",
    )
    if denied_claim_codes["claim_adjustment_reason_code"].isna().any():
        raise ValueError("Every denied claim must have an 835 denial reason")
    if not denied_claim_codes["denial_adjustment_group_code"].eq(
        denied_claim_codes["claim_adjustment_group_code"]
    ).all():
        raise ValueError("Claim and 835 denial group codes do not match")
    if not denied_claim_codes["denial_reason_code"].eq(
        denied_claim_codes["claim_adjustment_reason_code"]
    ).all():
        raise ValueError("Claim and 835 denial reason codes do not match")
    claim_remarks = denied_claim_codes["denial_remark_code"].fillna("")
    remittance_remarks = denied_claim_codes[
        "remittance_advice_remark_code"
    ].fillna("")
    if not claim_remarks.eq(remittance_remarks).all():
        raise ValueError("Claim and 835 denial remark codes do not match")
    expected_denial_categories = denied_claim_codes.apply(
        lambda row: denial_categories[(
            row["claim_adjustment_group_code"],
            row["claim_adjustment_reason_code"],
            (
                None
                if pd.isna(row["remittance_advice_remark_code"])
                else row["remittance_advice_remark_code"]
            ),
        )],
        axis=1,
    )
    if not denied_claim_codes["denial_reason_category"].eq(
        expected_denial_categories
    ).all():
        raise ValueError("Claim denial category does not match CARC/RARC")

    non_denied_claims = claims[claims["claim_status"] != "denied"]
    if non_denied_claims[[
        "denial_adjustment_group_code",
        "denial_reason_code",
        "denial_remark_code",
        "denial_reason_category",
    ]].notna().any().any():
        raise ValueError("Only denied claims may carry denial codes")

    organization_end = organizations.set_index("organization_id")["end_date"]
    claim_lifecycle = claims.join(
        organization_end, on="submitting_organization_id"
    )
    if (
        claim_lifecycle["clearinghouse_received_date"]
        > claim_lifecycle["end_date"]
    ).any():
        raise ValueError("A claim was received after organization churn")

    forbidden_billing_columns = {
        "fee_per_transaction",
        "total_amount",
        "revenue_code",
        "accounting_system_id",
        "client_payment_type",
    }
    if forbidden_billing_columns.intersection(transactions.columns):
        raise ValueError("Clearinghouse billing fields leaked into claim events")


def _validate_clearinghouse_stage(claims, transactions):
    """Check claim-level clearinghouse dates against their lifecycle events."""
    service = pd.to_datetime(claims["service_date"])
    received = pd.to_datetime(claims["clearinghouse_received_date"])
    submitted = pd.to_datetime(claims["payer_submission_date"])
    adjudicated = pd.to_datetime(claims["final_adjudication_date"])
    held = claims["claim_status"].eq("held_at_clearinghouse")

    if (received < service).any():
        raise ValueError("A claim was received before its service date")
    if (submitted < received).any():
        raise ValueError("A claim reached the payer before the clearinghouse")
    if not held.eq(submitted.isna()).all():
        raise ValueError(
            "Only claims held at the clearinghouse may lack a payer "
            "submission date"
        )
    if not held.eq(claims["submission_count"].eq(0)).all():
        raise ValueError("Held claims must have no payer submissions")
    if not held.eq(claims["clearinghouse_release_method"].isna()).all():
        raise ValueError("Every submitted claim needs a release method")
    release_needs_hold = claims["clearinghouse_release_method"].isin(
        ["corrected_by_provider", "auto_released"]
    )
    if not (
        claims.loc[release_needs_hold, "clearinghouse_hold_reason"]
        .notna().all()
        and claims.loc[
            claims["clearinghouse_release_method"].eq("passed_edits"),
            "clearinghouse_hold_reason",
        ].isna().all()
    ):
        raise ValueError("Clearinghouse hold reasons do not match releases")

    def same_days(column, values):
        expected = values.dt.days
        actual = pd.to_numeric(claims[column], errors="coerce")
        return (
            expected.isna().eq(actual.isna())
            & (expected.isna() | expected.eq(actual))
        ).all()

    for column, values in [
        ("days_service_to_received", received - service),
        ("days_received_to_payer_submission", submitted - received),
        ("days_to_adjudication", adjudicated - submitted),
        ("days_service_to_adjudication", adjudicated - service),
    ]:
        if not same_days(column, values):
            raise ValueError(f"fact_claim.{column} does not match its dates")

    receipts = transactions[
        transactions["transaction_type"] == "clearinghouse_receipt"
    ]
    if receipts["claim_id"].duplicated().any():
        raise ValueError("A claim has more than one clearinghouse receipt")
    receipt_dates = pd.to_datetime(
        receipts.set_index("claim_id")["event_timestamp"]
    ).dt.normalize()
    if not receipt_dates.reindex(claims["claim_id"]).reset_index(
        drop=True
    ).eq(received.reset_index(drop=True)).all():
        raise ValueError(
            "clearinghouse_received_date does not match the receipt event"
        )
    first_payer_submission = pd.to_datetime(
        transactions[transactions["transaction_type"] == "claim_submission"]
        .sort_values("event_sequence")
        .groupby("claim_id")["event_timestamp"]
        .first()
    ).dt.normalize()
    claim_submitted = submitted.set_axis(claims["claim_id"]).dropna()
    if not first_payer_submission.reindex(claim_submitted.index).eq(
        claim_submitted
    ).all():
        raise ValueError(
            "payer_submission_date does not match the first payer 837D"
        )


STATE_VERSION = 2


def _smoothed_rate(successes, observations, prior, strength):
    return float(
        (successes + prior * strength) / (observations + strength)
    )


def calculate_trend_profile(claims, transactions, config):
    """Learn forward-generation rates and mix from a completed history."""
    claim_dates = pd.to_datetime(claims["service_date"])
    start_date = claim_dates.min().normalize()
    end_date = claim_dates.max().normalize()
    all_dates = pd.date_range(start_date, end_date, freq="D")
    daily_counts = (
        claims.assign(_date=claim_dates.dt.normalize())
        .groupby("_date")
        .size()
        .reindex(all_dates, fill_value=0)
    )
    daily_frame = pd.DataFrame({
        "claim_count": daily_counts,
        "month": daily_counts.index.month,
        "weekday": daily_counts.index.weekday,
    })
    month_weekday_means = {
        f"{int(month)}-{int(weekday)}": round(float(value), 6)
        for (month, weekday), value in daily_frame.groupby(
            ["month", "weekday"]
        )["claim_count"].mean().items()
    }
    weekday_means = {
        str(int(weekday)): round(float(value), 6)
        for weekday, value in daily_frame.groupby("weekday")[
            "claim_count"
        ].mean().items()
    }

    acknowledgements = transactions[
        transactions["edi_transaction_type"] == "277CA"
    ].sort_values(["claim_id", "event_sequence"])
    first_acknowledgements = acknowledgements.groupby("claim_id").head(1)
    initial_rejections = first_acknowledgements[
        first_acknowledgements["outcome"] == "rejected"
    ]
    rejected_claim_ids = set(initial_rejections["claim_id"])
    corrected_claim_ids = set(
        claims.loc[claims["submission_count"] > 1, "claim_id"]
    )
    adjudicated = claims[
        claims["claim_status"].isin(["paid", "partially_paid", "denied"])
    ]
    strength = config["trend_prior_strength"]

    rejection_rate = _smoothed_rate(
        len(initial_rejections),
        len(first_acknowledgements),
        INDUSTRY_TREND_PRIOR["initial_rejection_rate"],
        strength,
    )
    denial_rate = _smoothed_rate(
        int(adjudicated["claim_status"].eq("denied").sum()),
        len(adjudicated),
        INDUSTRY_TREND_PRIOR["denial_rate_after_acceptance"],
        strength,
    )
    partial_rate = _smoothed_rate(
        int(adjudicated["claim_status"].eq("partially_paid").sum()),
        len(adjudicated),
        INDUSTRY_TREND_PRIOR["partial_payment_rate_after_acceptance"],
        strength,
    )
    correction_rate = _smoothed_rate(
        len(rejected_claim_ids & corrected_claim_ids),
        len(rejected_claim_ids),
        INDUSTRY_TREND_PRIOR["rejection_correction_rate"],
        strength,
    )

    lookback_start = end_date - timedelta(
        days=config["daily_profile_lookback_days"] - 1
    )
    recent_claims = claims[claim_dates >= lookback_start]
    if recent_claims.empty:
        recent_claims = claims

    def normalized_counts(values):
        counts = values.value_counts(normalize=True)
        return {
            str(key): round(float(value), 8)
            for key, value in counts.items()
        }

    denial_distribution = normalized_counts(
        claims.loc[
            claims["claim_status"] == "denied", "denial_reason_code"
        ].dropna()
    )
    rejection_distribution = normalized_counts(
        initial_rejections["response_code"].dropna()
    )

    return {
        "calculated_through": end_date.strftime("%Y-%m-%d"),
        "industry_prior": INDUSTRY_TREND_PRIOR,
        "rates": {
            "initial_rejection": round(rejection_rate, 8),
            "denial_after_acceptance": round(denial_rate, 8),
            "partial_payment_after_acceptance": round(partial_rate, 8),
            "rejection_correction": round(correction_rate, 8),
        },
        "daily_volume": {
            "overall_mean": round(float(daily_counts.mean()), 6),
            "month_weekday_means": month_weekday_means,
            "weekday_means": weekday_means,
        },
        "mix": {
            "submitting_organization": normalized_counts(
                recent_claims["submitting_organization_id"]
            ),
            "payer": normalized_counts(
                recent_claims["payer_organization_id"]
            ),
            "cdt": normalized_counts(recent_claims["primary_cdt_code"]),
            "denial_reason": denial_distribution,
            "rejection_code": rejection_distribution,
        },
    }


def expected_daily_claim_count(profile, run_date, annual_growth_rate):
    key = f"{run_date.month}-{run_date.weekday()}"
    daily_volume = profile["daily_volume"]
    expected = daily_volume["month_weekday_means"].get(
        key,
        daily_volume["weekday_means"].get(
            str(run_date.weekday()), daily_volume["overall_mean"]
        ),
    )
    profile_date = pd.Timestamp(profile["calculated_through"])
    years_forward = max(0.0, (run_date - profile_date).days / 365.25)
    return max(0.0, expected * ((1 + annual_growth_rate) ** years_forward))


def _numeric_suffix_max(values):
    maximum = 0
    for value in values.dropna().astype(str):
        try:
            maximum = max(maximum, int(value.rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return maximum


def _state_event(
    event_key,
    timestamp,
    transaction_type,
    edi_transaction_type,
    sender_id,
    receiver_id,
    outcome,
    parent_ref,
    revision_number=0,
    response_code=None,
    response_time_hours=None,
    claim_status_category_code=None,
    claim_status_code=None,
    entity_identifier_code=None,
    claim_payment_status_code=None,
    claim_adjustment_group_code=None,
    claim_adjustment_reason_code=None,
    remittance_advice_remark_code=None,
    adjustment_amount=None,
    claim_patch=None,
):
    return {
        "event_key": event_key,
        "event_timestamp": pd.Timestamp(timestamp).strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "transaction_type": transaction_type,
        "edi_transaction_type": edi_transaction_type,
        "sender_organization_id": sender_id,
        "receiver_organization_id": receiver_id,
        "outcome": outcome,
        "parent_ref": parent_ref,
        "revision_number": revision_number,
        "response_code": response_code,
        "response_time_hours": response_time_hours,
        "claim_status_category_code": claim_status_category_code,
        "claim_status_code": claim_status_code,
        "entity_identifier_code": entity_identifier_code,
        "claim_payment_status_code": claim_payment_status_code,
        "claim_adjustment_group_code": claim_adjustment_group_code,
        "claim_adjustment_reason_code": claim_adjustment_reason_code,
        "remittance_advice_remark_code": remittance_advice_remark_code,
        "adjustment_amount": adjustment_amount,
        "claim_patch": claim_patch,
    }


def _adjudication_result(
    claim,
    accepted_time,
    config,
    rng,
    eligibility_checked=True,
    eligible=True,
):
    profile_config = config.copy()
    _, denial_probability = claim_risk_probabilities(
        profile_config,
        claim["primary_cdt_code"],
        claim["payer_organization_id"],
        claim["submitting_organization_id"],
        eligibility_checked,
        eligible,
        bool(claim["has_attachment"]),
        claim.get("clearinghouse_release_method"),
    )
    outcome_roll = rng.random()
    billed_amount = float(claim["billed_amount"])
    denial_reason = None
    if outcome_roll < denial_probability:
        status = "denied"
        allowed_amount = paid_amount = patient_responsibility = 0.0
        denial_reason = choose_denial_reason(
            rng,
            claim["primary_cdt_code"],
            bool(claim["has_attachment"]),
            config.get("_denial_reason_distribution"),
            eligibility_checked,
            eligible,
        )
    elif outcome_roll < (
        denial_probability + config["pct_claims_partially_paid"]
    ):
        status = "partially_paid"
        allowed_amount = round(
            billed_amount * float(rng.uniform(0.55, 0.90)), 2
        )
        paid_amount = round(
            allowed_amount * float(rng.uniform(0.55, 0.90)), 2
        )
        patient_responsibility = round(allowed_amount - paid_amount, 2)
    else:
        status = "paid"
        allowed_amount = round(
            billed_amount * float(rng.uniform(0.65, 0.95)), 2
        )
        paid_amount = allowed_amount
        patient_responsibility = 0.0

    payer_submission = pd.Timestamp(claim["payer_submission_date"])
    service = pd.Timestamp(claim["service_date"])
    return {
        "status": status,
        "allowed_amount": allowed_amount,
        "paid_amount": paid_amount,
        "patient_responsibility_amount": patient_responsibility,
        "days_to_adjudication": (
            accepted_time.normalize() - payer_submission.normalize()
        ).days,
        "days_service_to_adjudication": (
            accepted_time.normalize() - service.normalize()
        ).days,
        "denial_reason": denial_reason,
    }


def _schedule_accepted_claim(
    plan,
    claim,
    accepted_time,
    accepted_submission_ref,
    config,
    rng,
    earliest_date,
    existing_event_types=None,
    eligibility_checked=True,
    eligible=True,
):
    existing_event_types = existing_event_types or set()
    adjudication_time = accepted_time + timedelta(
        days=int(rng.integers(5, 46))
    )
    earliest_timestamp = pd.Timestamp(earliest_date) + timedelta(hours=14)
    if adjudication_time < earliest_timestamp:
        adjudication_time = earliest_timestamp

    organization_id = claim["submitting_organization_id"]
    payer_id = claim["payer_organization_id"]
    revision_number = int(claim["submission_count"]) - 1
    intermediary_id = plan.get("intermediary_organization_id")

    if (
        bool(claim["has_attachment"])
        and "275" not in existing_event_types
    ):
        attachment_time = max(
            accepted_time + timedelta(days=2),
            pd.Timestamp(earliest_date) + timedelta(hours=9),
        )
        if attachment_time < adjudication_time:
            plan["events"].append(_state_event(
                "attachment",
                attachment_time,
                "attachment_submission",
                "275",
                organization_id,
                payer_id,
                "received",
                accepted_submission_ref,
                revision_number=revision_number,
            ))

    if (
        "277" not in existing_event_types
        and rng.random() < config["pct_claims_with_status_inquiry"]
        and adjudication_time - accepted_time > timedelta(days=5)
    ):
        available_days = max(
            4, (adjudication_time - accepted_time).days
        )
        status_time = max(
            accepted_time + timedelta(
                days=int(rng.integers(3, available_days))
            ),
            pd.Timestamp(earliest_date) + timedelta(hours=10),
        )
        if status_time < adjudication_time:
            plan["events"].extend([
                _state_event(
                    "status_request",
                    status_time,
                    "claim_status_request",
                    "276",
                    organization_id,
                    payer_id,
                    "submitted",
                    accepted_submission_ref,
                    revision_number=revision_number,
                ),
                _state_event(
                    "status_response",
                    status_time + timedelta(minutes=30),
                    "claim_status_response",
                    "277",
                    payer_id,
                    organization_id,
                    "pending",
                    "status_request",
                    revision_number=revision_number,
                    response_code="P1:20",
                    response_time_hours=0.5,
                    claim_status_category_code="P1",
                    claim_status_code="20",
                ),
            ])

    result = _adjudication_result(
        claim,
        adjudication_time,
        config,
        rng,
        eligibility_checked,
        eligible,
    )
    denial_reason = result["denial_reason"]
    final_patch = {
        "final_adjudication_date": adjudication_time.strftime("%Y-%m-%d"),
        "claim_status": result["status"],
        "allowed_amount": result["allowed_amount"],
        "paid_amount": result["paid_amount"],
        "patient_responsibility_amount":
            result["patient_responsibility_amount"],
        "days_to_adjudication": result["days_to_adjudication"],
        "days_service_to_adjudication":
            result["days_service_to_adjudication"],
        "denial_adjustment_group_code": (
            denial_reason["group_code"] if denial_reason else None
        ),
        "denial_reason_code": (
            denial_reason["reason_code"] if denial_reason else None
        ),
        "denial_remark_code": (
            denial_reason["remark_code"] if denial_reason else None
        ),
        "denial_reason_category": (
            denial_reason["reason_category"] if denial_reason else None
        ),
    }
    plan["events"].append(_state_event(
        "remittance",
        adjudication_time,
        "electronic_remittance",
        "835",
        payer_id,
        organization_id,
        result["status"],
        accepted_submission_ref,
        revision_number=revision_number,
        response_code="4" if denial_reason else "1",
        claim_payment_status_code="4" if denial_reason else "1",
        claim_adjustment_group_code=(
            denial_reason["group_code"] if denial_reason else None
        ),
        claim_adjustment_reason_code=(
            denial_reason["reason_code"] if denial_reason else None
        ),
        remittance_advice_remark_code=(
            denial_reason["remark_code"] if denial_reason else None
        ),
        adjustment_amount=(
            float(claim["billed_amount"]) if denial_reason else None
        ),
        claim_patch=final_patch,
    ))
    plan["events"].sort(key=lambda event: event["event_timestamp"])
    plan["intermediary_organization_id"] = intermediary_id


def _schedule_payer_stage(
    plan,
    claim,
    stage,
    clearinghouse_id,
    config,
    rng,
    eligibility_checked=True,
    eligible=True,
    rejection_distribution=None,
):
    """Schedule a claim's release from the clearinghouse and its payer lifecycle."""
    organization_id = claim["submitting_organization_id"]
    payer_id = claim["payer_organization_id"]
    primary_cdt_code = claim["primary_cdt_code"]
    release_method = stage["release_method"]
    submission_time = pd.Timestamp(stage["payer_submission_time"])
    submission_parent = "clearinghouse_receipt"
    if stage["hold_reason"]:
        submission_parent = "clearinghouse_release"
        if "clearinghouse_release" not in plan["event_ids"]:
            corrected_by_provider = release_method == "corrected_by_provider"
            plan["events"].append(_state_event(
                "clearinghouse_release",
                stage["release_time"],
                "clearinghouse_release",
                "INTERNAL",
                organization_id if corrected_by_provider else clearinghouse_id,
                clearinghouse_id if corrected_by_provider else payer_id,
                release_method,
                "clearinghouse_hold",
                response_code=stage["hold_reason"]["edit_code"],
            ))

    received = pd.Timestamp(claim["clearinghouse_received_date"])
    submission_patch = {
        "claim_status": "pending",
        "submission_count": 1,
        "payer_submission_date": submission_time.strftime("%Y-%m-%d"),
        "days_received_to_payer_submission": (
            submission_time.normalize() - received.normalize()
        ).days,
        "clearinghouse_release_method": release_method,
    }
    plan["events"].extend([
        _state_event(
            "initial_submission",
            submission_time,
            "claim_submission",
            "837D",
            clearinghouse_id,
            payer_id,
            "submitted",
            submission_parent,
            claim_patch=submission_patch,
        ),
        _state_event(
            "initial_ack",
            submission_time + timedelta(minutes=20),
            "syntax_acknowledgement",
            "999",
            payer_id,
            clearinghouse_id,
            "accepted",
            "initial_submission",
            response_code="A",
            response_time_hours=0.33,
        ),
    ])
    submitted_claim = {**claim, **submission_patch}

    rejection_probability, _ = claim_risk_probabilities(
        config,
        primary_cdt_code,
        payer_id,
        organization_id,
        eligibility_checked,
        eligible,
        bool(claim["has_attachment"]),
        release_method,
    )
    initially_rejected = rng.random() < rejection_probability
    rejection_reason = (
        choose_rejection_reason(
            rng,
            primary_cdt_code,
            eligibility_checked,
            eligible,
            rejection_distribution,
        )
        if initially_rejected else None
    )
    will_correct = (
        initially_rejected
        and rng.random() < config["pct_initial_rejections_corrected"]
    )
    acknowledgement_time = submission_time + timedelta(hours=1)
    acknowledgement_patch = {}
    if rejection_reason:
        acknowledgement_patch["initial_rejection_category"] = (
            rejection_reason["reason_category"]
        )
        if not will_correct:
            acknowledgement_patch.update({
                "claim_status": "rejected",
                "has_attachment": False,
            })
    plan["events"].append(_state_event(
        "first_ca",
        acknowledgement_time,
        "claim_acknowledgement",
        "277CA",
        payer_id,
        organization_id,
        "rejected" if initially_rejected else "accepted",
        "initial_submission",
        response_code=(
            ":".join(
                value for value in [
                    rejection_reason["category_code"],
                    rejection_reason["status_code"],
                    rejection_reason["entity_identifier_code"],
                ] if value
            )
            if rejection_reason else "A2:20"
        ),
        response_time_hours=1.0,
        claim_status_category_code=(
            rejection_reason["category_code"] if rejection_reason else "A2"
        ),
        claim_status_code=(
            rejection_reason["status_code"] if rejection_reason else "20"
        ),
        entity_identifier_code=(
            rejection_reason["entity_identifier_code"]
            if rejection_reason else None
        ),
        claim_patch=acknowledgement_patch or None,
    ))
    if initially_rejected and not will_correct:
        plan["events"].sort(key=lambda event: event["event_timestamp"])
        return

    accepted_time = acknowledgement_time
    if will_correct:
        correction_time = acknowledgement_time + timedelta(
            days=int(rng.integers(1, 8))
        )
        plan["events"].extend([
            _state_event(
                "corrected_submission",
                correction_time,
                "claim_submission",
                "837D",
                clearinghouse_id,
                payer_id,
                "resubmitted",
                "first_ca",
                revision_number=1,
                claim_patch={"submission_count": 2},
            ),
            _state_event(
                "corrected_ack",
                correction_time + timedelta(minutes=20),
                "syntax_acknowledgement",
                "999",
                payer_id,
                clearinghouse_id,
                "accepted",
                "corrected_submission",
                revision_number=1,
                response_code="A",
                response_time_hours=0.33,
            ),
            _state_event(
                "corrected_ca",
                correction_time + timedelta(hours=1),
                "claim_acknowledgement",
                "277CA",
                payer_id,
                organization_id,
                "accepted",
                "corrected_submission",
                revision_number=1,
                response_code="A2:20",
                response_time_hours=1.0,
                claim_status_category_code="A2",
                claim_status_code="20",
            ),
        ])
        submitted_claim["submission_count"] = 2
        accepted_time = correction_time + timedelta(hours=1)

    _schedule_accepted_claim(
        plan,
        submitted_claim,
        accepted_time,
        "accepted_submission",
        config,
        rng,
        accepted_time.normalize() + timedelta(days=1),
        eligibility_checked=eligibility_checked,
        eligible=eligible,
    )


def _held_claim_stage(claim_events, config, rng, next_day):
    """Rebuild the clearinghouse stage for a claim still held after history."""
    receipt = claim_events[
        claim_events["transaction_type"] == "clearinghouse_receipt"
    ].iloc[0]
    received_time = pd.Timestamp(receipt["event_timestamp"])
    holds = claim_events[
        claim_events["transaction_type"] == "clearinghouse_edit_hold"
    ]
    releases = claim_events[
        claim_events["transaction_type"] == "clearinghouse_release"
    ]
    if holds.empty:
        return {
            "hold_reason": None,
            "release_method": "passed_edits",
            "release_time": None,
            "payer_submission_time": max(
                received_time + timedelta(hours=1),
                next_day + timedelta(minutes=30),
            ),
        }

    edit_code = holds.iloc[0]["response_code"]
    hold_reason = next(
        reason for reason in CLEARINGHOUSE_EDIT_REASONS
        if reason["edit_code"] == edit_code
    )
    if not releases.empty:
        release_time = pd.Timestamp(releases.iloc[0]["event_timestamp"])
        return {
            "hold_reason": hold_reason,
            "release_method": releases.iloc[0]["outcome"],
            "release_time": release_time,
            "payer_submission_time": max(
                release_time + timedelta(minutes=10),
                next_day + timedelta(minutes=30),
            ),
        }

    auto_release_time = received_time.normalize() + timedelta(
        days=config["clearinghouse_auto_release_days"], hours=2
    )
    correction_days = (auto_release_time.normalize() - next_day).days
    if (
        correction_days > 0
        and rng.random() < config["pct_clearinghouse_holds_corrected"]
    ):
        release_time = next_day + timedelta(
            days=int(rng.integers(0, correction_days)),
            hours=int(rng.integers(8, 18)),
        )
        release_method = "corrected_by_provider"
    else:
        release_time = max(auto_release_time, next_day + timedelta(hours=2))
        release_method = "auto_released"
    return {
        "hold_reason": hold_reason,
        "release_method": release_method,
        "release_time": release_time,
        "payer_submission_time": release_time + timedelta(minutes=10),
    }


def build_historical_state(claims, transactions, config):
    """Create resumable state after the one-time historical load."""
    last_run_date = pd.Timestamp(config["end_date"]).normalize()
    profile = calculate_trend_profile(claims, transactions, config)
    state = {
        "state_version": STATE_VERSION,
        "seed": config["seed"],
        "output_format": config["output_format"],
        "last_run_date": last_run_date.strftime("%Y-%m-%d"),
        "counters": {
            "patient": _numeric_suffix_max(claims["patient_key"]),
            "claim": _numeric_suffix_max(claims["claim_id"]),
            "transaction": _numeric_suffix_max(
                transactions["transaction_id"]
            ),
        },
        "trend_profile": profile,
        "pending_claims": {},
    }

    rng = np.random.default_rng(
        config["seed"] + int(last_run_date.strftime("%Y%m%d"))
    )
    for _, claim_row in claims[
        claims["claim_status"] == "pending"
    ].iterrows():
        claim = claim_row.to_dict()
        claim_events = transactions[
            transactions["claim_id"] == claim["claim_id"]
        ].sort_values("event_sequence")
        accepted = claim_events[
            (claim_events["edi_transaction_type"] == "277CA")
            & (claim_events["outcome"] == "accepted")
        ]
        if accepted.empty:
            continue
        accepted_event = accepted.iloc[-1]
        accepted_submission_id = accepted_event["parent_transaction_id"]
        intermediary_values = claim_events[
            "intermediary_organization_id"
        ].dropna()
        plan = {
            "claim_id": claim["claim_id"],
            "patient_key": claim["patient_key"],
            "event_ids": {
                "accepted_submission": accepted_submission_id,
            },
            "next_sequence": int(claim_events["event_sequence"].max()) + 1,
            "intermediary_organization_id": (
                intermediary_values.iloc[0]
                if not intermediary_values.empty else None
            ),
            "events": [],
        }
        _schedule_accepted_claim(
            plan,
            claim,
            max(
                pd.Timestamp(accepted_event["event_timestamp"]),
                last_run_date - timedelta(days=4),
            ),
            "accepted_submission",
            config,
            rng,
            last_run_date + timedelta(days=1),
            set(claim_events["edi_transaction_type"]),
            bool(
                (
                    claim_events["edi_transaction_type"] == "271"
                ).any()
            ),
            not (
                (
                    claim_events["edi_transaction_type"] == "271"
                )
                & claim_events["outcome"].eq("inactive_coverage")
            ).any(),
        )
        if plan["events"]:
            state["pending_claims"][claim["claim_id"]] = plan

    clearinghouse_id = transactions.loc[
        transactions["transaction_type"] == "clearinghouse_receipt",
        "receiver_organization_id",
    ].iloc[0]
    next_day = last_run_date + timedelta(days=1)
    for _, claim_row in claims[
        claims["claim_status"] == "held_at_clearinghouse"
    ].iterrows():
        claim = claim_row.to_dict()
        claim_events = transactions[
            transactions["claim_id"] == claim["claim_id"]
        ].sort_values("event_sequence")
        event_ids = {}
        for transaction_type in [
            "clearinghouse_receipt",
            "clearinghouse_edit_hold",
            "clearinghouse_release",
        ]:
            matches = claim_events[
                claim_events["transaction_type"] == transaction_type
            ]
            if not matches.empty:
                key = (
                    "clearinghouse_hold"
                    if transaction_type == "clearinghouse_edit_hold"
                    else transaction_type
                )
                event_ids[key] = matches.iloc[0]["transaction_id"]
        intermediary_values = claim_events[
            "intermediary_organization_id"
        ].dropna()
        plan = {
            "claim_id": claim["claim_id"],
            "patient_key": claim["patient_key"],
            "event_ids": event_ids,
            "next_sequence": int(claim_events["event_sequence"].max()) + 1,
            "intermediary_organization_id": (
                intermediary_values.iloc[0]
                if not intermediary_values.empty else None
            ),
            "events": [],
        }
        eligibility_responses = claim_events[
            claim_events["edi_transaction_type"] == "271"
        ]
        _schedule_payer_stage(
            plan,
            claim,
            _held_claim_stage(claim_events, config, rng, next_day),
            clearinghouse_id,
            config,
            rng,
            not eligibility_responses.empty,
            not eligibility_responses["outcome"].eq(
                "inactive_coverage"
            ).any(),
        )
        state["pending_claims"][claim["claim_id"]] = plan

    return state


def _write_state(state, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n"
    )
    os.replace(temporary_path, path)


def _load_state(path):
    state = json.loads(Path(path).read_text())
    if state.get("state_version") != STATE_VERSION:
        raise ValueError(
            f"Unsupported generator state version: "
            f"{state.get('state_version')}"
        )
    return state


def _load_output_table(output_dir, name, output_format):
    path = Path(output_dir) / f"{name}.{output_format}"
    if not path.exists():
        raise FileNotFoundError(
            f"Required historical output is missing: {path}"
        )
    if output_format == "parquet":
        return pd.read_parquet(path)
    dataframe = pd.read_csv(path, keep_default_na=True)
    code_columns = {
        "claim_status_code",
        "claim_payment_status_code",
        "claim_adjustment_reason_code",
        "denial_reason_code",
        "entity_identifier_code",
    }
    for column in code_columns.intersection(dataframe.columns):
        dataframe[column] = dataframe[column].map(
            lambda value: (
                None
                if pd.isna(value)
                else (
                    str(int(value))
                    if isinstance(value, (float, np.floating))
                    and float(value).is_integer()
                    else str(value)
                )
            )
        )
    return dataframe


def _write_output_table(dataframe, output_dir, name, output_format):
    path = Path(output_dir) / f"{name}.{output_format}"
    temporary_path = path.with_name(f".{path.name}.tmp")
    if output_format == "parquet":
        dataframe.to_parquet(temporary_path, index=False)
    else:
        dataframe.to_csv(temporary_path, index=False)
    os.replace(temporary_path, path)


def _choose_from_distribution(distribution, rng, fallback):
    if not distribution:
        return str(rng.choice(fallback))
    values = list(distribution)
    probabilities = np.asarray(
        [distribution[value] for value in values], dtype=float
    )
    probabilities /= probabilities.sum()
    return str(rng.choice(values, p=probabilities))


def _daily_event_row(
    state,
    claim_id,
    patient_key,
    sequence,
    timestamp,
    transaction_type,
    edi_transaction_type,
    sender_id,
    receiver_id,
    outcome,
    intermediary_id=None,
    parent_transaction_id=None,
    revision_number=0,
    response_code=None,
    response_time_hours=None,
    claim_status_category_code=None,
    claim_status_code=None,
    entity_identifier_code=None,
    claim_payment_status_code=None,
    claim_adjustment_group_code=None,
    claim_adjustment_reason_code=None,
    remittance_advice_remark_code=None,
    adjustment_amount=None,
):
    state["counters"]["transaction"] += 1
    transaction_id = (
        f"EVT-{state['counters']['transaction']:013d}"
    )
    return transaction_id, {
        "transaction_id": transaction_id,
        "claim_id": claim_id,
        "patient_key": patient_key,
        "event_sequence": sequence,
        "transaction_type": transaction_type,
        "edi_transaction_type": edi_transaction_type,
        "event_timestamp": pd.Timestamp(timestamp).strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "sender_organization_id": sender_id,
        "receiver_organization_id": receiver_id,
        "intermediary_organization_id": intermediary_id,
        "parent_transaction_id": parent_transaction_id,
        "revision_number": revision_number,
        "outcome": outcome,
        "response_code": response_code,
        "response_time_hours": response_time_hours,
        "claim_status_category_code": claim_status_category_code,
        "claim_status_code": claim_status_code,
        "entity_identifier_code": entity_identifier_code,
        "claim_payment_status_code": claim_payment_status_code,
        "claim_adjustment_group_code": claim_adjustment_group_code,
        "claim_adjustment_reason_code": claim_adjustment_reason_code,
        "remittance_advice_remark_code":
            remittance_advice_remark_code,
        "adjustment_amount": adjustment_amount,
    }


def _materialize_scheduled_events(
    state, run_date, claims, transaction_rows
):
    for column in [
        "final_adjudication_date",
        "claim_status",
        "payer_submission_date",
        "clearinghouse_release_method",
        "initial_rejection_category",
        "denial_adjustment_group_code",
        "denial_reason_code",
        "denial_remark_code",
        "denial_reason_category",
    ]:
        if column in claims.columns:
            claims[column] = claims[column].astype(object)
    claims_by_id = claims.set_index("claim_id", drop=False)
    completed_plans = []
    for claim_id, plan in state["pending_claims"].items():
        remaining_events = []
        for event in sorted(
            plan["events"], key=lambda item: item["event_timestamp"]
        ):
            if pd.Timestamp(event["event_timestamp"]).normalize() > run_date:
                remaining_events.append(event)
                continue
            parent_ref = event["parent_ref"]
            parent_transaction_id = plan["event_ids"].get(
                parent_ref, parent_ref
            )
            transaction_id, row = _daily_event_row(
                state,
                claim_id,
                plan["patient_key"],
                plan["next_sequence"],
                event["event_timestamp"],
                event["transaction_type"],
                event["edi_transaction_type"],
                event["sender_organization_id"],
                event["receiver_organization_id"],
                event["outcome"],
                plan.get("intermediary_organization_id"),
                parent_transaction_id,
                event["revision_number"],
                event["response_code"],
                event["response_time_hours"],
                event["claim_status_category_code"],
                event["claim_status_code"],
                event["entity_identifier_code"],
                event["claim_payment_status_code"],
                event["claim_adjustment_group_code"],
                event["claim_adjustment_reason_code"],
                event["remittance_advice_remark_code"],
                event["adjustment_amount"],
            )
            transaction_rows.append(row)
            plan["event_ids"][event["event_key"]] = transaction_id
            if event["event_key"] in {
                "initial_submission",
                "corrected_submission",
            }:
                plan["event_ids"]["accepted_submission"] = transaction_id
            plan["next_sequence"] += 1
            for column, value in (event.get("claim_patch") or {}).items():
                claims_by_id.at[claim_id, column] = value
        plan["events"] = remaining_events
        if not remaining_events:
            completed_plans.append(claim_id)
    for claim_id in completed_plans:
        del state["pending_claims"][claim_id]
    return claims_by_id.reset_index(drop=True)


def _generate_daily_new_claims(
    state,
    run_date,
    config,
    organizations,
    practices,
    practitioners,
    affiliations,
    addresses,
    patients,
):
    day_seed = state["seed"] + int(run_date.strftime("%Y%m%d"))
    rng = np.random.default_rng(day_seed)
    profile = state["trend_profile"]
    expected_claims = expected_daily_claim_count(
        profile, run_date, config["annual_growth_rate"]
    )
    claim_count = int(rng.poisson(expected_claims))
    if claim_count == 0:
        return pd.DataFrame(), pd.DataFrame(), []

    active_organizations = organizations[
        organizations["organization_type"].isin(["practice", "dso"])
        & (pd.to_datetime(organizations["start_date"]) <= run_date)
        & (
            pd.to_datetime(
                organizations["end_date"], errors="coerce"
            ).fillna(pd.Timestamp.max.normalize()) >= run_date
        )
    ]
    active_ids = set(active_organizations["organization_id"].astype(str))
    if not active_ids:
        return pd.DataFrame(), pd.DataFrame(), []
    organization_mix = {
        key: value for key, value in profile["mix"][
            "submitting_organization"
        ].items() if key in active_ids
    }
    payer_ids, payer_probabilities = payer_assignment_probabilities(
        organizations, config
    )
    intermediary_ids = organizations.loc[
        organizations["organization_type"].isin(
            ["pms_vendor", "trading_partner"]
        ),
        "organization_id",
    ].astype(str).tolist()
    clearinghouse_id = clearinghouse_organization_id(
        organizations, "organization_id", "organization_type"
    )
    trend_config = config.copy()
    trend_config.update({
        "pct_claims_rejected_initially":
            profile["rates"]["initial_rejection"],
        "pct_claims_denied": profile["rates"]["denial_after_acceptance"],
        "pct_claims_partially_paid":
            profile["rates"]["partial_payment_after_acceptance"],
        "pct_initial_rejections_corrected":
            profile["rates"]["rejection_correction"],
        "_denial_reason_distribution": profile["mix"]["denial_reason"],
    })

    internal_practices = practices.rename(
        columns={"organization_id": "client_id"}
    )
    provider_lookup = build_provider_lookup(
        affiliations, internal_practices
    )
    address_state = addresses.set_index("address_key")["state"].to_dict()
    if "originating_organization_id" in patients.columns:
        patient_groups = {
            str(key): group.to_dict("records")
            for key, group in patients.groupby(
                "originating_organization_id"
            )
        }
    else:
        patient_groups = {}

    new_patients = []
    new_claims = []
    transaction_rows = []
    for _ in range(claim_count):
        organization_id = _choose_from_distribution(
            organization_mix,
            rng,
            sorted(active_ids),
        )
        provider_list = provider_lookup.get(organization_id, [])
        provider = pick_provider_for_date(
            provider_list, run_date, rng
        )
        if not provider:
            continue

        existing_patients = patient_groups.get(organization_id, [])
        if existing_patients and rng.random() < 0.70:
            patient = existing_patients[
                int(rng.integers(0, len(existing_patients)))
            ]
            payer_id = str(patient["payer_organization_id"])
        else:
            payer_id = rng.choice(
                payer_ids, p=payer_probabilities
            )
            state["counters"]["patient"] += 1
            patient_key = (
                f"PAT-{state['counters']['patient']:09d}"
            )
            birth_date = pd.Timestamp("1940-01-01") + timedelta(
                days=int(rng.integers(
                    0,
                    (
                        pd.Timestamp("2018-12-31")
                        - pd.Timestamp("1940-01-01")
                    ).days,
                ))
            )
            patient = {
                "patient_key": patient_key,
                "originating_organization_id": organization_id,
                "member_id": (
                    f"MBR-{rng.integers(100000000, 999999999)}"
                ),
                "date_of_birth": birth_date.strftime("%Y-%m-%d"),
                "gender": rng.choice(
                    ["female", "male", "unknown"],
                    p=[0.49, 0.49, 0.02],
                ),
                "state": address_state.get(
                    provider["service_address_key"], "NA"
                ),
                "payer_organization_id": payer_id,
                "coverage_start_date": config["start_date"],
                "coverage_end_date": "9999-12-31",
            }
            new_patients.append(patient)
            patient_groups.setdefault(organization_id, []).append(patient)

        state["counters"]["claim"] += 1
        claim_id = f"CLM-{state['counters']['claim']:012d}"
        primary_cdt_code = _choose_from_distribution(
            profile["mix"]["cdt"], rng, CDT_CODES
        )
        attachment_probability = config["pct_claims_with_attachment"]
        if primary_cdt_code in ATTACHMENT_SENSITIVE_CDT_CODES:
            attachment_probability = min(
                0.80, attachment_probability * 2.5
            )
        else:
            attachment_probability *= 0.35
        has_attachment = rng.random() < attachment_probability
        billed_amount = round(
            float(np.clip(rng.lognormal(5.8, 0.8), 50, 7500)), 2
        )
        intermediary_id = (
            str(rng.choice(intermediary_ids))
            if intermediary_ids
            and rng.random() < config[
                "pct_claims_routed_via_intermediary"
            ]
            else None
        )

        service_date = run_date - timedelta(
            days=sample_receipt_lag_days(
                provider["practice_id"], config, rng
            )
        )
        sequence = 0
        event_ids = {}
        eligibility_checked = (
            rng.random() < config["pct_claims_with_eligibility"]
        )
        eligible = True
        if eligibility_checked:
            eligible = rng.random() < 0.97
            eligibility_time = service_date - timedelta(
                days=int(rng.integers(1, 15)), hours=-8
            )
            sequence += 1
            request_id, request_row = _daily_event_row(
                state, claim_id, patient["patient_key"], sequence,
                eligibility_time, "eligibility_request", "270",
                organization_id, payer_id, "submitted",
                intermediary_id,
            )
            transaction_rows.append(request_row)
            sequence += 1
            _, response_row = _daily_event_row(
                state, claim_id, patient["patient_key"], sequence,
                eligibility_time + timedelta(minutes=15),
                "eligibility_response", "271", payer_id,
                organization_id,
                "eligible" if eligible else "inactive_coverage",
                intermediary_id, request_id, response_code=(
                    "1" if eligible else "6"
                ), response_time_hours=0.25,
            )
            transaction_rows.append(response_row)

        received_time = run_date + timedelta(
            hours=int(rng.integers(7, 20)),
            minutes=int(rng.integers(0, 60)),
        )
        sequence += 1
        receipt_id, receipt_row = _daily_event_row(
            state, claim_id, patient["patient_key"], sequence,
            received_time, "clearinghouse_receipt", "837D",
            organization_id, clearinghouse_id, "received", intermediary_id,
        )
        transaction_rows.append(receipt_row)
        event_ids["clearinghouse_receipt"] = receipt_id

        sequence += 1
        _, ack_row = _daily_event_row(
            state, claim_id, patient["patient_key"], sequence,
            received_time + timedelta(minutes=5),
            "syntax_acknowledgement", "999", clearinghouse_id,
            organization_id, "accepted", intermediary_id,
            receipt_id, response_code="A", response_time_hours=0.08,
        )
        transaction_rows.append(ack_row)

        stage = sample_clearinghouse_stage(received_time, config, rng)
        hold_reason = stage["hold_reason"]
        if hold_reason:
            sequence += 1
            hold_id, hold_row = _daily_event_row(
                state, claim_id, patient["patient_key"], sequence,
                received_time + timedelta(minutes=6),
                "clearinghouse_edit_hold", "INTERNAL", clearinghouse_id,
                organization_id, "held", intermediary_id, receipt_id,
                response_code=hold_reason["edit_code"],
            )
            transaction_rows.append(hold_row)
            event_ids["clearinghouse_hold"] = hold_id

        claim = {
            "claim_id": claim_id,
            "patient_key": patient["patient_key"],
            "payer_organization_id": payer_id,
            "submitting_organization_id": organization_id,
            "submitting_practice_key": provider["practice_key"],
            "submitting_practice_id": provider["practice_id"],
            "performing_practitioner_key": provider["practitioner_key"],
            "service_address_key": provider["service_address_key"],
            "service_date": service_date.strftime("%Y-%m-%d"),
            "clearinghouse_received_date": run_date.strftime("%Y-%m-%d"),
            "payer_submission_date": None,
            "final_adjudication_date": None,
            "claim_status": "held_at_clearinghouse",
            "submission_count": 0,
            "primary_cdt_code": primary_cdt_code,
            "procedure_count": int(rng.integers(1, 6)),
            "has_attachment": has_attachment,
            "billed_amount": billed_amount,
            "allowed_amount": 0.0,
            "paid_amount": 0.0,
            "patient_responsibility_amount": 0.0,
            "days_service_to_received": (run_date - service_date).days,
            "days_received_to_payer_submission": None,
            "days_to_adjudication": None,
            "days_service_to_adjudication": None,
            "clearinghouse_release_method": None,
            "clearinghouse_hold_reason": (
                hold_reason["reason_category"] if hold_reason else None
            ),
            "initial_rejection_category": None,
            "denial_adjustment_group_code": None,
            "denial_reason_code": None,
            "denial_remark_code": None,
            "denial_reason_category": None,
        }
        new_claims.append(claim)

        plan = {
            "claim_id": claim_id,
            "patient_key": patient["patient_key"],
            "event_ids": event_ids,
            "next_sequence": sequence + 1,
            "intermediary_organization_id": intermediary_id,
            "events": [],
        }
        _schedule_payer_stage(
            plan,
            claim,
            stage,
            clearinghouse_id,
            trend_config,
            rng,
            eligibility_checked,
            eligible,
            profile["mix"]["rejection_code"],
        )
        state["pending_claims"][claim_id] = plan

    return (
        pd.DataFrame(new_patients),
        pd.DataFrame(new_claims),
        transaction_rows,
    )


def run_daily_generation(config, run_date, state_path):
    """Append one deterministic day and mature previously pending claims."""
    state = _load_state(state_path)
    config["seed"] = state["seed"]
    last_run_date = pd.Timestamp(state["last_run_date"]).normalize()
    expected_run_date = last_run_date + timedelta(days=1)
    run_date = (
        pd.Timestamp(run_date).normalize()
        if run_date else expected_run_date
    )
    if run_date != expected_run_date:
        raise ValueError(
            f"Daily runs must be sequential. Expected "
            f"{expected_run_date:%Y-%m-%d}, received {run_date:%Y-%m-%d}."
        )
    if state["output_format"] != config["output_format"]:
        raise ValueError(
            "Daily output format must match the historical load"
        )

    output_dir = config["output_dir"]
    organizations = _load_output_table(
        output_dir, "dim_organization", config["output_format"]
    )
    addresses = _load_output_table(
        output_dir, "dim_address", config["output_format"]
    )
    practices = _load_output_table(
        output_dir, "dim_practice", config["output_format"]
    )
    practitioners = _load_output_table(
        output_dir, "dim_practitioner", config["output_format"]
    )
    affiliations = _load_output_table(
        output_dir,
        "dim_practitioner_affiliation",
        config["output_format"],
    )
    patients = _load_output_table(
        output_dir, "dim_patient", config["output_format"]
    )
    claims = _load_output_table(
        output_dir, "fact_claim", config["output_format"]
    )
    transactions = _load_output_table(
        output_dir, "fact_claim_transaction", config["output_format"]
    )

    new_transaction_rows = []
    new_patients, new_claims, new_claim_events = (
        _generate_daily_new_claims(
            state,
            run_date,
            config,
            organizations,
            practices,
            practitioners,
            affiliations,
            addresses,
            patients,
        )
    )
    new_transaction_rows.extend(new_claim_events)
    if not new_patients.empty:
        patients = pd.concat([patients, new_patients], ignore_index=True)
    if not new_claims.empty:
        claims = pd.concat([claims, new_claims], ignore_index=True)
    claims = _materialize_scheduled_events(
        state, run_date, claims, new_transaction_rows
    )
    if new_transaction_rows:
        transactions = pd.concat(
            [transactions, pd.DataFrame(new_transaction_rows)],
            ignore_index=True,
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
    state["last_run_date"] = run_date.strftime("%Y-%m-%d")
    state["trend_profile"] = calculate_trend_profile(
        claims, transactions, config
    )
    _write_output_table(
        patients, output_dir, "dim_patient", config["output_format"]
    )
    _write_output_table(
        claims, output_dir, "fact_claim", config["output_format"]
    )
    _write_output_table(
        transactions,
        output_dir,
        "fact_claim_transaction",
        config["output_format"],
    )
    _write_state(state, state_path)
    return {
        "run_date": run_date.strftime("%Y-%m-%d"),
        "new_claims": len(new_claims),
        "new_patients": len(new_patients),
        "new_events": len(new_transaction_rows),
        "pending_claims": len(state["pending_claims"]),
    }


def claims_main():
    parser = argparse.ArgumentParser(
        description="Dental claims and EDI lifecycle synthetic data generator"
    )
    parser.add_argument("--start-date", type=str)
    parser.add_argument("--end-date", type=str)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--output-dir", type=str, default=".")
    parser.add_argument("--format", choices=["csv", "parquet"], default="csv")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--organization-churn-rate", type=float)
    parser.add_argument("--claim-sampling-rate", type=float)
    parser.add_argument("--initial-rejection-rate", type=float)
    parser.add_argument("--denial-rate", type=float)
    parser.add_argument("--rejection-correction-rate", type=float)
    parser.add_argument("--partial-payment-rate", type=float)
    parser.add_argument(
        "--mode",
        choices=["historical", "daily"],
        default="historical",
        help="Create a historical load or append the next simulated day",
    )
    parser.add_argument(
        "--run-date",
        type=str,
        help="Daily mode date; defaults to the day after the saved state",
    )
    parser.add_argument(
        "--state-file",
        type=str,
        help="State path; defaults to OUTPUT_DIR/generator_state.json",
    )
    args = parser.parse_args()

    cfg = CONFIG.copy()
    if args.start_date:
        cfg["start_date"] = args.start_date
    if args.end_date:
        cfg["end_date"] = args.end_date
    cfg["output_dir"] = args.output_dir
    cfg["output_format"] = args.format
    cfg["seed"] = args.seed
    if args.organization_churn_rate is not None:
        cfg["organization_churn_rate"] = args.organization_churn_rate
    if args.claim_sampling_rate is not None:
        cfg["claim_sampling_rate"] = args.claim_sampling_rate
    if args.initial_rejection_rate is not None:
        cfg["pct_claims_rejected_initially"] = (
            args.initial_rejection_rate
        )
    if args.denial_rate is not None:
        cfg["pct_claims_denied"] = args.denial_rate
    if args.rejection_correction_rate is not None:
        cfg["pct_initial_rejections_corrected"] = (
            args.rejection_correction_rate
        )
    if args.partial_payment_rate is not None:
        cfg["pct_claims_partially_paid"] = args.partial_payment_rate

    if not 0 <= cfg["organization_churn_rate"] <= 1:
        raise ValueError("organization_churn_rate must be between 0 and 1")
    if not 0 < cfg["claim_sampling_rate"] <= 1:
        raise ValueError("claim_sampling_rate must be greater than 0 and at most 1")
    for rate_name in [
        "pct_claims_rejected_initially",
        "pct_claims_denied",
        "pct_initial_rejections_corrected",
        "pct_claims_partially_paid",
    ]:
        if not 0 <= cfg[rate_name] <= 1:
            raise ValueError(f"{rate_name} must be between 0 and 1")

    state_path = (
        args.state_file
        or os.path.join(cfg["output_dir"], "generator_state.json")
    )
    if args.mode == "daily":
        summary = run_daily_generation(
            cfg, args.run_date, state_path
        )
        print("=" * 65)
        print(f"DAILY DENTAL ACTIVITY: {summary['run_date']}")
        print("=" * 65)
        print(f"  New claims: {summary['new_claims']:,}")
        print(f"  New patients: {summary['new_patients']:,}")
        print(f"  New events: {summary['new_events']:,}")
        print(f"  Pending lifecycles: {summary['pending_claims']:,}")
        return

    apply_organization_scale(cfg, args.scale)

    rng = np.random.default_rng(cfg["seed"])
    os.makedirs(cfg["output_dir"], exist_ok=True)

    print("=" * 65)
    print("DENTAL CLAIMS LIFECYCLE DATA GENERATOR")
    print("=" * 65)
    print(f"Date range: {cfg['start_date']} → {cfg['end_date']}")
    print(f"Scale: {args.scale}x")
    print(f"Claim sampling rate: {cfg['claim_sampling_rate']:.2%}")
    print(f"Organization churn rate: {cfg['organization_churn_rate']:.1%}\n")

    print("Step 1: Organizations...")
    internal_organizations = generate_clients(cfg, rng)
    for organization_type, count in internal_organizations[
        "client_type"
    ].value_counts().sort_index().items():
        print(f"  {organization_type}: {count:,}")

    print("\nStep 2: Addresses...")
    total_locations = internal_organizations.loc[
        internal_organizations["client_type"].isin(["practice", "dso"]),
        "num_locations",
    ].sum()
    addresses = generate_addresses(int(total_locations * 1.3) + 50, rng)
    print(f"  {len(addresses):,} addresses")

    print("\nStep 3: Practices...")
    practice_organizations = internal_organizations[
        internal_organizations["client_type"].isin(["practice", "dso"])
    ]
    practices_internal, practice_natural_ids = generate_practices(
        practice_organizations, addresses, cfg, rng
    )
    print(
        f"  {practices_internal['practice_id'].nunique():,} practices; "
        f"{sum(len(keys) > 1 for keys in practice_natural_ids.values()):,} moved"
    )

    print("\nStep 4: Practitioners and affiliations...")
    practitioners, practitioner_map = generate_practitioners(
        practices_internal, cfg, rng
    )
    affiliations = generate_affiliations(
        practices_internal,
        practitioners,
        practitioner_map,
        cfg,
        rng,
        addresses,
    )
    print(f"  {len(practitioners):,} practitioners")
    print(f"  {len(affiliations):,} affiliation records")

    print("\nStep 5: Claims and EDI lifecycle events...")
    patients, claims, transactions = generate_claim_lifecycles(
        internal_organizations,
        practices_internal,
        practitioners,
        affiliations,
        addresses,
        cfg,
        rng,
    )
    print(f"  {len(patients):,} patients")
    print(f"  {len(claims):,} claims")
    print(f"  {len(transactions):,} transaction events")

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

    print("\nValidating generated data...")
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
    print("  Claim grain, keys, event ordering, and lineage checks passed.")

    print("\n" + "=" * 65)
    print("SUMMARY")
    print("=" * 65)
    for status, count in claims["claim_status"].value_counts().items():
        print(f"  {status}: {count:,}")
    print(
        f"  Average events per claim: "
        f"{len(transactions) / len(claims):.2f}"
    )

    tables = {
        "dim_address": addresses,
        "dim_organization": organizations,
        "dim_practice": practices,
        "dim_practitioner": practitioners,
        "dim_practitioner_affiliation": affiliations,
        "dim_patient": patients,
        "fact_claim": claims,
        "fact_claim_transaction": transactions,
    }
    print("\nSaving...")
    for name, dataframe in tables.items():
        path = os.path.join(cfg["output_dir"], f"{name}.{cfg['output_format']}")
        if cfg["output_format"] == "parquet":
            dataframe.to_parquet(path, index=False)
        else:
            dataframe.to_csv(path, index=False)
        print(f"  ✓ {name}.{cfg['output_format']} ({len(dataframe):,} rows)")

    state = build_historical_state(claims, transactions, cfg)
    _write_state(state, state_path)
    print(f"  ✓ generator state ({state_path})")

    print("\nDone!")


if __name__ == "__main__":
    claims_main()
