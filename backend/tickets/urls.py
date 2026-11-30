from django.urls import path

from . import views

# 掛在 /api/tickets/
urlpatterns = [
    # 問題案件
    path("", views.TicketListCreateView.as_view(), name="ticket-list"),
    path("scheduled/", views.ScheduledTicketCreateView.as_view(), name="ticket-scheduled"),
    path("<int:ticket_id>/", views.TicketDetailView.as_view(), name="ticket-detail"),
    path("<int:ticket_id>/review/", views.TicketReviewView.as_view(), name="ticket-review"),
    path("<int:ticket_id>/cancel/", views.TicketCancelView.as_view(), name="ticket-cancel"),
    path("<int:ticket_id>/assign/", views.TicketAssignView.as_view(), name="ticket-assign"),
    path("<int:ticket_id>/resolve/", views.TicketResolveView.as_view(), name="ticket-resolve"),
    path("<int:ticket_id>/assignable/", views.TicketAssignableView.as_view(), name="ticket-assignable"),
    # 分派
    path("assignments/mine/", views.MyAssignmentListView.as_view(), name="assignment-mine"),
    path("assignments/<int:assignment_id>/results/", views.ResultCreateView.as_view(), name="result-create"),
    # 維護結果
    path("results/", views.ResultListView.as_view(), name="result-list"),
    path("results/<int:result_id>/review/", views.ResultReviewView.as_view(), name="result-review"),
]
