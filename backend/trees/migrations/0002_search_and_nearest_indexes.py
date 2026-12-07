"""效能索引：路樹關鍵字搜尋（pg_trgm）與最近路樹查詢（GiST）。

以 RunSQL 搭配 IF NOT EXISTS 建立，已手動建立過同名索引的資料庫也能直接套用。
這些索引不在模型的 Meta.indexes 中（Django 無法表達 GiST 的 point 運算式），
因此 makemigrations 不會偵測或移除它們。
"""

from django.db import migrations

TRIGRAM_INDEXES = [
    # 與 Django icontains 產生的 UPPER(...) LIKE UPPER(...) 相同的運算式，查詢才會使用索引。
    # 搜尋同時比對四個欄位（OR），缺任何一個欄位的索引都會退回全表掃描。
    ("trees_address_trgm", "upper(address)"),
    ("trees_id_trgm", "upper(tree_id::varchar)"),
    ("trees_spc_trgm", "upper(spc_common)"),
    ("trees_zip_trgm", "upper(zipcode)"),
]

FORWARD = ["CREATE EXTENSION IF NOT EXISTS pg_trgm"] + [
    f"CREATE INDEX IF NOT EXISTS {name} ON trees USING gin ({expr} gin_trgm_ops)" for name, expr in TRIGRAM_INDEXES
] + [
    # 最近鄰（KNN）：ORDER BY point(...) <-> point(...) LIMIT 1，供種樹許願推定郵遞區號
    "CREATE INDEX IF NOT EXISTS trees_point_gist ON trees "
    "USING gist (point(longitude::float8, latitude::float8)) WHERE is_active",
    "ANALYZE trees",
]

REVERSE = ["DROP INDEX IF EXISTS trees_point_gist"] + [
    f"DROP INDEX IF EXISTS {name}" for name, _ in TRIGRAM_INDEXES
]


class Migration(migrations.Migration):
    dependencies = [("trees", "0001_initial")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
