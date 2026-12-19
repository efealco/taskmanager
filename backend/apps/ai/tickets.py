"""Short-lived, signed tickets for EventSource.

The browser's EventSource cannot send an Authorization header, so the page first POSTs (with its
JWT) to get a ticket bound to one user and one project, then opens the stream with ?ticket=.
Tickets expire after AI_STREAM_TICKET_MAX_AGE seconds.
"""

from django.core import signing

SALT = "apps.ai.summary-stream"


def issue(user_pk: int, project_pk: int) -> str:
    return signing.dumps({"u": user_pk, "p": project_pk}, salt=SALT)


def load(ticket: str, project_pk: int, max_age: int) -> int | None:
    """Return the user pk if the ticket is valid for this project, else None."""
    try:
        data = signing.loads(ticket, salt=SALT, max_age=max_age)
    except signing.BadSignature:  # SignatureExpired is a subclass
        return None
    if not isinstance(data, dict) or data.get("p") != project_pk:
        return None
    return data.get("u")
