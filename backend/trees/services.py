from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import Tree


@transaction.atomic
def deactivate_tree(tree_id):
    tree = get_object_or_404(Tree.objects.select_for_update(), pk=tree_id)
    if tree.is_active or tree.removed_at is None:
        tree.is_active = False
        tree.removed_at = timezone.now()
        tree.save(update_fields=["is_active", "removed_at"])
    return tree


def deactivate_trees(queryset):
    # One conditional update preserves the original timestamp on repeated requests.
    return queryset.filter(Q(is_active=True) | Q(removed_at__isnull=True)).update(
        is_active=False, removed_at=timezone.now()
    )
