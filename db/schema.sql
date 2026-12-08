-- Apply the whole schema as one transaction so a half-created database never remains.
BEGIN;

-- People who send money through Wiremit.
CREATE TABLE customers (
    -- Stable surrogate key; GENERATED ALWAYS stops clients inserting their own ids.
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    -- Display name; empty or whitespace-only names are rejected by the check below.
    full_name TEXT NOT NULL,
    -- Login-style unique address; plain UNIQUE for now (case-insensitive uniqueness is a next step).
    email TEXT NOT NULL,
    -- When the customer row was created; TIMESTAMPTZ stores an absolute instant in UTC.
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Primary key on the identity column.
    CONSTRAINT customers_pkey PRIMARY KEY (id),
    -- Reject blank names after trimming so spaces alone cannot pass.
    CONSTRAINT customers_full_name_not_blank_check CHECK (btrim(full_name) <> ''),
    -- One account per email address in this first version.
    CONSTRAINT customers_email_key UNIQUE (email)
);

-- Saved payees; each recipient belongs to exactly one customer.
CREATE TABLE recipients (
    -- Surrogate key for the recipient.
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    -- Owning customer; financial rows use RESTRICT so deletes cannot silently orphan transfers.
    customer_id BIGINT NOT NULL,
    -- Name shown on transfer receipts.
    full_name TEXT NOT NULL,
    -- Optional mobile number in E.164-style text (fictional +263... in seed data).
    phone_number TEXT NULL,
    -- ISO 3166-1 alpha-2 country; default Zimbabwe for this practical.
    country_code CHAR(2) NOT NULL DEFAULT 'ZW',
    -- When the recipient was saved.
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Primary key on the identity column.
    CONSTRAINT recipients_pkey PRIMARY KEY (id),
    -- Reject blank recipient names.
    CONSTRAINT recipients_full_name_not_blank_check CHECK (btrim(full_name) <> ''),
    -- Owner must exist; RESTRICT keeps financial history from vanishing with a customer delete.
    CONSTRAINT recipients_customer_id_fkey FOREIGN KEY (customer_id) REFERENCES customers (id) ON DELETE RESTRICT,
    -- Extra uniqueness so transfers can use a composite FK that ties recipient to the same customer.
    CONSTRAINT recipients_id_customer_id_key UNIQUE (id, customer_id)
);

-- Money movements from a customer to one of their recipients.
CREATE TABLE transfers (
    -- Surrogate key for the transfer.
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    -- Sending customer.
    customer_id BIGINT NOT NULL,
    -- Receiving payee; ownership is also enforced by the composite FK below.
    recipient_id BIGINT NOT NULL,
    -- Principal amount in USD; NUMERIC avoids float rounding for money.
    amount NUMERIC(12, 2) NOT NULL,
    -- Fee charged for the transfer; never below the USD 2.00 floor once calculated.
    fee NUMERIC(12, 2) NOT NULL,
    -- What the customer pays: amount plus fee, kept consistent by a CHECK.
    total NUMERIC(12, 2) NOT NULL,
    -- Currency code; this service is USD-only for now.
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    -- Lifecycle state; TEXT + CHECK is easier to evolve than a PostgreSQL ENUM.
    status TEXT NOT NULL DEFAULT 'PENDING',
    -- Optional client-supplied key so retries do not create duplicate transfers.
    idempotency_key TEXT NULL,
    -- When the transfer was created (UTC instant).
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Last status change time; starts equal to created_at on insert.
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Primary key on the identity column.
    CONSTRAINT transfers_pkey PRIMARY KEY (id),
    -- Only the four statuses allowed by the brief.
    CONSTRAINT transfers_status_check CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    -- Amount must sit inside the brief's inclusive USD 10 to 1000 window.
    CONSTRAINT transfers_amount_range_check CHECK (amount BETWEEN 10.00 AND 1000.00),
    -- Fee floor from the brief; calculated fees are always at least 2.00.
    CONSTRAINT transfers_fee_minimum_check CHECK (fee >= 2.00),
    -- total must always equal amount + fee so the row cannot drift.
    CONSTRAINT transfers_total_matches_check CHECK (total = amount + fee),
    -- Lock the service to USD for this practical.
    CONSTRAINT transfers_currency_usd_check CHECK (currency = 'USD'),
    -- Customer must exist; RESTRICT preserves history.
    CONSTRAINT transfers_customer_id_fkey FOREIGN KEY (customer_id) REFERENCES customers (id) ON DELETE RESTRICT,
    -- Composite FK: recipient_id must belong to the same customer_id (blocks cross-customer recipients).
    CONSTRAINT transfers_recipient_belongs_to_customer_fk FOREIGN KEY (recipient_id, customer_id) REFERENCES recipients (id, customer_id) ON DELETE RESTRICT,
    -- Same customer cannot reuse an idempotency key; NULL keys do not collide with each other.
    CONSTRAINT transfers_customer_id_idempotency_key_key UNIQUE (customer_id, idempotency_key)
);

-- Speeds GET /customers/{id}/transfers and monthly totals query (b) (customer + newest first).
CREATE INDEX transfers_customer_id_created_at_desc_idx ON transfers (customer_id, created_at DESC);

-- Speeds query (a): PENDING transfers older than one hour, scanned by created_at only.
CREATE INDEX transfers_pending_created_at_idx ON transfers (created_at) WHERE status = 'PENDING';

-- Document the customers table for anyone inspecting the live database with psql \d+.
COMMENT ON TABLE customers IS 'People who send USD transfers through Wiremit.';

-- Document the recipients table.
COMMENT ON TABLE recipients IS 'Saved payees; each row belongs to exactly one customer.';

-- Document the transfers table.
COMMENT ON TABLE transfers IS 'USD transfer requests with amount, fee, total and status.';

-- Document money columns so NUMERIC scale is obvious in the catalog.
COMMENT ON COLUMN transfers.amount IS 'Principal in USD, NUMERIC(12,2), between 10.00 and 1000.00.';

-- Document the fee column.
COMMENT ON COLUMN transfers.fee IS 'Fee in USD, at least 2.00 (3% with floor).';

-- Document the total column.
COMMENT ON COLUMN transfers.total IS 'amount + fee; enforced by transfers_total_matches_check.';

-- Finish the schema transaction.
COMMIT;
