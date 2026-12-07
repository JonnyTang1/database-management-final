"""效能：案件列表的排序索引、未結案案件的部分索引，以及 status / resolved_at 的多欄位統計資訊。

以 RunSQL 搭配 IF NOT EXISTS 建立，已手動建立過同名物件的資料庫也能直接套用。
"""

from django.db import migrations

FORWARD = [
    # 案件列表依 created_at DESC, ticket_id DESC 分頁
    "CREATE INDEX IF NOT EXISTS issue_ticket_created_idx ON issue_ticket (created_at DESC, ticket_id DESC)",
    # 未結案的案件（待受理、待分派、處理中）只占少數，部分索引很小
    "CREATE INDEX IF NOT EXISTS issue_ticket_open_idx ON issue_ticket (created_at DESC, ticket_id DESC) "
    "WHERE status IN ('submitted', 'accepted') AND resolved_at IS NULL",
    # status 與 resolved_at 高度相關（例如不受理的案件也沒有結案時間），預設的獨立假設會高估
    # 未結案案件數，使首頁統計等查詢觸發不必要的 JIT 編譯
    "CREATE STATISTICS IF NOT EXISTS issue_ticket_status_open (mcv) ON status, resolved_at FROM issue_ticket",
    "ANALYZE issue_ticket",
]

REVERSE = [
    "DROP STATISTICS IF EXISTS issue_ticket_status_open",
    "DROP INDEX IF EXISTS issue_ticket_open_idx",
    "DROP INDEX IF EXISTS issue_ticket_created_idx",
]


class Migration(migrations.Migration):
    dependencies = [("tickets", "0002_ticket_cancellation")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
