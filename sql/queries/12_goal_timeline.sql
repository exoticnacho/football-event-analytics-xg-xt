-- Pertanyaan: kapan gol paling sering tercipta?
-- Bucket 15 menit. Menit 90+ digabung ke bucket terakhir per babak agar
-- injury time tidak memecah sampel menjadi terlalu kecil.

WITH goals AS (
    SELECT
        m.competition_id,
        s.minute,
        CASE
            WHEN s.minute < 15 THEN '00-14'
            WHEN s.minute < 30 THEN '15-29'
            WHEN s.minute < 45 THEN '30-44'
            WHEN s.minute < 60 THEN '45-59'
            WHEN s.minute < 75 THEN '60-74'
            WHEN s.minute < 90 THEN '75-89'
            ELSE '90+'
        END AS bucket
    FROM shots s
    JOIN matches m ON m.match_id = s.match_id
    WHERE s.outcome = 'Goal'
      AND COALESCE(s.period, 1) <= 4
)
SELECT
    bucket,
    COUNT(*)                                        AS goals,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM goals
GROUP BY bucket
ORDER BY MIN(minute);
