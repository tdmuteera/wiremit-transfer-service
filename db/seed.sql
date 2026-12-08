-- Load sample data in one transaction so a failed seed leaves no partial rows.
BEGIN;

-- Insert four fictional Zimbabwean customers in a fixed order.
-- On a fresh database this yields customer ids 1..4; customer 4 has no transfers (for query c).
-- Customer 1 owns recipients 1 and 2 so README examples and CI smoke tests can use those ids.
INSERT INTO customers (full_name, email)
VALUES
    ('Tafadzwa Moyo', 'tafadzwa.moyo@example.com'),  -- customer 1: active sender with two recipients
    ('Rumbidzai Ncube', 'rumbidzai.ncube@example.com'),  -- customer 2: active sender
    ('Farai Dube', 'farai.dube@example.com'),  -- customer 3: active sender
    ('Nyasha Chikore', 'nyasha.chikore@example.com');  -- customer 4: never sends (query c)

-- Five recipients across the three active customers (customer 1 has two).
INSERT INTO recipients (customer_id, full_name, phone_number, country_code)
VALUES
    (
        (SELECT id FROM customers WHERE email = 'tafadzwa.moyo@example.com'),  -- lookup owner by email, not a hard-coded id
        'Blessing Sibanda',  -- recipient name
        '+263771000001',  -- fictional mobile
        'ZW'  -- Zimbabwe
    ),
    (
        (SELECT id FROM customers WHERE email = 'tafadzwa.moyo@example.com'),  -- second recipient for customer 1
        'Chiedza Mpofu',
        '+263771000002',
        'ZW'
    ),
    (
        (SELECT id FROM customers WHERE email = 'rumbidzai.ncube@example.com'),  -- customer 2's recipient
        'Tendai Gumbo',
        '+263772000001',
        'ZW'
    ),
    (
        (SELECT id FROM customers WHERE email = 'rumbidzai.ncube@example.com'),  -- customer 2's second recipient
        'Precious Mhlanga',
        '+263772000002',
        'ZW'
    ),
    (
        (SELECT id FROM customers WHERE email = 'farai.dube@example.com'),  -- customer 3's recipient
        'Tatenda Ndlovu',
        '+263773000001',
        'ZW'
    );

-- Build transfer rows from a VALUES list so each amount is written once, then fee/total are derived.
-- Dates are relative to now() so seed data never goes stale across months.
WITH planned (
    customer_email,  -- resolve customer id via email
    recipient_name,  -- resolve recipient id via name + owner
    amount,  -- principal USD
    status,  -- one of the four allowed statuses
    created_at  -- relative timestamp
) AS (
    VALUES
        -- Old PENDING (3 hours): must appear in query (a).
        (
            'tafadzwa.moyo@example.com',
            'Blessing Sibanda',
            100.00::numeric,
            'PENDING',
            now() - interval '3 hours'
        ),
        -- Older PENDING (26 hours): also in query (a), proves ordering oldest-first.
        (
            'tafadzwa.moyo@example.com',
            'Chiedza Mpofu',
            50.00::numeric,
            'PENDING',
            now() - interval '26 hours'
        ),
        -- Fresh PENDING (10 minutes): must NOT appear in query (a).
        (
            'rumbidzai.ncube@example.com',
            'Tendai Gumbo',
            66.67::numeric,
            'PENDING',
            now() - interval '10 minutes'
        ),
        -- This-month PAID: counted in query (b); GREATEST keeps the stamp inside the Harare month even on day 1.
        (
            'tafadzwa.moyo@example.com',
            'Blessing Sibanda',
            250.00::numeric,
            'PAID',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '5 hours'
            )
        ),
        -- This-month PAID near the half-up boundary (101.50 → fee 3.05).
        (
            'farai.dube@example.com',
            'Tatenda Ndlovu',
            101.50::numeric,
            'PAID',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '8 hours'
            )
        ),
        -- This-month PAID at the upper amount edge.
        (
            'rumbidzai.ncube@example.com',
            'Precious Mhlanga',
            1000.00::numeric,
            'PAID',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '12 hours'
            )
        ),
        -- This-month FAILED: present for status mix but excluded from query (b) totals.
        (
            'tafadzwa.moyo@example.com',
            'Chiedza Mpofu',
            75.00::numeric,
            'FAILED',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '6 hours'
            )
        ),
        -- This-month CANCELLED: also excluded from query (b).
        (
            'farai.dube@example.com',
            'Tatenda Ndlovu',
            40.00::numeric,
            'CANCELLED',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '4 hours'
            )
        ),
        -- Last-month PAID: proves query (b) filters by Harare calendar month.
        (
            'rumbidzai.ncube@example.com',
            'Tendai Gumbo',
            200.00::numeric,
            'PAID',
            (date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare') - interval '3 days'
        ),
        -- Last-month PENDING: also outside this month for query (b); still old enough for query (a).
        (
            'farai.dube@example.com',
            'Tatenda Ndlovu',
            10.00::numeric,
            'PENDING',
            (date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare') - interval '3 days'
        ),
        -- Extra this-month PAID for customer 2 so monthly totals have more than one row to order.
        (
            'rumbidzai.ncube@example.com',
            'Precious Mhlanga',
            500.00::numeric,
            'PAID',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '9 hours'
            )
        ),
        -- Extra this-month PENDING (2 hours) for customer 3: in query (a) and (b).
        (
            'farai.dube@example.com',
            'Tatenda Ndlovu',
            80.00::numeric,
            'PENDING',
            GREATEST(
                date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare',
                now() - interval '2 hours'
            )
        )
),
-- Resolve foreign keys and compute fee/total with the same half-up rule PostgreSQL uses for NUMERIC.
priced AS (
    SELECT
        c.id AS customer_id,  -- owning customer
        r.id AS recipient_id,  -- payee that belongs to that customer
        p.amount,  -- principal
        -- 3% then ROUND half away from zero on NUMERIC, then apply the USD 2.00 floor.
        GREATEST(2.00, ROUND(p.amount * 0.03, 2)) AS fee,
        p.status,  -- lifecycle status
        p.created_at  -- relative created time
    FROM planned p
    JOIN customers c ON c.email = p.customer_email
    JOIN recipients r ON r.full_name = p.recipient_name AND r.customer_id = c.id
)
INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at, updated_at)
SELECT
    customer_id,  -- sender
    recipient_id,  -- payee
    amount,  -- principal
    fee,  -- computed fee
    amount + fee,  -- total the customer pays
    status,  -- status mix for demos and query tests
    created_at,  -- relative timestamp
    created_at  -- updated_at starts equal to created_at for seed rows
FROM priced;

-- Finish the seed transaction.
COMMIT;
