-- 0002 全国景点：省级/城市、标签与首页轮播标记
-- 仅追加字段与索引，不修改 0001 已建表结构；现有泉州景点保持原 id 与关联数据。
SET NAMES utf8mb4;

ALTER TABLE scenic_spot
  ADD COLUMN province VARCHAR(32) NOT NULL DEFAULT '' AFTER category,
  ADD COLUMN city VARCHAR(32) NOT NULL DEFAULT '' AFTER province,
  ADD COLUMN tags VARCHAR(255) NOT NULL DEFAULT '' AFTER image,
  ADD COLUMN is_banner TINYINT(1) NOT NULL DEFAULT 0 AFTER is_recommend,
  ADD KEY idx_province_city (province, city),
  ADD KEY idx_banner (is_banner, status, sort_order);

-- 新游客默认昵称同步为全国版；已有用户数据不变。
ALTER TABLE `user`
  MODIFY COLUMN nickname VARCHAR(50) NOT NULL DEFAULT '智游游客';

-- 先给已有数据回填省市；后续 import_csv.py 会按景点名称幂等更新完整种子数据。
UPDATE scenic_spot
SET province = '福建省', city = '泉州市'
WHERE province = ''
  AND (
    address LIKE '泉州市%'
    OR name IN (
      '洛阳桥','六胜塔','江口码头','石湖码头','天后宫',
      '真武庙','蟳埔民俗村','开元寺','清净寺','九日山祈风石刻'
    )
  );
