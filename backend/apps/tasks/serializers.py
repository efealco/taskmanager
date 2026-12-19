from django.contrib.auth import get_user_model
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Comment, Project, Task

User = get_user_model()


class MemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "username"]


class ProjectSerializer(serializers.ModelSerializer):
    owner = MemberSerializer(read_only=True)
    members = MemberSerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=User.objects.all(),
        write_only=True,
        source="members",
        required=False,
    )
    task_count = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "owner",
            "members",
            "member_ids",
            "task_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "owner", "created_at", "updated_at"]

    @extend_schema_field(OpenApiTypes.INT)
    def get_task_count(self, obj):
        return obj.tasks.count()

    def create(self, validated_data):
        members = validated_data.pop("members", [])
        project = Project.objects.create(owner=self.context["request"].user, **validated_data)
        project.members.set(members)
        return project


class CommentSerializer(serializers.ModelSerializer):
    author = MemberSerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "author", "body", "created_at", "updated_at"]
        read_only_fields = ["id", "author", "created_at", "updated_at"]

    def create(self, validated_data):
        validated_data["author"] = self.context["request"].user
        validated_data["task"] = self.context["task"]
        return super().create(validated_data)


class TaskSerializer(serializers.ModelSerializer):
    assignee = MemberSerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        source="assignee",
        write_only=True,
        required=False,
        allow_null=True,
    )
    created_by = MemberSerializer(read_only=True)
    comments = CommentSerializer(many=True, read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Task
        fields = [
            "id",
            "title",
            "description",
            "project",
            "project_name",
            "assignee",
            "assignee_id",
            "created_by",
            "priority",
            "status",
            "due_date",
            "comments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def validate_project(self, project):
        user = self.context["request"].user
        if project.owner != user and not project.members.filter(pk=user.pk).exists():
            raise serializers.ValidationError("You are not a member of this project.")
        return project

    def create(self, validated_data):
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class TaskListSerializer(TaskSerializer):
    """Lightweight serializer for list endpoints — omits nested comments."""

    class Meta(TaskSerializer.Meta):
        fields = [
            "id",
            "title",
            "project",
            "project_name",
            "assignee",
            "assignee_id",
            "priority",
            "status",
            "due_date",
            "created_at",
            "updated_at",
        ]
