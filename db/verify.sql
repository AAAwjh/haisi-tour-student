-- 学生初始项目数据校验
SELECT 'tables' AS check_name, COUNT(*) AS value
FROM information_schema.tables
WHERE table_schema = DATABASE()
  AND table_name IN ('scenic_spot','guide_text','user','favorite','checkin','chat_log','admin');

SELECT 'migrations' AS check_name, COUNT(*) AS value FROM schema_migrations;
SELECT 'admins' AS check_name, COUNT(*) AS value FROM admin;
SELECT 'spots' AS check_name, COUNT(*) AS value FROM scenic_spot;
SELECT 'guides' AS check_name, COUNT(*) AS value FROM guide_text;
SELECT 'provinces' AS check_name, COUNT(DISTINCT province) AS value FROM scenic_spot WHERE status = 1;
SELECT 'recommended' AS check_name, COUNT(*) AS value FROM scenic_spot WHERE status = 1 AND is_recommend = 1;
SELECT 'banners' AS check_name, COUNT(*) AS value FROM scenic_spot WHERE status = 1 AND is_banner = 1;
