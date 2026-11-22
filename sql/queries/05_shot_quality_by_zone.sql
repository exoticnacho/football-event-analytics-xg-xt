-- Pertanyaan: zona mana yang benar-benar menghasilkan peluang berkualitas?
-- Zona 6 x 4 dari sudut pandang penyerang (x=120 adalah gawang lawan).
-- Konversi = gol / tembakan. xG rata-rata menunjukkan kualitas peluang,
-- bukan sekadar banyaknya tembakan.

WITH zoned AS (
    SELECT
        LEAST(width_bucket(s.location_x, 0, 120, 6), 6)                 AS x_zone,
        LEAST(width_bucket(s.location_y, 0, 80, 4), 4)                  AS y_zone,
        s.statsbomb_xg,
        s.outcome
    FROM shots s
    WHERE COALESCE(s.period, 1) <= 4
)
SELECT
    x_zone,
    y_zone,
    COUNT(*)                                                AS shots,
    COUNT(*) FILTER (WHERE outcome = 'Goal')                AS goals,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE outcome = 'Goal') / COUNT(*),
        1
    )                                                       AS conversion_pct,
    ROUND(AVG(statsbomb_xg)::numeric, 3)                    AS avg_statsbomb_xg,
    ROUND(SUM(statsbomb_xg)::numeric, 1)                    AS total_xg
FROM zoned
GROUP BY x_zone, y_zone
HAVING COUNT(*) >= 10
ORDER BY avg_statsbomb_xg DESC;
