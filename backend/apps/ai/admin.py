from django.contrib import admin
from django.db.models import Avg, Count, Sum

from .models import AIRequestLog, TriageRun, TriageSuggestion


@admin.register(AIRequestLog)
class AIRequestLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "feature",
        "model",
        "outcome",
        "input_tokens",
        "output_tokens",
        "cache_read_tokens",
        "latency_ms",
        "project",
        "user",
    )
    list_filter = ("feature", "outcome", "model")
    search_fields = ("error_type", "stop_reason")
    readonly_fields = [f.name for f in AIRequestLog._meta.fields]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        qs = AIRequestLog.objects.all()
        totals = qs.aggregate(
            calls=Count("id"),
            input_tokens=Sum("input_tokens"),
            output_tokens=Sum("output_tokens"),
            avg_latency_ms=Avg("latency_ms"),
        )
        stats = {
            "totals": totals,
            "by_feature": AIRequestLog.totals_by_feature(),
        }
        return super().changelist_view(request, extra_context={**(extra_context or {}), "ai_stats": stats})


@admin.register(TriageRun)
class TriageRunAdmin(admin.ModelAdmin):
    list_display = ("id", "project", "requested_by", "status", "iterations", "created_at", "finished_at")
    list_filter = ("status",)
    readonly_fields = (
        "project",
        "requested_by",
        "status",
        "summary",
        "error",
        "iterations",
        "created_at",
        "finished_at",
    )


@admin.register(TriageSuggestion)
class TriageSuggestionAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "task", "field", "proposed_value", "decision", "decided_by", "created_at")
    list_filter = ("decision", "field")
    readonly_fields = ("run", "task", "field", "proposed_value", "reason", "created_at", "decided_at")
