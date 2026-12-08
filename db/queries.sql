-- name: pending_older_than_1_hour
-- Query (a): PENDING transfers created more than one hour ago.
-- Joins customer and recipient names for the presentation demo.
-- Uses the partial index on (created_at) WHERE status = 'PENDING'.
-- Age is shown as now() - created_at; oldest rows first.
SELECT
    t.id,  -- transfer id
    c.full_name AS customer_name,  -- sender name
    r.full_name AS recipient_name,  -- payee name
    t.amount,  -- principal
    t.fee,  -- fee charged
    t.total,  -- amount + fee
    t.created_at,  -- when the transfer was created
    now() - t.created_at AS age  -- how long it has been waiting
FROM transfers t
JOIN customers c ON c.id = t.customer_id  -- attach sender
JOIN recipients r ON r.id = t.recipient_id  -- attach payee
WHERE t.status = 'PENDING'  -- only waiting transfers
  AND t.created_at < now() - interval '1 hour'  -- older than one hour
ORDER BY t.created_at ASC;  -- oldest first so ops can work the backlog

-- name: monthly_totals_per_customer
-- Query (b): totals for the current Africa/Harare calendar month.
-- Assumption: count PENDING and PAID only (money committed or moved); exclude FAILED and CANCELLED.
-- Half-open range [month_start, next_month) avoids BETWEEN edge ambiguity.
WITH month_bounds AS (
    SELECT
        -- Start of the current Harare calendar month as a TIMESTAMPTZ.
        date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare' AS month_start
)
SELECT
    c.id AS customer_id,  -- customer key
    c.full_name AS customer_name,  -- display name
    count(*) AS transfer_count,  -- how many counted transfers this month
    sum(t.amount) AS total_amount,  -- sum of principals
    sum(t.fee) AS total_fees  -- sum of fees
FROM transfers t
JOIN customers c ON c.id = t.customer_id
CROSS JOIN month_bounds m  -- single month_start for every row
WHERE t.created_at >= m.month_start  -- on or after month start
  AND t.created_at < m.month_start + interval '1 month'  -- before next month (half-open)
  AND t.status IN ('PENDING', 'PAID')  -- money that counts toward activity
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC, c.full_name ASC;  -- highest senders first; name breaks ties

-- name: customers_without_transfers
-- Query (c): customers who have never sent a transfer.
-- NOT EXISTS is used instead of NOT IN because it stays correct if NULLs appear
-- and it can stop at the first matching transfer row.
SELECT
    c.id,  -- customer key
    c.full_name,  -- display name
    c.email,  -- contact email
    c.created_at  -- when they registered
FROM customers c
WHERE NOT EXISTS (
    SELECT 1  -- existence probe only; no columns needed
    FROM transfers t
    WHERE t.customer_id = c.id  -- any transfer by this customer
)
ORDER BY c.full_name ASC;  -- stable alphabetical order for demos
