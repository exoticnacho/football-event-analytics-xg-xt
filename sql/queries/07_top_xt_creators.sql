-- Pertanyaan: siapa pencipta peluang terbaik menurut xT, bukan menurut assist?
-- xT dihitung model grid 16x12 di src/models/xt.py; tabel pass_xt diisi model.
-- Nilai = total tambahan xT dari umpan sukses. Minimum 180 menit bermain,
-- memakai kolom lineups.minutes (bukan jumlah event, yang bias ke pemain aktif).

WITH player_minutes AS (
    SELECT
        player_id,
        SUM(minutes) AS minutes,
        COUNT(*)     AS matches
    FROM lineups
    WHERE minutes IS NOT NULL
    GROUP BY player_id
)
SELECT
    pl.player_name,
    t.team_name,
    pm.matches,
    pm.minutes,
    COUNT(*)                                                AS passes,
    ROUND(SUM(px.xt_gain)::numeric, 3)                      AS total_xt,
    ROUND(
        (SUM(px.xt_gain) * 90.0 / NULLIF(pm.minutes, 0))::numeric,
        3
    )                                                       AS xt_per_90,
    ROUND(AVG(px.xt_gain)::numeric, 4)                      AS xt_per_pass
FROM pass_xt px
JOIN players pl        ON pl.player_id = px.player_id
LEFT JOIN teams t      ON t.team_id = px.team_id
JOIN player_minutes pm ON pm.player_id = px.player_id
WHERE pm.minutes >= 180
GROUP BY pl.player_name, t.team_name, pm.minutes, pm.matches
ORDER BY xt_per_90 DESC
LIMIT 25;
