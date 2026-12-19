from celery import shared_task

from .models import TriageRun
from .services import AIError, get_service
from .triage import run_triage


@shared_task(bind=True, max_retries=0)
def run_triage_task(self, run_id: int) -> str:  # noqa: ARG001 (bind=True is required by Celery's task API)
    run = TriageRun.objects.select_related("project", "requested_by").get(pk=run_id)
    try:
        service = get_service()
    except AIError as exc:
        run.status = TriageRun.Status.FAILED
        run.error = str(exc.detail)
        run.save(update_fields=["status", "error"])
        return run.status
    return run_triage(service, run).status
