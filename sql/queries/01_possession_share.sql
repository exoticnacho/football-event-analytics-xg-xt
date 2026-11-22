-- Pertanyaan: tim mana yang paling menguasai bola di La Liga 2020/2021?
-- Bola dikuasai didekati lewat pangsa umpan (bukan pangsa waktu), karena
-- event data tidak memberi durasi possession secara langsung.

WITH passes_per_team AS (
    SELECT
        p.match_id,
        p.team_id,
        COUNT(*) AS passes
    FROM passes p
    GROUP BY p.match_id, p.team_id
),
share AS (
    SELECT
        ppt.match_id,
        ppt.team_id,
        ppt.passes,
        100.0 * ppt.passes
            / SUM(ppt.passes) OVER (PARTITION BY ppt.match_id) AS share_pct
    FROM passes_per_team ppt
)
SELECT
    t.team_name,
    COUNT(*)                                AS matches,
    ROUND(AVG(s.share_pct)::numeric, 1)     AS avg_pass_share_pct,
    ROUND(AVG(s.passes)::numeric, 0)        AS avg_passes_per_match
FROM share s
JOIN teams t ON t.team_id = s.team_id
GROUP BY t.team_name
HAVING COUNT(*) >= 3
ORDER BY avg_pass_share_pct DESC;
