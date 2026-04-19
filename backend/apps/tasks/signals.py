from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Task


@receiver(pre_save, sender=Task)
def track_assignee_change(sender, instance, **kwargs):
    """
    Before saving, snapshot the previous assignee so post_save
    can detect a genuine change and avoid duplicate emails.
    """
    if instance.pk:
        try:
            instance._previous_assignee_id = Task.objects.values_list(
                "assignee_id", flat=True
            ).get(pk=instance.pk)
        except Task.DoesNotExist:
            instance._previous_assignee_id = None
    else:
        instance._previous_assignee_id = None


@receiver(post_save, sender=Task)
def notify_on_assignment(sender, instance, created, **kwargs):
    """
    Fire an async email notification when a task gets a new assignee.
    Avoids circular import by importing the Celery task here.
    """
    from .tasks import send_task_assignment_email

    assignee = instance.assignee
    if not assignee:
        return

    previous_id = getattr(instance, "_previous_assignee_id", None)
    assignee_changed = created or (assignee.pk != previous_id)

    if assignee_changed and assignee.profile.notify_on_assignment:
        send_task_assignment_email.delay(
            task_id=instance.pk,
            assignee_email=assignee.email,
            assignee_name=assignee.username,
        )
