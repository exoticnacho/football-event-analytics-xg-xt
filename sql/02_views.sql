-- View untuk query analitik awal.
--
-- Catatan xG: adu penalti (period 5) BUKAN bagian dari xG pertandingan.
-- Tembakan period 5 dikeluarkan dari agregat, kalau tidak total xG membengkak
-- sekitar 0.784 per penalti adu penalti.

CREATE OR REPLACE VIEW v_match_summary AS
SELECT
    m.match_id,
    m.match_date,
    ht.team_name AS home_team,
    aw.team_name AS away_team,
    m.home_score,
    m.away_score,
    COUNT(s.event_uuid)                          AS shots,
    ROUND(SUM(s.statsbomb_xg)::numeric, 2)       AS total_xg
FROM matches m
JOIN teams ht ON ht.team_id = m.home_team_id
JOIN teams aw ON aw.team_id = m.away_team_id
LEFT JOIN shots s
       ON s.match_id = m.match_id
      AND COALESCE(s.period, 1) <= 4
GROUP BY m.match_id, m.match_date, ht.team_name, aw.team_name,
         m.home_score, m.away_score;

CREATE OR REPLACE VIEW v_event_types AS
SELECT match_id, event_type, COUNT(*) AS n
FROM events
GROUP BY match_id, event_type;
