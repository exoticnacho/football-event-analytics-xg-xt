-- Pertanyaan: tim mana yang paling sering memainkan umpan progresif per 90 menit?
-- Umpan progresif = bola bergerak >= 10 yard ke arah gawang lawan.
-- Menit tim diambil dari menit terakhir event tim tersebut, bukan asumsi 90,
-- supaya laga perpanjangan waktu tidak menggelembungkan angka.

WITH team_minutes AS (
    SELECT
        e.match_id,
        e.team_id,
        MAX(e.minute) AS minutes
    FROM events e
    WHERE e.team_id IS NOT NULL
    GROUP BY e.match_id, e.team_id
),
progressive AS (
    SELECT
        p.match_id,
        p.team_id,
        COUNT(*) AS progressive_passes
    FROM passes p
    WHERE p.end_location_x IS NOT NULL
      AND p.location_x IS NOT NULL
      AND p.end_location_x - p.location_x >= 10
    GROUP BY p.match_id, p.team_id
)
SELECT
    t.team_name,
    COUNT(*)                                                          AS matches,
    ROUND(AVG(pr.progressive_passes)::numeric, 1)                     AS progressive_per_match,
    ROUND(AVG(pr.progressive_passes * 90.0 / tm.minutes)::numeric, 1) AS progressive_per_90
FROM progressive pr
JOIN team_minutes tm
  ON tm.match_id = pr.match_id
 AND tm.team_id = pr.team_id
JOIN teams t ON t.team_id = pr.team_id
GROUP BY t.team_name
HAVING COUNT(*) >= 3
ORDER BY progressive_per_90 DESC;
