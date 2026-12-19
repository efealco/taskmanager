from rest_framework import serializers

from apps.tasks.models import Task

from .models import TriageRun, TriageSuggestion
from .schemas import PRIORITY_VALUES


class BreakdownRequestSerializer(serializers.Serializer):
    goal = serializers.CharField(min_length=10, max_length=2000, trim_whitespace=True)


class TaskDraftSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=3, max_length=200)
    description = serializers.CharField(max_length=1000, allow_blank=True, default="")
    priority = serializers.ChoiceField(choices=list(PRIORITY_VALUES))
    estimate_hours = serializers.FloatField(min_value=0.5, max_value=80)
    depends_on = serializers.ListField(child=serializers.IntegerField(min_value=0), max_length=10, default=list)


class BreakdownApplySerializer(serializers.Serializer):
    tasks = serializers.ListField(child=TaskDraftSerializer(), min_length=1, max_length=10)

    def validate_tasks(self, drafts):
        count = len(drafts)
        for index, draft in enumerate(drafts):
            bad = [d for d in draft["depends_on"] if d >= count or d == index]
            if bad:
                raise serializers.ValidationError(
                    f"Task {index} depends on invalid index {bad[0]}; indexes must point at other tasks in this list."
                )
        return drafts


class SuggestionSerializer(serializers.ModelSerializer):
    task = serializers.SerializerMethodField()

    class Meta:
        model = TriageSuggestion
        fields = ["id", "run", "task", "field", "proposed_value", "reason", "decision", "created_at", "decided_at"]
        read_only_fields = fields

    def get_task(self, obj) -> dict:
        task: Task = obj.task
        return {"id": task.pk, "title": task.title, "status": task.status, "priority": task.priority}


class TriageRunSerializer(serializers.ModelSerializer):
    suggestions = SuggestionSerializer(many=True, read_only=True)

    class Meta:
        model = TriageRun
        fields = [
            "id",
            "status",
            "summary",
            "error",
            "iterations",
            "created_at",
            "finished_at",
            "suggestions",
        ]
        read_only_fields = fields
