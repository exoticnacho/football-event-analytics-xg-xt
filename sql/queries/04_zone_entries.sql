-- Pertanyaan: tim mana yang paling sering masuk sepertiga akhir?
-- Zona masuk dihitung dari umpan ATAU carry yang melewati garis x = 80.
-- Carry disimpan di kolom JSONB `raw`, karena tabel `events` hanya
-- menormalkan end_location untuk umpan.

WITH entries AS (
    SELECT
        p.match_id,
        p.team_id,
        COUNT(*) FILTER (
            WHERE p.event_type = 'Pass'
              AND p.location_x < 80 AND p.end_location_x >= 80
        ) AS pass_entries,
        COUNT(*) FILTER (
            WHERE p.event_type = 'Carry'
              AND COALESCE((p.raw #>> '{carry,end_location,0}')::float, p.location_x) >= 80
              AND p.location_x < 80
        ) AS carry_entries
    FROM events p
    WHERE p.team_id IS NOT NULL
      AND (p.event_type = 'Pass' OR p.event_type = 'Carry')
    GROUP BY p.match_id, p.team_id
)
SELECT
    t.team_name,
    COUNT(*)                                                    AS matches,
    ROUND(AVG(e.pass_entries)::numeric, 1)                      AS pass_entries_per_match,
    ROUND(AVG(e.carry_entries)::numeric, 1)                     AS carry_entries_per_match,
    ROUND(AVG(e.pass_entries + e.carry_entries)::numeric, 1)    AS total_entries_per_match
FROM entries e
JOIN teams t ON t.team_id = e.team_id
GROUP BY t.team_name
HAVING COUNT(*) >= 3
ORDER BY total_entries_per_match DESC;
