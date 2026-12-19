from django.urls import path

from . import views

# Mounted at /api/tasks/projects/<pk>/ai/ (see config/urls.py).
urlpatterns = [
    path("breakdown/", views.BreakdownView.as_view(), name="ai-breakdown"),
    path("breakdown/apply/", views.BreakdownApplyView.as_view(), name="ai-breakdown-apply"),
    path("summary/ticket/", views.SummaryTicketView.as_view(), name="ai-summary-ticket"),
    path("summary/stream/", views.SummaryStreamView.as_view(), name="ai-summary-stream"),
    path("triage/", views.TriageRunListCreateView.as_view(), name="ai-triage"),
    path("triage/<int:run_pk>/", views.TriageRunDetailView.as_view(), name="ai-triage-detail"),
    path("suggestions/", views.SuggestionListView.as_view(), name="ai-suggestions"),
    path(
        "suggestions/<int:suggestion_pk>/approve/", views.SuggestionApproveView.as_view(), name="ai-suggestion-approve"
    ),
    path("suggestions/<int:suggestion_pk>/reject/", views.SuggestionRejectView.as_view(), name="ai-suggestion-reject"),
]
