from rest_framework.exceptions import APIException, ErrorDetail
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """DRF's default handler plus a machine-readable `code` next to `detail`."""
    response = exception_handler(exc, context)
    if response is not None and isinstance(exc, APIException) and isinstance(exc.detail, ErrorDetail):
        response.data.setdefault("code", exc.detail.code)
    return response
