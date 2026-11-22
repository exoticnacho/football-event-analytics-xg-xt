-- Pertanyaan: pasangan pemain mana yang paling sering terhubung?
-- Satu baris = satu laga terbaik untuk pasangan pengumpan -> penerima.
-- Hanya umpan sukses (outcome NULL) yang dihitung.

WITH edges AS (
    SELECT
        p.match_id,
        p.team_id,
        p.player_id                    AS passer_id,
        p.recipient_id                 AS receiver_id,
        COUNT(*)                       AS passes
    FROM passes p
    WHERE p.outcome IS NULL
      AND p.recipient_id IS NOT NULL
    GROUP BY p.match_id, p.team_id, p.player_id, p.recipient_id
),
ranked AS (
    SELECT
        e.*,
        ROW_NUMBER() OVER (
            PARTITION BY e.match_id, e.team_id
            ORDER BY e.passes DESC
        ) AS rn
    FROM edges e
)
SELECT
    r.match_id,
    t.team_name,
    passer.player_name               AS passer,
    receiver.player_name             AS receiver,
    r.passes
FROM ranked r
JOIN teams    t        ON t.team_id = r.team_id
JOIN players  passer   ON passer.player_id = r.passer_id
JOIN players  receiver ON receiver.player_id = r.receiver_id
WHERE r.rn <= 5
ORDER BY r.match_id, r.passes DESC;
