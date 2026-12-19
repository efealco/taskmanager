from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail


@shared_task(bind=True, max_retries=3)
def send_task_assignment_email(self, task_id: int, assignee_email: str, assignee_name: str):
    """
    Send an email notification when a task is assigned.
    Uses bind=True so we can retry on transient failures.
    """
    try:
        from apps.tasks.models import Task

        task = Task.objects.select_related("project", "created_by").get(pk=task_id)

        subject = f"[TaskManager] You've been assigned: {task.title}"
        message = (
            f"Hi {assignee_name},\n\n"
            f"You have been assigned a new task:\n\n"
            f"  Title:   {task.title}\n"
            f"  Project: {task.project.name}\n"
            f"  Priority: {task.get_priority_display()}\n"
            f"  Due:     {task.due_date or 'No due date'}\n\n"
            f"Log in to view the full details.\n\n"
            f"— TaskManager"
        )

        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[assignee_email],
            fail_silently=False,
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60) from exc


@shared_task
def send_due_date_reminders():
    """
    Periodic task: notify assignees about tasks due tomorrow.
    Wire this up in Celery Beat for production.
    """
    from datetime import date, timedelta

    from apps.tasks.models import Task

    tomorrow = date.today() + timedelta(days=1)
    tasks = Task.objects.filter(
        due_date=tomorrow,
        status__in=["todo", "in_progress"],
        assignee__isnull=False,
    ).select_related("assignee", "project")

    for task in tasks:
        send_mail(
            subject=f"[TaskManager] Due tomorrow: {task.title}",
            message=(
                f"Hi {task.assignee.username},\n\n"
                f'Your task "{task.title}" in project "{task.project.name}" is due tomorrow.\n\n'
                f"— TaskManager"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[task.assignee.email],
            fail_silently=True,
        )
