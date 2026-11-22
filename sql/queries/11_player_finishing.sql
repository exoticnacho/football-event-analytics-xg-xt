-- Pertanyaan: siapa yang mencetak lebih banyak / lebih sedikit dari xG-nya?
-- Selisih gol - xG positif berarti penyelesaian akhir di atas ekspektasi.
-- Minimum 15 tembakan supaya tidak didominasi sampel kecil.

SELECT
    pl.player_name,
    t.team_name,
    COUNT(*)                                        AS shots,
    COUNT(*) FILTER (WHERE s.outcome = 'Goal')      AS goals,
    ROUND(SUM(s.statsbomb_xg)::numeric, 2)          AS total_xg,
    ROUND(
        (COUNT(*) FILTER (WHERE s.outcome = 'Goal') - SUM(s.statsbomb_xg))::numeric,
        2
    )                                               AS goals_minus_xg,
    ROUND(
        (SUM(s.statsbomb_xg) / NULLIF(COUNT(*), 0))::numeric,
        3
    )                                               AS avg_xg_per_shot
FROM shots s
JOIN players pl ON pl.player_id = s.player_id
JOIN teams t    ON t.team_id = s.team_id
WHERE COALESCE(s.period, 1) <= 4
GROUP BY pl.player_name, t.team_name
HAVING COUNT(*) >= 15
ORDER BY goals_minus_xg DESC;
