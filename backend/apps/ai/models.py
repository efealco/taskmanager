from django.conf import settings
from django.db import models
from django.db.models import Count, Sum
from django.utils import timezone


class AIRequestLog(models.Model):
    """One row per Claude API call: tokens, latency and outcome, for cost and quality tracking."""

    class Feature(models.TextChoices):
        BREAKDOWN = "breakdown", "Task breakdown"
        SUMMARY = "summary", "Project summary"
        TRIAGE = "triage", "Triage"

    class Outcome(models.TextChoices):
        OK = "ok", "OK"
        REFUSAL = "refusal", "Refusal"
        TRUNCATED = "truncated", "Truncated"
        ERROR = "error", "Error"

    feature = models.CharField(max_length=20, choices=Feature.choices)
    model = models.CharField(max_length=100)
    effort = models.CharField(max_length=16)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    stop_reason = models.CharField(max_length=32, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cache_read_tokens = models.PositiveIntegerField(default=0)
    cache_write_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    error_type = models.CharField(max_length=100, blank=True)
    project = models.ForeignKey(
        "tasks.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_logs"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_logs"
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.feature} ({self.outcome}) at {self.created_at:%Y-%m-%d %H:%M}"

    @classmethod
    def totals_by_feature(cls):
        return (
            cls.objects.values("feature")
            .annotate(
                calls=Count("id"),
                input_tokens=Sum("input_tokens"),
                output_tokens=Sum("output_tokens"),
                errors=Count("id", filter=models.Q(outcome=cls.Outcome.ERROR)),
            )
            .order_by("feature")
        )


class TriageRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    project = models.ForeignKey("tasks.Project", on_delete=models.CASCADE, related_name="triage_runs")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="triage_runs")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    summary = models.TextField(blank=True)
    error = models.TextField(blank=True)
    iterations = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Triage #{self.pk} ({self.status})"


class TriageSuggestion(models.Model):
    """A proposed change written by the triage agent. Never applied until a human approves it."""

    class Field(models.TextChoices):
        STATUS = "status", "Status"
        PRIORITY = "priority", "Priority"
        DUE_DATE = "due_date", "Due date"

    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    run = models.ForeignKey(TriageRun, on_delete=models.CASCADE, related_name="suggestions")
    task = models.ForeignKey("tasks.Task", on_delete=models.CASCADE, related_name="triage_suggestions")
    field = models.CharField(max_length=20, choices=Field.choices)
    proposed_value = models.CharField(max_length=32)
    reason = models.TextField()
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Suggest {self.field}={self.proposed_value} for task {self.task_id}"
