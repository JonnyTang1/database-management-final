"""路樹的查詢（唯讀）：附上前端需要的衍生欄位。"""

from django.db.models import (
    Avg, CharField, Count, Exists, IntegerField, OuterRef, Q, Subquery, Value,
)
from django.db.models.functions import Coalesce

from adoptions.models import Adoption
from tickets.models import IssueTicket

from .models import Tree, Zipcode


def zipcodes_with_count(geo=False):
    """附上 tree_count；geo=True 時另以使用中路樹座標的平均值推估該區中心（供地圖選取維護範圍）。

    資料庫沒有郵遞區號的邊界資料；沒有路樹的郵遞區號中心為 NULL，前端改以清單選取。
    """
    active = Q(trees__is_active=True)
    queryset = Zipcode.objects.annotate(tree_count=Count("trees", filter=active))
    if geo:
        queryset = queryset.annotate(
            center_lat=Avg("trees__latitude", filter=active),
            center_lng=Avg("trees__longitude", filter=active),
        )
    return queryset


def trees_with_stats(queryset=None):
    """附上 is_adopted、adopter_name、open_ticket_count（見 docs/frontend-api.md §4）。"""
    queryset = Tree.objects.all() if queryset is None else queryset
    current = Adoption.objects.filter(application__tree=OuterRef("pk"), released_at__isnull=True)
    open_tickets = (
        IssueTicket.objects.filter(tree=OuterRef("pk"), resolved_at__isnull=True)
        .exclude(status__in=[IssueTicket.Status.REJECTED, IssueTicket.Status.CANCELLED])
        .order_by()
        .values("tree")
        .annotate(n=Count("ticket_id"))
        .values("n")
    )
    return queryset.select_related("zipcode", "species").annotate(
        is_adopted=Exists(current),
        adopter_name=Subquery(current.values("application__user__name")[:1], output_field=CharField()),
        open_ticket_count=Coalesce(Subquery(open_tickets, output_field=IntegerField()), Value(0)),
    )


def adoptable_filter():
    """可申請認養：開放認養、存活、使用中，且沒有進行中的認養。"""
    return Q(adoption_open=True, status=Tree.Status.ALIVE, is_active=True, is_adopted=False)


