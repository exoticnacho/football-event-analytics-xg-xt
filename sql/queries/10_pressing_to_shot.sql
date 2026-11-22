-- Pertanyaan: berapa sering tekanan tinggi di area lawan berujung tembakan?
-- Satu possession dihitung "menekan" jika ada Pressure/Tackle/Interception
-- di sepertiga akhir lawan (x >= 80), lalu possession yang sama menghasilkan
-- minimal satu tembakan. Hasil = persentase possession menekan yang berujung
-- tembakan, per tim.

WITH pressing_possessions AS (
    SELECT DISTINCT
        e.match_id,
        e.team_id,
        e.possession
    FROM events e
    WHERE e.event_type IN ('Pressure', 'Tackle', 'Interception')
      AND e.location_x >= 80
),
shot_possessions AS (
    SELECT DISTINCT
        e.match_id,
        e.team_id,
        e.possession
    FROM events e
    WHERE e.event_type = 'Shot'
)
SELECT
    t.team_name,
    COUNT(*)                                                    AS pressing_possessions,
    COUNT(sp.possession)                                        AS with_shot,
    ROUND(
        100.0 * COUNT(sp.possession) / COUNT(*),
        1
    )                                                           AS shot_rate_pct
FROM pressing_possessions pp
JOIN teams t ON t.team_id = pp.team_id
LEFT JOIN shot_possessions sp
       ON sp.match_id = pp.match_id
      AND sp.team_id = pp.team_id
      AND sp.possession = pp.possession
GROUP BY t.team_name
HAVING COUNT(*) >= 50
ORDER BY shot_rate_pct DESC;
