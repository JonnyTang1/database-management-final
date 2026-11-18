from django.contrib import admin

from .models import Assignment, IssueTicket, MaintResult


@admin.register(IssueTicket)
class IssueTicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_id", "tree", "ticket_type", "issue_type", "status", "reporter", "created_at")
    list_filter = ("ticket_type", "status")
    search_fields = ("ticket_id", "issue_type", "tree__address")
    raw_id_fields = ("tree",)
    autocomplete_fields = ("reporter", "accepted_by")


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("assignment_id", "ticket", "assignee", "assigned_by", "assigned_at", "due_date")
    raw_id_fields = ("ticket",)
    autocomplete_fields = ("assignee", "assigned_by")


@admin.register(MaintResult)
class MaintResultAdmin(admin.ModelAdmin):
    list_display = ("result_id", "assignment", "work_date", "status", "submitted_at", "reviewed_by")
    list_filter = ("status",)
    raw_id_fields = ("assignment",)
    autocomplete_fields = ("reviewed_by",)
