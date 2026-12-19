from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import filters, generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Comment, Project, Task
from .permissions import IsCommentAuthorOrReadOnly, IsProjectMemberOrOwner, IsTaskProjectMember
from .serializers import (
    CommentSerializer,
    ProjectSerializer,
    TaskListSerializer,
    TaskSerializer,
)


class ProjectListCreateView(generics.ListCreateAPIView):
    serializer_class = ProjectSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            (Project.objects.filter(owner=user) | Project.objects.filter(members=user))
            .distinct()
            .prefetch_related("members")
            .select_related("owner")
        )


class ProjectDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProjectSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMemberOrOwner]

    def get_queryset(self):
        user = self.request.user
        return (Project.objects.filter(owner=user) | Project.objects.filter(members=user)).distinct()


class TaskListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "due_date", "priority", "status"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        if self.request.method == "GET":
            return TaskListSerializer
        return TaskSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Task.objects.filter(project__owner=user) | Task.objects.filter(project__members=user)
        qs = qs.distinct().select_related("assignee", "created_by", "project")

        # Optional filters via query params
        project_id = self.request.query_params.get("project")
        status_filter = self.request.query_params.get("status")
        priority_filter = self.request.query_params.get("priority")
        assignee_filter = self.request.query_params.get("assignee")

        if project_id:
            qs = qs.filter(project_id=project_id)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if priority_filter:
            qs = qs.filter(priority=priority_filter)
        if assignee_filter == "me":
            qs = qs.filter(assignee=user)

        return qs


class TaskDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated, IsTaskProjectMember]

    def get_queryset(self):
        user = self.request.user
        return (
            (Task.objects.filter(project__owner=user) | Task.objects.filter(project__members=user))
            .distinct()
            .prefetch_related("comments__author")
            .select_related("assignee", "created_by", "project")
        )


class CommentListCreateView(generics.ListCreateAPIView):
    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_task(self):
        return get_object_or_404(Task, pk=self.kwargs["task_pk"])

    def get_queryset(self):
        return Comment.objects.filter(task=self.get_task()).select_related("author")

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["task"] = self.get_task()
        return ctx


class CommentDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated, IsCommentAuthorOrReadOnly]

    def get_queryset(self):
        return Comment.objects.filter(task_id=self.kwargs["task_pk"])


class ProjectStatsView(APIView):
    """Return a simple task-status breakdown for a project."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def get(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        if project.owner != request.user and request.user not in project.members.all():
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        tasks = project.tasks.all()
        stats = {
            "total": tasks.count(),
            "by_status": {s: tasks.filter(status=s).count() for s, _ in Task.Status.choices},
            "by_priority": {p: tasks.filter(priority=p).count() for p, _ in Task.Priority.choices},
        }
        return Response(stats)
