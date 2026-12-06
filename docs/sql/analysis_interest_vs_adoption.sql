-- 跨資料庫分析：民眾的瀏覽關注度（MongoDB）× 認養情形（PostgreSQL）
--
-- 前置：先執行 docs/nosql/behavior_analysis.js 產生 zipcode_interest、tree_interest 兩個集合，
-- 再依 docs/nosql/README.md 匯入 PostgreSQL 的 mongo_zipcode_interest、mongo_tree_interest。

-- ------------------------------------------------------------------ A. 高關注、低認養的郵遞區號
-- 每棵樹被檢視的次數高於中位數、但認養率低於中位數的地區：民眾有興趣卻沒有轉為認養，
-- 適合優先舉辦認養說明會、在地圖上主動推薦可認養的樹。
WITH alive AS (
    SELECT zipcode, count(*) AS alive_trees
    FROM trees WHERE is_active AND status = 'Alive'
    GROUP BY zipcode
), adopted AS (
    SELECT t.zipcode, count(*) AS adopted_trees
    FROM adoption a
    JOIN adoption_application ap USING (application_id)
    JOIN trees t ON t.tree_id = ap.tree_id
    WHERE a.released_at IS NULL
    GROUP BY t.zipcode
), applied AS (
    SELECT t.zipcode, count(*) AS applications
    FROM adoption_application ap
    JOIN trees t ON t.tree_id = ap.tree_id
    WHERE ap.applied_at >= now() - interval '1 year'
    GROUP BY t.zipcode
), stats AS (
    SELECT z.zipcode, z.borough, mi.views, mi.viewers, al.alive_trees,
           coalesce(ad.adopted_trees, 0) AS adopted_trees,
           coalesce(ap.applications, 0) AS applications,
           mi.views::numeric / al.alive_trees AS views_per_tree,
           coalesce(ad.adopted_trees, 0)::numeric / al.alive_trees AS adoption_rate,
           coalesce(ap.applications, 0)::numeric / nullif(mi.viewers, 0) AS conversion
    FROM mongo_zipcode_interest mi
    JOIN zipcode z USING (zipcode)
    JOIN alive al USING (zipcode)
    LEFT JOIN adopted ad USING (zipcode)
    LEFT JOIN applied ap USING (zipcode)
), medians AS (
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY views_per_tree) AS mid_views,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY adoption_rate) AS mid_adoption
    FROM stats
)
SELECT zipcode, borough, views, viewers, alive_trees, adopted_trees, applications,
       round(views_per_tree, 3)      AS views_per_tree,
       round(100 * adoption_rate, 2) AS adoption_pct,
       round(100 * conversion, 2)    AS apply_per_100_viewers
FROM stats, medians
WHERE views_per_tree > mid_views AND adoption_rate < mid_adoption
ORDER BY views_per_tree DESC
LIMIT 20;

-- ------------------------------------------------------------------ B. 熱門但尚未被認養的路樹
-- 近 90 天最常被檢視、目前可申請認養的路樹：作為首頁「推薦認養」名單
SELECT t.tree_id, t.address, t.zipcode, t.spc_common, t.health, ti.views, ti.viewers
FROM mongo_tree_interest ti
JOIN trees t ON t.tree_id = ti.tree_id
WHERE t.is_active AND t.status = 'Alive' AND t.adoption_open
  AND NOT EXISTS (
      SELECT 1 FROM adoption a JOIN adoption_application ap USING (application_id)
      WHERE ap.tree_id = t.tree_id AND a.released_at IS NULL)
ORDER BY ti.views DESC, ti.viewers DESC
LIMIT 20;
