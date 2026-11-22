-- Pertanyaan: tim mana yang paling agresif menekan (PPDA terendah)?
--
-- PPDA = jumlah umpan lawan yang dibiarkan di 60% area pertahanan kita,
--        dibagi jumlah aksi bertahan kita di area yang sama.
-- Semakin kecil PPDA, semakin agresif tekanan.
--
-- Aksi bertahan sengaja TIDAK memakai event "Pressure": StatsBomb mencatat
-- pressure hampir setiap detik, sehingga penyebutnya membengkak dan PPDA
-- tidak bisa dibandingkan dengan literatur. Yang dipakai: tekel, intersepsi,
-- dan pelanggaran.
--
-- Arah koordinat StatsBomb selalu dari sudut pandang tim yang menguasai bola
-- (menyerang ke x=120). Jadi 60% area pertahanan kita (x < 72 pada arah kita)
-- adalah x > 48 pada arah lawan.

WITH opponent_passes AS (
    SELECT
        p.match_id,
        p.team_id                                   AS pressing_team_id,
        COUNT(*)                                    AS passes_allowed
    FROM passes p
    WHERE p.location_x > 48
    GROUP BY p.match_id, p.team_id
),
defensive_actions AS (
    SELECT
        e.match_id,
        e.team_id                                   AS pressing_team_id,
        COUNT(*)                                    AS actions
    FROM events e
    WHERE e.event_type IN ('Tackle', 'Interception', 'Foul Committed')
      AND e.location_x < 72
    GROUP BY e.match_id, e.team_id
)
SELECT
    t.team_name,
    COUNT(*)                                                          AS matches,
    ROUND(AVG(op.passes_allowed)::numeric, 0)                          AS passes_allowed_per_match,
    ROUND(AVG(da.actions)::numeric, 1)                                 AS defensive_actions_per_match,
    ROUND(
        (SUM(op.passes_allowed)::numeric / NULLIF(SUM(da.actions), 0)),
        2
    )                                                                  AS ppda
FROM opponent_passes op
JOIN defensive_actions da
  ON da.match_id = op.match_id
 AND da.pressing_team_id = op.pressing_team_id
JOIN teams t ON t.team_id = op.pressing_team_id
GROUP BY t.team_name
HAVING COUNT(*) >= 3
ORDER BY ppda ASC;
