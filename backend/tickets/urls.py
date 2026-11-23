from django.urls import path

from . import views

urlpatterns = [
    # 問題案件
    path("tickets/", views.TicketListCreateView.as_view(), name="ticket-list"),
    path("tickets/mine/", views.MyTicketListView.as_view(), name="ticket-mine"),
    path("tickets/scheduled/", views.ScheduledTicketCreateView.as_view(), name="ticket-scheduled"),
    path("tickets/progress-choices/", views.ProgressChoicesView.as_view(), name="ticket-progress-choices"),
    path("tickets/<int:ticket_id>/", views.TicketDetailView.as_view(), name="ticket-detail"),
    path("tickets/<int:ticket_id>/review/", views.TicketReviewView.as_view(), name="ticket-review"),
    path("tickets/<int:ticket_id>/candidates/", views.TicketCandidatesView.as_view(), name="ticket-candidates"),
    path("tickets/<int:ticket_id>/assignments/", views.TicketAssignView.as_view(), name="ticket-assign"),
    path("tickets/<int:ticket_id>/resolve/", views.TicketResolveView.as_view(), name="ticket-resolve"),
    # 分派
    path("assignments/mine/", views.MyAssignmentListView.as_view(), name="assignment-mine"),
    path("assignments/<int:assignment_id>/", views.AssignmentDetailView.as_view(), name="assignment-detail"),
    path("assignments/<int:assignment_id>/results/", views.ResultCreateView.as_view(), name="result-create"),
    # 維護結果
    path("results/", views.ResultListView.as_view(), name="result-list"),
    path("results/<int:result_id>/", views.ResultDetailView.as_view(), name="result-detail"),
    path("results/<int:result_id>/review/", views.ResultReviewView.as_view(), name="result-review"),
]
