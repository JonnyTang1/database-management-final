"""路樹的寫入操作：軟刪除與還原（企畫書功能 1.1.4-8）。"""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.api import get_or_404

from .models import Tree


@transaction.atomic
def deactivate_tree(tree_id):
    """軟刪除：is_active = FALSE、記錄 removed_at、關閉開放認養，並結束進行中的認養（end_reason = tree_removed）。

    重複呼叫時保留第一次的 removed_at。與 adoptions.services 鎖同一列 TREES，避免與核准認養同時發生。
    """
    from adoptions.services import end_adoptions_for_removed_tree

    tree = get_or_404(Tree.objects.select_for_update(), "找不到這棵路樹。", pk=tree_id)
    if tree.is_active or tree.removed_at is None:
        tree.is_active = False
        tree.removed_at = timezone.now()
    tree.adoption_open = False
    tree.save(update_fields=["is_active", "removed_at", "adoption_open"])
    end_adoptions_for_removed_tree(tree)
    return tree


@transaction.atomic
def restore_tree(tree_id):
    """取消停用；是否重新開放認養由管理員另行編輯 adoption_open。"""
    tree = get_or_404(Tree.objects.select_for_update(), "找不到這棵路樹。", pk=tree_id)
    tree.is_active = True
    tree.removed_at = None
    tree.save(update_fields=["is_active", "removed_at"])
    return tree


def deactivate_trees(queryset):
    """管理後台的批次停用；逐筆呼叫 deactivate_tree，讓認養一併結束。"""
    count = 0
    for tree_id in queryset.filter(Q(is_active=True) | Q(removed_at__isnull=True)).values_list("pk", flat=True):
        deactivate_tree(tree_id)
        count += 1
    return count
