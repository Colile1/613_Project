-- ============================================================
-- Azure Stream Analytics Query
-- Job: fraud-pipeline-asa
-- Input:  EventHubInput  (Azure Event Hubs — transactions hub)
-- Inputs: CardMetadata   (Azure Blob Storage — reference data)
-- Outputs:
--   CosmosCardWindows, CosmosCategoryTrends, CosmosTransactions
--                     → Cosmos DB container: aggregates
--   CosmosVelocityAlerts, CosmosSlowVelocityAlerts, CosmosAmountAlerts
--                     → Cosmos DB container: fraud_alerts
--   CosmosDeadLetter  → Cosmos DB container: dead_letter
--   (Stream Analytics allows one SELECT per output name, so each query has its own)
--
-- Time handling:
--   TIMESTAMP BY event_time  — use event time for all windows (steps that read
--                              Payments inherit it)
--   Late arrival tolerance:  2 minutes  (ASA job config)
--   Out-of-order tolerance:  30 seconds (ASA job config)
-- ============================================================


-- ── 0. SHARED STEPS: Payments and CategoryAvg ────────────────────────────────
-- Stream Analytics requires every WITH step before the first SELECT ... INTO.
--
-- Payments: valid events with re-sends removed. Queries 2 to 7 all read it, so
-- a payment that a client sends twice is counted once everywhere. LAG looks back
-- 10 minutes for the same transaction_id; events with the same event_time are
-- processed in arrival order, so the first copy is the one that stays.
--
-- CategoryAvg (used by query 5): one row per merchant category per minute,
-- AVG(amount) over the last 10 minutes.

WITH Payments AS (
    SELECT
        transaction_id,
        card_id,
        merchant_id,
        merchant_category,
        amount,
        currency,
        event_time,
        ingestion_time,
        is_duplicate,
        sequence_number,
        System.Timestamp()          AS payment_time,
        EventEnqueuedUtcTime,
        EventProcessedUtcTime
    FROM EventHubInput TIMESTAMP BY event_time
    WHERE
        transaction_id IS NOT NULL
        AND card_id IS NOT NULL
        AND merchant_category IS NOT NULL
        AND amount > 0
        AND LAG(transaction_id) OVER (PARTITION BY transaction_id LIMIT DURATION(minute, 10)) IS NULL
),
CategoryAvg AS (
    SELECT
        merchant_category,
        AVG(amount)                 AS category_avg,
        COUNT(*)                    AS category_count,
        System.Timestamp()          AS window_end
    FROM Payments
    GROUP BY merchant_category, HoppingWindow(minute, 10, 1)
)


-- ── 1. DEAD-LETTER: Malformed / invalid events ────────────────────────────
-- Route these FIRST so downstream queries never see bad data.
-- Conditions: missing primary keys, non-positive amount, missing category.

SELECT
    transaction_id,
    card_id,
    merchant_id,
    merchant_category,
    amount,
    event_time,
    System.Timestamp()          AS ingestion_time,
    'MALFORMED'                 AS dead_letter_reason,
    CASE
        WHEN transaction_id IS NULL THEN 'missing transaction_id'
        WHEN card_id IS NULL        THEN 'missing card_id'
        WHEN amount IS NULL OR amount <= 0 THEN 'non-positive amount'
        WHEN merchant_category IS NULL THEN 'missing merchant_category'
        ELSE 'unknown'
    END                         AS dead_letter_detail,
    SUBSTRING(CAST(System.Timestamp() AS nvarchar(max)), 1, 10) AS ingestion_date
INTO CosmosDeadLetter
FROM EventHubInput TIMESTAMP BY event_time
WHERE
    transaction_id IS NULL
    OR card_id IS NULL
    OR amount IS NULL
    OR amount <= 0
    OR merchant_category IS NULL;


-- ── 2. TUMBLING WINDOW: Per-card 1-minute aggregates ─────────────────────
-- Provides per-card throughput and spend metrics to Power BI.
-- Tumbling windows are non-overlapping; each event belongs to exactly one bucket.

SELECT
    card_id,
    COUNT(*)                    AS tx_count,
    SUM(amount)                 AS total_amount_zar,
    AVG(amount)                 AS avg_amount_zar,
    MAX(amount)                 AS max_amount_zar,
    MIN(amount)                 AS min_amount_zar,
    COUNT(DISTINCT merchant_id) AS distinct_merchants,
    System.Timestamp()          AS window_end,
    DATEADD(minute, -1, System.Timestamp()) AS window_start
INTO CosmosCardWindows
FROM Payments
GROUP BY card_id, TumblingWindow(minute, 1);


-- ── 3. HOPPING WINDOW: Per-category 5-minute throughput (1-min hop) ─────────
-- Overlapping window; useful for smoothed trend lines in Power BI.

SELECT
    merchant_category,
    COUNT(*)                    AS tx_count,
    SUM(amount)                 AS total_amount_zar,
    AVG(amount)                 AS avg_amount_zar,
    System.Timestamp()          AS window_end
INTO CosmosCategoryTrends
FROM Payments
GROUP BY merchant_category, HoppingWindow(minute, 5, 1);


-- ── 4. VELOCITY FRAUD ALERT: >5 transactions in 5 minutes per card ────────
-- A sliding window is evaluated when a payment enters it and again when one
-- leaves. The last condition keeps only the first kind, so alerts stop when the
-- payments stop.

SELECT
    velocity.card_id,
    velocity.velocity_count,
    velocity.total_amount_zar,
    velocity.detected_at,
    'VELOCITY' AS alert_type,
    'High transaction frequency detected' AS alert_description
INTO CosmosVelocityAlerts
FROM (
    SELECT
        card_id,
        COUNT(*)                AS velocity_count,
        SUM(amount)             AS total_amount_zar,
        MAX(payment_time)       AS last_payment,
        System.Timestamp()      AS detected_at
    FROM Payments
    GROUP BY card_id, SlidingWindow(minute, 5)
    HAVING COUNT(*) > 5
) velocity
WHERE velocity.last_payment = velocity.detected_at;


-- ── 5. AMOUNT ANOMALY ALERT: Transaction > 3× its category's 10-min average ─
-- Baseline = AVG(amount) of every valid payment in the SAME MERCHANT CATEGORY
-- (all cards) over 10 minutes. With 5 000 cards a card rarely has other
-- payments in 10 minutes, so a per-card average mostly compared a payment with
-- itself (docs/decisions/velocity_rule.md, section 6).
-- Pre-aggregated: CategoryAvg emits one row per category per minute
-- (10-minute hopping window, 1-minute hop), and each payment joins only the
-- window that ended in the minute before it (DATEDIFF 0-59 s = exactly one
-- row). A rolling self-join compared each payment with ~880 others; this
-- compares it with one, so query 5 no longer competes with the other queries for SUs.
-- CategoryAvg is defined at the top of the file (step 0): ASA requires WITH first.

SELECT
    curr.card_id,
    curr.transaction_id,
    curr.amount,
    curr.merchant_id,
    curr.merchant_category,
    a.category_avg                          AS rolling_avg,
    curr.amount / a.category_avg            AS amount_ratio,
    a.category_count                        AS baseline_count,
    a.window_end                            AS baseline_window_end,
    System.Timestamp()                      AS detected_at,
    'HIGH_AMOUNT'                           AS alert_type,
    'Transaction amount exceeds 3x its category 10-min average' AS alert_description
INTO CosmosAmountAlerts
FROM Payments curr
JOIN CategoryAvg a
    ON curr.merchant_category = a.merchant_category
    AND DATEDIFF(second, a, curr) BETWEEN 0 AND 59
WHERE curr.amount > 3 * a.category_avg;


-- ── 6. REFERENCE JOIN: Enrich transactions with card metadata ─────────────
-- Joins streaming events with static reference data from Blob Storage.
-- CardMetadata input is configured as a reference input (snapshot, auto-refresh).
-- Enriched output written to aggregates container with customer_tier and credit_limit.

SELECT
    e.transaction_id,
    e.card_id,
    e.merchant_id,
    e.merchant_category,
    e.amount,
    e.currency,
    e.event_time,
    e.ingestion_time,
    e.EventEnqueuedUtcTime      AS enqueued_time,
    e.EventProcessedUtcTime     AS processed_time,
    e.is_duplicate,
    e.sequence_number,
    r.customer_tier,
    r.credit_limit_zar,
    r.customer_name,
    CASE
        WHEN e.amount > r.credit_limit_zar * 0.8 THEN 'NEAR_LIMIT'
        ELSE 'NORMAL'
    END                         AS credit_flag
INTO CosmosTransactions
FROM Payments e
JOIN CardMetadata r
    ON e.card_id = r.card_id;


-- ── 7. SLOW VELOCITY FRAUD ALERT: >6 transactions in 10 minutes per card ───
-- Catches card testing that is spread out to stay under query 4, for example
-- one payment a minute. The threshold comes from the study in
-- docs/decisions/slow_velocity_rule.md: false alerts stay below 1% of payments.

SELECT
    velocity.card_id,
    velocity.velocity_count,
    velocity.total_amount_zar,
    velocity.detected_at,
    'SLOW_VELOCITY' AS alert_type,
    'Many transactions spread over a longer time' AS alert_description
INTO CosmosSlowVelocityAlerts
FROM (
    SELECT
        card_id,
        COUNT(*)                AS velocity_count,
        SUM(amount)             AS total_amount_zar,
        MAX(payment_time)       AS last_payment,
        System.Timestamp()      AS detected_at
    FROM Payments
    GROUP BY card_id, SlidingWindow(minute, 10)
    HAVING COUNT(*) > 6
) velocity
WHERE velocity.last_payment = velocity.detected_at;
