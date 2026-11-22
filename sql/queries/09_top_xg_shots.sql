-- Pertanyaan: tembakan mana yang paling berharga di seluruh dataset?
-- xG di sini adalah xG StatsBomb (bukan model kita), dipakai sebagai pembanding
-- eksternal. Adu penalti (period 5) tidak diikutkan.

SELECT
    c.competition_name,
    c.season_name,
    m.match_date,
    pl.player_name,
    t.team_name,
    s.minute,
    ROUND(s.statsbomb_xg::numeric, 3)   AS statsbomb_xg,
    s.body_part,
    s.technique,
    s.outcome
FROM shots s
JOIN matches m      ON m.match_id = s.match_id
JOIN competitions c ON c.competition_id = m.competition_id
                   AND c.season_id = m.season_id
LEFT JOIN players pl ON pl.player_id = s.player_id
LEFT JOIN teams t    ON t.team_id = s.team_id
WHERE COALESCE(s.period, 1) <= 4
ORDER BY s.statsbomb_xg DESC
LIMIT 25;
