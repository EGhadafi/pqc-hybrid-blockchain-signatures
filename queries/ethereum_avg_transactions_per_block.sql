WITH per_block AS (
    SELECT block_number, count(*) AS transactions_in_block
    FROM ethereum.transactions
    WHERE block_time >= TIMESTAMP '2026-05-23 00:00:00'
      AND block_time < TIMESTAMP '2026-08-21 00:00:00'
    GROUP BY block_number
)
SELECT avg(transactions_in_block) AS avg_tx_per_block
FROM per_block;
