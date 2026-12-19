from django.urls import path

from .views import (
    CommentDetailView,
    CommentListCreateView,
    ProjectDetailView,
    ProjectListCreateView,
    ProjectStatsView,
    TaskDetailView,
    TaskListCreateView,
)

urlpatterns = [
    path("projects/", ProjectListCreateView.as_view(), name="project-list"),
    path("projects/<int:pk>/", ProjectDetailView.as_view(), name="project-detail"),
    path("projects/<int:pk>/stats/", ProjectStatsView.as_view(), name="project-stats"),
    path("", TaskListCreateView.as_view(), name="task-list"),
    path("<int:pk>/", TaskDetailView.as_view(), name="task-detail"),
    path("<int:task_pk>/comments/", CommentListCreateView.as_view(), name="comment-list"),
    path("<int:task_pk>/comments/<int:pk>/", CommentDetailView.as_view(), name="comment-detail"),
]
