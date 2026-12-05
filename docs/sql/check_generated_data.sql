-- 模擬資料的一致性檢查：每一列為一項業務規則，violations 應全部為 0。
-- 執行：docker compose exec -T db psql -U trees -d trees < docs/sql/check_generated_data.sql

SELECT rule, violations FROM (

-- ---------------------------------------------------------------- 角色
SELECT '審核者都是管理員' AS rule, count(*) AS violations
FROM (
    SELECT accepted_by AS uid FROM issue_ticket WHERE accepted_by IS NOT NULL
    UNION ALL SELECT assigned_by FROM assignment
    UNION ALL SELECT reviewed_by FROM maint_result WHERE reviewed_by IS NOT NULL
    UNION ALL SELECT reviewed_by FROM adoption_application WHERE reviewed_by IS NOT NULL
    UNION ALL SELECT reviewed_by FROM care_log WHERE reviewed_by IS NOT NULL
    UNION ALL SELECT recorded_by FROM violation
    UNION ALL SELECT suspended_by FROM suspension
    UNION ALL SELECT reviewed_by FROM wish_request WHERE reviewed_by IS NOT NULL
) r JOIN users u ON u.user_id = r.uid
WHERE u.role <> 'admin'

UNION ALL
SELECT '認養申請人與回報人都是一般使用者', count(*)
FROM (SELECT user_id FROM adoption_application UNION ALL
      SELECT reporter_id FROM issue_ticket WHERE reporter_id IS NOT NULL UNION ALL
      SELECT requester_id FROM wish_request) r
JOIN users u ON u.user_id = r.user_id WHERE u.role <> 'general'

-- ---------------------------------------------------------------- 案件
UNION ALL
SELECT '案件時間順序：提出 ≤ 受理 ≤ 結案', count(*) FROM issue_ticket
WHERE accepted_at < created_at OR resolved_at < accepted_at OR cancelled_at < created_at
   OR created_at > now() OR resolved_at > now()

UNION ALL
SELECT '只有受理的案件有分派，且分派在受理之後', count(*)
FROM assignment a JOIN issue_ticket t USING (ticket_id)
WHERE t.status NOT IN ('accepted', 'cancelled') OR a.assigned_at < t.accepted_at

UNION ALL
SELECT '處理人員為服務範圍涵蓋該樹的維護人員，或當時的認養人', count(*)
FROM assignment a
JOIN issue_ticket t USING (ticket_id)
JOIN trees tr ON tr.tree_id = t.tree_id
JOIN users u ON u.user_id = a.assignee_id
WHERE NOT (
    (u.role = 'worker' AND EXISTS (SELECT 1 FROM worker_area wa WHERE wa.user_id = u.user_id AND wa.zipcode = tr.zipcode))
    OR EXISTS (SELECT 1 FROM adoption ad JOIN adoption_application ap USING (application_id)
               WHERE ap.tree_id = t.tree_id AND ap.user_id = a.assignee_id
                 AND ad.adopted_at <= a.assigned_at AND (ad.released_at IS NULL OR ad.released_at > a.assigned_at))
)

UNION ALL
SELECT '維護結果在分派之後、審核在上傳之後', count(*)
FROM maint_result m JOIN assignment a USING (assignment_id)
WHERE m.submitted_at < a.assigned_at OR m.reviewed_at < m.submitted_at
   OR m.work_date < (a.assigned_at AT TIME ZONE 'Asia/Taipei')::date

UNION ALL
SELECT '已結案的案件，最新分派的最新結果為通過', count(*)
FROM issue_ticket t
WHERE t.resolved_at IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM maint_result m
    WHERE m.result_id = (SELECT max(m2.result_id) FROM maint_result m2
                         WHERE m2.assignment_id = (SELECT max(assignment_id) FROM assignment WHERE ticket_id = t.ticket_id))
      AND m.status = 'approved')

UNION ALL
SELECT '同一分派通過後不再有結果、待檢查的結果最多一筆', count(*)
FROM (SELECT assignment_id,
             count(*) FILTER (WHERE status = 'approved') AS ok,
             count(*) FILTER (WHERE status = 'pending') AS pending
      FROM maint_result GROUP BY assignment_id) s
WHERE ok > 1 OR pending > 1 OR (ok = 1 AND pending = 1)

UNION ALL
SELECT '定期維護案件沒有回報人，且建立時該樹沒有認養人', count(*)
FROM issue_ticket t
WHERE t.ticket_type = 'scheduled' AND (t.reporter_id IS NOT NULL OR EXISTS (
    SELECT 1 FROM adoption ad JOIN adoption_application ap USING (application_id)
    WHERE ap.tree_id = t.tree_id AND ad.adopted_at <= t.created_at
      AND (ad.released_at IS NULL OR ad.released_at > t.created_at)))

-- ---------------------------------------------------------------- 認養
UNION ALL
SELECT '核准的申請才有認養關係，且認養在申請之後', count(*)
FROM adoption ad JOIN adoption_application ap USING (application_id)
WHERE ap.status <> 'approved' OR ad.adopted_at < ap.applied_at

UNION ALL
SELECT '同一棵樹的認養期間不重疊', count(*)
FROM adoption a1 JOIN adoption_application p1 USING (application_id)
JOIN adoption_application p2 ON p2.tree_id = p1.tree_id AND p2.application_id > p1.application_id
JOIN adoption a2 ON a2.application_id = p2.application_id
WHERE a1.adopted_at < coalesce(a2.released_at, 'infinity') AND a2.adopted_at < coalesce(a1.released_at, 'infinity')

UNION ALL
SELECT '認養中的路樹不開放認養', count(*)
FROM adoption ad JOIN adoption_application ap USING (application_id) JOIN trees t ON t.tree_id = ap.tree_id
WHERE ad.released_at IS NULL AND t.adoption_open

UNION ALL
SELECT '維護日誌在認養期間內、駁回的日誌積分為 0', count(*)
FROM care_log c JOIN adoption ad USING (application_id)
WHERE c.submitted_at < ad.adopted_at OR c.submitted_at > coalesce(ad.released_at, 'infinity')
   OR c.work_date < (ad.adopted_at AT TIME ZONE 'Asia/Taipei')::date
   OR (c.status <> 'approved' AND c.points_earned <> 0)

UNION ALL
SELECT '因停權結束的認養，結束時間等於停權時間', count(*)
FROM adoption ad JOIN suspension s USING (suspension_id)
WHERE ad.released_at <> s.suspended_at

UNION ALL
SELECT '停權期間沒有提出新的認養申請', count(*)
FROM adoption_application ap JOIN suspension s ON s.user_id = ap.user_id
WHERE ap.applied_at >= s.suspended_at AND ap.applied_at < coalesce(s.lifted_at, 'infinity')

UNION ALL
SELECT '與案件連結的違規，案件與認養是同一棵樹', count(*)
FROM violation v JOIN adoption_application ap USING (application_id) JOIN issue_ticket t USING (ticket_id)
WHERE t.tree_id <> ap.tree_id

-- ---------------------------------------------------------------- 許願
UNION ALL
SELECT '種植完成的許願都有新路樹，且種植人員是維護人員', count(*)
FROM wish_request w LEFT JOIN users u ON u.user_id = w.worker_id
WHERE (w.status = 'planted' AND (w.new_tree_id IS NULL OR u.role <> 'worker'))
   OR (w.worker_id IS NOT NULL AND w.status NOT IN ('approved', 'planted'))

) checks
ORDER BY violations DESC, rule;
