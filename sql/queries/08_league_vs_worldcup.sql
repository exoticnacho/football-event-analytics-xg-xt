-- Pertanyaan: seberapa berbeda La Liga 2020/2021 dan Piala Dunia 2022?
-- Semua angka per laga, supaya 380 laga liga tidak mendominasi 64 laga turnamen.
-- xG mengecualikan adu penalti (period 5).

WITH per_match AS (
    SELECT
        m.match_id,
        m.competition_id,
        m.season_id,
        COUNT(s.event_uuid)                                          AS shots,
        COUNT(s.event_uuid) FILTER (WHERE s.outcome = 'Goal')        AS goals,
        COALESCE(SUM(s.statsbomb_xg), 0)                             AS xg
    FROM matches m
    LEFT JOIN shots s
           ON s.match_id = m.match_id
          AND COALESCE(s.period, 1) <= 4
    GROUP BY m.match_id, m.competition_id, m.season_id
)
SELECT
    c.competition_name,
    c.season_name,
    COUNT(*)                                                  AS matches,
    ROUND(AVG(pm.goals)::numeric, 2)                          AS goals_per_match,
    ROUND(AVG(pm.shots)::numeric, 1)                          AS shots_per_match,
    ROUND(AVG(pm.xg)::numeric, 2)                             AS xg_per_match,
    ROUND(
        AVG(pm.goals::numeric / NULLIF(pm.shots, 0)),
        3
    )                                                         AS conversion_per_shot
FROM per_match pm
JOIN competitions c
  ON c.competition_id = pm.competition_id
 AND c.season_id = pm.season_id
GROUP BY c.competition_name, c.season_name
ORDER BY c.competition_name, c.season_name;
