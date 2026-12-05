-- Dental Claims Lifecycle Synthetic Data Model
-- PostgreSQL-compatible DDL. Load dimensions before facts.

CREATE TABLE dim_address (
    address_key            VARCHAR(20) PRIMARY KEY,
    street_line_1          VARCHAR(120) NOT NULL,
    street_line_2          VARCHAR(120),
    city                   VARCHAR(80) NOT NULL,
    state                  CHAR(2) NOT NULL,
    zip_code               VARCHAR(10) NOT NULL,
    full_address           VARCHAR(300) NOT NULL
);

CREATE TABLE dim_organization (
    organization_id                VARCHAR(20) PRIMARY KEY,
    organization_name              VARCHAR(200) NOT NULL,
    organization_type              VARCHAR(30) NOT NULL,
    organization_subtype           VARCHAR(50) NOT NULL,
    size_tier                      VARCHAR(20) NOT NULL,
    estimated_monthly_claim_volume INTEGER NOT NULL,
    num_locations                  INTEGER NOT NULL,
    status                         VARCHAR(20) NOT NULL,
    start_date                     DATE NOT NULL,
    end_date                       DATE NOT NULL,
    exit_reason                    VARCHAR(80),
    CHECK (organization_type IN (
        'practice', 'dso', 'payer', 'pms_vendor', 'trading_partner',
        'clearinghouse'
    )),
    CHECK (status IN ('active', 'cancelled'))
);

CREATE TABLE dim_practice (
    practice_key       VARCHAR(20) PRIMARY KEY,
    practice_id        VARCHAR(30) NOT NULL,
    practice_name      VARCHAR(200) NOT NULL,
    npi_type2          CHAR(10) NOT NULL,
    organization_id    VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    address_key        VARCHAR(20) NOT NULL
        REFERENCES dim_address (address_key),
    effective_date     DATE NOT NULL,
    end_date           DATE NOT NULL,
    is_current         BOOLEAN NOT NULL,
    UNIQUE (practice_id, effective_date)
);

CREATE TABLE dim_practitioner (
    practitioner_key   VARCHAR(20) PRIMARY KEY,
    npi_type1          CHAR(10) NOT NULL UNIQUE,
    first_name         VARCHAR(80) NOT NULL,
    last_name          VARCHAR(80) NOT NULL,
    full_name          VARCHAR(180) NOT NULL,
    credential         VARCHAR(20) NOT NULL,
    specialty          VARCHAR(80) NOT NULL,
    taxonomy_code      VARCHAR(20) NOT NULL
);

CREATE TABLE dim_practitioner_affiliation (
    affiliation_key    VARCHAR(20) PRIMARY KEY,
    practitioner_key   VARCHAR(20) NOT NULL
        REFERENCES dim_practitioner (practitioner_key),
    -- practice_id is the durable natural identifier across SCD2 practice rows.
    practice_id        VARCHAR(30) NOT NULL,
    affiliation_type   VARCHAR(20) NOT NULL,
    effective_date     DATE NOT NULL,
    end_date           DATE NOT NULL,
    is_current         BOOLEAN NOT NULL,
    CHECK (affiliation_type IN ('primary', 'float'))
);

CREATE TABLE dim_patient (
    patient_key             VARCHAR(20) PRIMARY KEY,
    originating_organization_id VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    member_id               VARCHAR(30) NOT NULL,
    date_of_birth           DATE NOT NULL,
    gender                  VARCHAR(20) NOT NULL,
    state                   VARCHAR(2) NOT NULL,
    payer_organization_id   VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    coverage_start_date     DATE NOT NULL,
    coverage_end_date       DATE NOT NULL,
    CHECK (gender IN ('female', 'male', 'unknown'))
);

CREATE TABLE fact_claim (
    claim_id                         VARCHAR(30) PRIMARY KEY,
    patient_key                      VARCHAR(20) NOT NULL
        REFERENCES dim_patient (patient_key),
    payer_organization_id            VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    submitting_organization_id       VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    submitting_practice_key          VARCHAR(20) NOT NULL
        REFERENCES dim_practice (practice_key),
    submitting_practice_id           VARCHAR(30) NOT NULL,
    performing_practitioner_key      VARCHAR(20) NOT NULL
        REFERENCES dim_practitioner (practitioner_key),
    service_address_key              VARCHAR(20) NOT NULL
        REFERENCES dim_address (address_key),
    service_date                     DATE NOT NULL,
    -- Date the practice transmitted the claim to the clearinghouse.
    clearinghouse_received_date      DATE NOT NULL,
    -- Date the clearinghouse first sent the claim to the payer; NULL while
    -- the claim is held at the clearinghouse.
    payer_submission_date            DATE,
    -- Date of the 835 remittance (payment or denial).
    final_adjudication_date          DATE,
    claim_status                     VARCHAR(30) NOT NULL,
    submission_count                 INTEGER NOT NULL,
    primary_cdt_code                 VARCHAR(10) NOT NULL,
    procedure_count                  INTEGER NOT NULL,
    has_attachment                   BOOLEAN NOT NULL,
    billed_amount                    NUMERIC(14, 2) NOT NULL,
    allowed_amount                   NUMERIC(14, 2) NOT NULL,
    paid_amount                      NUMERIC(14, 2) NOT NULL,
    patient_responsibility_amount    NUMERIC(14, 2) NOT NULL,
    days_service_to_received         INTEGER NOT NULL,
    days_received_to_payer_submission INTEGER,
    -- Days from payer submission to the 835 remittance.
    days_to_adjudication             INTEGER,
    days_service_to_adjudication     INTEGER,
    clearinghouse_release_method     VARCHAR(30),
    clearinghouse_hold_reason        VARCHAR(30),
    initial_rejection_category       VARCHAR(30),
    denial_adjustment_group_code     VARCHAR(2),
    denial_reason_code               VARCHAR(5),
    denial_remark_code               VARCHAR(5),
    denial_reason_category           VARCHAR(30),
    CHECK (claim_status IN (
        'held_at_clearinghouse', 'pending', 'paid', 'partially_paid',
        'denied', 'rejected'
    )),
    CHECK (
        (claim_status = 'held_at_clearinghouse'
            AND payer_submission_date IS NULL
            AND clearinghouse_release_method IS NULL
            AND submission_count = 0)
        OR
        (claim_status <> 'held_at_clearinghouse'
            AND payer_submission_date IS NOT NULL
            AND clearinghouse_release_method IS NOT NULL
            AND submission_count >= 1)
    ),
    CHECK (clearinghouse_received_date >= service_date),
    CHECK (
        payer_submission_date IS NULL
        OR payer_submission_date >= clearinghouse_received_date
    ),
    CHECK (
        clearinghouse_release_method IS NULL
        OR clearinghouse_release_method IN (
            'passed_edits', 'corrected_by_provider', 'auto_released'
        )
    ),
    CHECK (
        clearinghouse_hold_reason IS NULL
        OR clearinghouse_hold_reason IN (
            'coding', 'eligibility', 'provider', 'payer_routing',
            'documentation'
        )
    ),
    CHECK (
        (claim_status = 'denied'
            AND denial_adjustment_group_code IS NOT NULL
            AND denial_reason_code IS NOT NULL
            AND denial_reason_category IS NOT NULL)
        OR
        (claim_status <> 'denied'
            AND denial_adjustment_group_code IS NULL
            AND denial_reason_code IS NULL
            AND denial_remark_code IS NULL
            AND denial_reason_category IS NULL)
    ),
    CHECK (
        denial_adjustment_group_code IS NULL
        OR denial_adjustment_group_code IN ('CO', 'OA', 'PI', 'PR')
    ),
    CHECK (
        initial_rejection_category IS NULL
        OR initial_rejection_category IN ('eligibility', 'provider', 'coding')
    ),
    CHECK (submission_count >= 0),
    CHECK (paid_amount <= allowed_amount),
    CHECK (allowed_amount <= billed_amount)
);

CREATE TABLE fact_claim_transaction (
    transaction_id               VARCHAR(30) PRIMARY KEY,
    claim_id                     VARCHAR(30) NOT NULL
        REFERENCES fact_claim (claim_id),
    patient_key                  VARCHAR(20) NOT NULL
        REFERENCES dim_patient (patient_key),
    event_sequence               INTEGER NOT NULL,
    transaction_type             VARCHAR(50) NOT NULL,
    edi_transaction_type         VARCHAR(10) NOT NULL,
    event_timestamp              TIMESTAMP NOT NULL,
    sender_organization_id       VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    receiver_organization_id     VARCHAR(20) NOT NULL
        REFERENCES dim_organization (organization_id),
    intermediary_organization_id VARCHAR(20)
        REFERENCES dim_organization (organization_id),
    parent_transaction_id        VARCHAR(30)
        REFERENCES fact_claim_transaction (transaction_id),
    revision_number              INTEGER NOT NULL,
    outcome                      VARCHAR(40) NOT NULL,
    response_code                VARCHAR(20),
    response_time_hours          NUMERIC(10, 2),
    claim_status_category_code   VARCHAR(5),
    claim_status_code            VARCHAR(5),
    entity_identifier_code       VARCHAR(3),
    claim_payment_status_code    VARCHAR(2),
    claim_adjustment_group_code  VARCHAR(2),
    claim_adjustment_reason_code VARCHAR(5),
    remittance_advice_remark_code VARCHAR(5),
    adjustment_amount             NUMERIC(14, 2),
    UNIQUE (claim_id, event_sequence),
    -- INTERNAL marks clearinghouse edit holds and releases, which are not
    -- X12 transactions.
    CHECK (edi_transaction_type IN (
        '270', '271', '837D', '999', '277CA', '275', '276', '277', '835',
        'INTERNAL'
    )),
    CHECK (
        claim_adjustment_group_code IS NULL
        OR claim_adjustment_group_code IN ('CO', 'OA', 'PI', 'PR')
    ),
    CHECK (
        claim_payment_status_code IS NULL
        OR claim_payment_status_code IN ('1', '2', '3', '4', '19', '20', '21',
                                         '22', '23', '25')
    ),
    CHECK (
        claim_adjustment_reason_code IS NULL
        OR claim_adjustment_reason_code IN (
            '16', '18', '27', '29', '50', '96', '97', '119', '149', '151', '197',
            '252', '254', '289', '299'
        )
    ),
    CHECK (
        (claim_adjustment_reason_code = '16'
            AND remittance_advice_remark_code = 'N39')
        OR
        (claim_adjustment_reason_code = '96'
            AND remittance_advice_remark_code = 'N130')
        OR
        (claim_adjustment_reason_code = '252'
            AND remittance_advice_remark_code IN ('N40', 'N401', 'N850'))
        OR
        (claim_adjustment_reason_code NOT IN ('16', '96', '252')
            AND remittance_advice_remark_code IS NULL)
        OR claim_adjustment_reason_code IS NULL
    ),
    CHECK (
        edi_transaction_type IN ('277', '277CA')
        OR (
            claim_status_category_code IS NULL
            AND claim_status_code IS NULL
            AND entity_identifier_code IS NULL
        )
    ),
    CHECK (
        edi_transaction_type = '835'
        OR (
            claim_payment_status_code IS NULL
            AND claim_adjustment_group_code IS NULL
            AND claim_adjustment_reason_code IS NULL
            AND remittance_advice_remark_code IS NULL
            AND adjustment_amount IS NULL
        )
    ),
    CHECK (
        edi_transaction_type <> '277CA'
        OR (
            outcome = 'accepted'
            AND claim_status_category_code = 'A2'
            AND claim_status_code = '20'
            AND entity_identifier_code IS NULL
        )
        OR (
            outcome = 'rejected'
            AND claim_status_category_code IN ('A6', 'A7')
            AND claim_status_code IN ('33', '116', '145', '562', '737')
        )
    ),
    CHECK (
        edi_transaction_type <> '277'
        OR (
            claim_status_category_code = 'P1'
            AND claim_status_code = '20'
        )
    ),
    CHECK (
        edi_transaction_type <> '835'
        OR (
            outcome IN ('paid', 'partially_paid')
            AND claim_payment_status_code = '1'
            AND claim_adjustment_group_code IS NULL
            AND claim_adjustment_reason_code IS NULL
            AND remittance_advice_remark_code IS NULL
            AND adjustment_amount IS NULL
        )
        OR (
            outcome = 'denied'
            AND claim_payment_status_code = '4'
            AND claim_adjustment_group_code IS NOT NULL
            AND claim_adjustment_reason_code IS NOT NULL
            AND adjustment_amount IS NOT NULL
        )
    ),
    CHECK (adjustment_amount IS NULL OR adjustment_amount >= 0),
    CHECK (event_sequence >= 1),
    CHECK (revision_number >= 0)
);

CREATE INDEX ix_practice_natural_key
    ON dim_practice (practice_id, effective_date, end_date);
CREATE INDEX ix_affiliation_practice_dates
    ON dim_practitioner_affiliation (practice_id, effective_date, end_date);
CREATE INDEX ix_affiliation_practitioner_dates
    ON dim_practitioner_affiliation (
        practitioner_key, effective_date, end_date
    );
CREATE INDEX ix_claim_payer_status
    ON fact_claim (payer_organization_id, claim_status);
CREATE INDEX ix_claim_payer_submission_date
    ON fact_claim (payer_submission_date);
CREATE INDEX ix_claim_submitter_service_date
    ON fact_claim (submitting_organization_id, service_date);
CREATE INDEX ix_claim_practitioner_service_date
    ON fact_claim (performing_practitioner_key, service_date);
CREATE INDEX ix_transaction_claim_sequence
    ON fact_claim_transaction (claim_id, event_sequence);
CREATE INDEX ix_transaction_type_timestamp
    ON fact_claim_transaction (edi_transaction_type, event_timestamp);
