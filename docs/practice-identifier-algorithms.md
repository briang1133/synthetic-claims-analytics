# Practice Identifier Algorithms

This note defines practical algorithms for identifying dental practices,
practice groups, and practitioner-to-practice associations from claims data.
It is written for the current synthetic schema, but it also calls out stronger
signals commonly available in production claims, remittance, enrollment, or
provider-master data.

## Identifier Roles

Treat each identifier as a different signal, not as a substitute for the
others.

| Identifier | Meaning | Current synthetic field | Production-style field |
|---|---|---|---|
| Rendering provider | Individual clinician who performed care | `dim_practitioner.npi_type1` | Rendering NPI |
| Billing provider | Provider entity submitting/billing the claim | `dim_practice.npi_type2` | Billing NPI |
| Practice location | Where care happened | `fact_claim.service_address_key` | Service facility address or location id |
| Legal/payee entity | Tax or payment owner | `dim_organization.organization_id` | Billing TIN, pay-to TIN, EIN, remit/pay-to id |
| Parent platform | Common owner, DSO, or management platform | `dim_organization.organization_id` and `organization_type` | Shared TIN, pay-to, brand, contact, bank, PMS, or ownership data |

Important: real NPIs do not encode Type 1 or Type 2 in the digits. The
synthetic generator uses `npi_type1` and `npi_type2` columns to model the NPI
role explicitly.

## Algorithm 1: Claim Identifier Edges

Create a normalized claim edge table first. Most downstream logic should use
this table rather than repeatedly joining the raw claim facts.

```sql
CREATE OR REPLACE VIEW claim_identifier_edges AS
SELECT
    c.claim_id,
    c.service_date,
    c.submitting_organization_id,
    o.organization_type,
    o.organization_subtype,
    o.size_tier,
    c.submitting_practice_id,
    c.submitting_practice_key,
    p.practice_name,
    p.npi_type2 AS billing_npi,
    c.performing_practitioner_key,
    r.npi_type1 AS rendering_npi,
    r.specialty AS rendering_specialty,
    c.service_address_key,
    a.state AS service_state,
    c.payer_organization_id,
    c.primary_cdt_code,
    c.billed_amount,
    c.allowed_amount,
    c.paid_amount
FROM fact_claim c
JOIN dim_practice p
    ON c.submitting_practice_key = p.practice_key
JOIN dim_organization o
    ON c.submitting_organization_id = o.organization_id
JOIN dim_practitioner r
    ON c.performing_practitioner_key = r.practitioner_key
JOIN dim_address a
    ON c.service_address_key = a.address_key;
```

In production, add these columns when available:

```text
billing_tin_token
pay_to_tin_token
pay_to_address_key
remit_address_key
billing_contact_hash
submitter_id
clearinghouse_sender_id
pms_vendor_id
brand_name_normalized
```

Tokenize TIN/EIN values before analytics. Do not store raw TINs unless the
environment is explicitly approved for regulated tax identifiers.

## Algorithm 2: Canonical Practice Identity

The goal is to resolve the operating practice location that submitted or
generated the claim.

Preferred key order for production data:

```text
1. payer-specific provider enrollment id, when stable and mapped to location
2. billing_npi + billing_tin_token + service_location
3. billing_npi + pay_to_tin_token + service_location
4. billing_npi + service_location
5. billing_tin_token + normalized practice name + service_location
6. normalized practice name + phone/address + rendering provider cluster
```

For this synthetic schema, the durable practice identity is:

```text
canonical_practice_id = fact_claim.submitting_practice_id
```

Use `submitting_practice_id` for durable identity across moves. Use
`submitting_practice_key` when you need the SCD2 version active on the service
date.

Example feature view:

```sql
CREATE OR REPLACE VIEW practice_identity_features AS
SELECT
    submitting_practice_id AS canonical_practice_id,
    submitting_organization_id AS parent_organization_id,
    MAX(organization_type) AS observed_parent_type,
    MAX(organization_subtype) AS observed_parent_subtype,
    MAX(size_tier) AS observed_size_tier,
    MAX(practice_name) AS sample_practice_name,
    COUNT(*) AS claim_count,
    COUNT(DISTINCT rendering_npi) AS rendering_provider_count,
    COUNT(DISTINCT billing_npi) AS billing_npi_count,
    COUNT(DISTINCT service_address_key) AS service_location_count,
    COUNT(DISTINCT service_state) AS service_state_count,
    COUNT(DISTINCT payer_organization_id) AS payer_count,
    MIN(service_date) AS first_service_date,
    MAX(service_date) AS last_service_date,
    SUM(billed_amount) AS billed_amount,
    SUM(paid_amount) AS paid_amount
FROM claim_identifier_edges
GROUP BY
    submitting_practice_id,
    submitting_organization_id;
```

## Algorithm 3: Parent Organization Clustering

This identifies whether multiple practice locations belong to the same group,
DSO, or management platform.

For the synthetic schema:

```text
parent_cluster_id = submitting_organization_id
```

For production data, build weighted edges between practice candidates:

| Shared signal | Suggested weight | Interpretation |
|---|---:|---|
| Same pay-to TIN | 0.95 | Very strong common financial owner/payee |
| Same billing TIN | 0.90 | Strong common tax entity |
| Same billing NPI across locations | 0.85 | Strong common billing organization |
| Same pay-to/remit address | 0.80 | Strong central payment operation |
| Same payer enrollment group id | 0.80 | Strong payer-specific group relationship |
| Same clearinghouse submitter plus same brand | 0.65 | Moderate operational linkage |
| Same PMS vendor plus same brand/contact | 0.55 | Moderate affiliation signal |
| Same normalized brand only | 0.30 | Weak signal; never use alone |
| Same rendering provider overlap only | 0.25 | Weak signal; can indicate floaters or specialists |

Then compute connected components:

```text
hard_link_threshold = 0.85
candidate_link_threshold = 0.60

if edge_weight >= hard_link_threshold:
    place both practice candidates in the same parent cluster
elif edge_weight >= candidate_link_threshold:
    place in candidate review queue or low-confidence cluster
else:
    do not merge
```

For real data, keep both outputs:

```text
parent_cluster_id
parent_cluster_confidence
parent_cluster_evidence
```

That makes the distinction between "known same entity" and "possible DSO-like
network" explicit.

## Algorithm 4: Practice Type Classification

Create features at the parent organization level, then classify using a scored
case expression. Build this from the claim edge table so providers who work
across multiple offices are counted once at the parent level.

```sql
CREATE OR REPLACE VIEW parent_organization_features AS
SELECT
    submitting_organization_id AS parent_organization_id,
    MAX(organization_type) AS observed_parent_type,
    MAX(organization_subtype) AS observed_parent_subtype,
    MAX(size_tier) AS observed_size_tier,
    COUNT(*) AS claim_count,
    COUNT(DISTINCT submitting_practice_id) AS practice_count,
    COUNT(DISTINCT rendering_npi) AS rendering_provider_count,
    COUNT(DISTINCT billing_npi) AS billing_npi_count,
    COUNT(DISTINCT service_address_key) AS service_location_count,
    COUNT(DISTINCT service_state) AS service_state_count,
    COUNT(DISTINCT payer_organization_id) AS payer_count,
    SUM(billed_amount) AS billed_amount,
    SUM(paid_amount) AS paid_amount,
    MIN(service_date) AS first_service_date,
    MAX(service_date) AS last_service_date
FROM claim_identifier_edges
GROUP BY submitting_organization_id;
```

Synthetic-schema classifier:

```sql
CREATE OR REPLACE VIEW inferred_practice_type AS
SELECT
    f.*,
    CASE
        WHEN observed_parent_type = 'dso'
            THEN 'dso_supported_group'
        WHEN practice_count = 1
             AND rendering_provider_count = 1
            THEN 'solo_practice'
        WHEN practice_count = 1
             AND rendering_provider_count BETWEEN 2 AND 10
            THEN 'single_location_group'
        WHEN practice_count BETWEEN 2 AND 9
            THEN 'multi_location_group'
        WHEN practice_count >= 10
            THEN 'large_group_or_possible_dso'
        ELSE 'unknown'
    END AS inferred_practice_type,
    CASE
        WHEN observed_parent_type IN ('practice', 'dso')
            THEN 'high'
        WHEN practice_count >= 10
            THEN 'medium'
        ELSE 'low'
    END AS inference_confidence
FROM parent_organization_features f;
```

Production-style classifier should prefer financial and pay-to signals:

```text
solo_practice:
    one billing/pay-to TIN, one billing NPI, one location,
    one dominant rendering NPI

solo_incorporated:
    one billing/pay-to TIN, one Type 2 billing NPI, one location,
    one dominant Type 1 rendering NPI

single_location_group:
    one billing/pay-to TIN, one location, multiple rendering NPIs

multi_location_group:
    one strong parent cluster, multiple locations, usually same TIN/pay-to

large_group:
    many locations and providers under strong common billing/pay-to signals

possible_dso_affiliated:
    multiple legal billing entities with common pay-to/remit/brand/contact/PMS
    signals, especially across many locations or states
```

## Algorithm 5: Provider-to-Practice Association

Claims show observed work relationships. Affiliations should be dated and
weighted, not modeled as a single permanent provider attribute.

```sql
CREATE OR REPLACE VIEW provider_practice_association_features AS
WITH provider_totals AS (
    SELECT
        rendering_npi,
        COUNT(*) AS provider_claim_count,
        COUNT(DISTINCT submitting_practice_id) AS provider_practice_count,
        COUNT(DISTINCT service_address_key) AS provider_location_count,
        COUNT(DISTINCT service_state) AS provider_state_count
    FROM claim_identifier_edges
    GROUP BY rendering_npi
),
provider_parent AS (
    SELECT
        rendering_npi,
        submitting_organization_id AS parent_organization_id,
        COUNT(DISTINCT submitting_practice_id) AS parent_practice_count
    FROM claim_identifier_edges
    GROUP BY
        rendering_npi,
        submitting_organization_id
),
provider_practice AS (
    SELECT
        rendering_npi,
        performing_practitioner_key,
        submitting_practice_id AS canonical_practice_id,
        submitting_organization_id AS parent_organization_id,
        COUNT(*) AS association_claim_count,
        COUNT(DISTINCT service_address_key) AS association_location_count,
        MIN(service_date) AS first_service_date,
        MAX(service_date) AS last_service_date
    FROM claim_identifier_edges
    GROUP BY
        rendering_npi,
        performing_practitioner_key,
        submitting_practice_id,
        submitting_organization_id
)
SELECT
    pp.*,
    pt.provider_claim_count,
    pt.provider_practice_count,
    pt.provider_location_count,
    pt.provider_state_count,
    ppar.parent_practice_count,
    1.0 * pp.association_claim_count
        / NULLIF(pt.provider_claim_count, 0) AS provider_claim_share_at_practice,
    CASE
        WHEN 1.0 * pp.association_claim_count
             / NULLIF(pt.provider_claim_count, 0) >= 0.60
            THEN 'primary'
        WHEN ppar.parent_practice_count > 1
            THEN 'float'
        WHEN pt.provider_practice_count >= 3
            THEN 'visiting_or_contractor'
        ELSE 'secondary'
    END AS inferred_affiliation_type
FROM provider_practice pp
JOIN provider_totals pt
    ON pp.rendering_npi = pt.rendering_npi
JOIN provider_parent ppar
    ON pp.rendering_npi = ppar.rendering_npi
   AND pp.parent_organization_id = ppar.parent_organization_id;
```

Recommended thresholds:

| Pattern | Suggested label |
|---|---|
| Provider has 60% or more claims at one practice | `primary` |
| Provider has 2 or more practices under same parent cluster | `float` |
| Specialist has low-volume repeated claims at many practices | `visiting_specialist` |
| Provider abruptly shifts from one dominant practice to another | `switched_primary` |
| Provider appears briefly with low volume at one practice | `temporary_or_contractor` |

For temporal modeling, recompute the association features by month or quarter.
Then set affiliation dates from observed claim windows:

```text
effective_date = first observed service date, rounded to month start
end_date = last observed service date, rounded to month end
is_current = association observed in the most recent active window
```

Use a grace period, such as 90 or 180 days, before ending an affiliation. Dental
providers can have sparse claim patterns.

## Algorithm 6: Provider Movement Detection

Provider movement is a change in the dominant practice or parent cluster over
time.

```sql
WITH monthly_provider_practice AS (
    SELECT
        rendering_npi,
        DATE_TRUNC('month', service_date) AS service_month,
        submitting_practice_id,
        submitting_organization_id,
        COUNT(*) AS claim_count
    FROM claim_identifier_edges
    GROUP BY
        rendering_npi,
        DATE_TRUNC('month', service_date),
        submitting_practice_id,
        submitting_organization_id
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY rendering_npi, service_month
            ORDER BY claim_count DESC
        ) AS practice_rank
    FROM monthly_provider_practice
)
SELECT
    rendering_npi,
    service_month,
    submitting_practice_id AS dominant_practice_id,
    submitting_organization_id AS dominant_parent_organization_id,
    claim_count AS dominant_claim_count
FROM ranked
WHERE practice_rank = 1;
```

Interpretation rules:

```text
same provider, new dominant practice, same parent:
    floating or internal transfer

same provider, new dominant practice, new parent:
    likely job change, contractor relationship, acquisition, or credentialing change

provider active at old and new practices in same months:
    concurrent affiliation, specialist, or transition period

provider disappears then reappears after long gap:
    treat as uncertain; do not infer direct movement without enough evidence
```

## Algorithm 7: Evidence and Confidence

Do not output only a label. Output the evidence that produced the label.

Recommended columns:

```text
inferred_practice_type
practice_type_confidence
practice_type_evidence
parent_cluster_id
parent_cluster_confidence
parent_cluster_evidence
inferred_affiliation_type
affiliation_confidence
affiliation_evidence
```

Example evidence strings:

```text
single_location_group: one practice id, one billing NPI, 6 rendering NPIs
multi_location_group: same parent organization, 4 practice ids, 4 locations
possible_dso: 43 billing entities, shared pay-to TIN, shared remit address
primary_provider: 82% of provider claims at this practice in trailing 180 days
float_provider: claims at 3 locations under same parent in trailing 90 days
```

## Data Quality Watchouts

- Do not merge practices on brand name alone.
- Do not treat one rendering NPI across multiple practices as proof of a DSO.
- Do not treat one billing NPI as one physical office.
- Do not use raw TIN values in analytic marts; use governed tokens.
- Keep SCD2 practice rows separate from durable practice identity.
- Recompute provider affiliations over time; claims can reveal movement only
  after enough service history exists.
- Maintain a manual override table for known acquisitions, payer enrollment
  quirks, and corrected provider-master mappings.
