"""API-facing errors for the AI layer. Each maps to a clean DRF error response."""

from rest_framework import status
from rest_framework.exceptions import APIException


class AIError(APIException):
    status_code: int = status.HTTP_502_BAD_GATEWAY
    default_detail = "The AI service returned an error."
    default_code = "ai_error"


class AIUnavailableError(AIError):
    status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "AI features are not configured on this server (ANTHROPIC_API_KEY is not set)."
    default_code = "ai_unavailable"


class AIRateLimitedError(AIError):
    status_code: int = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "The AI service is rate limiting requests. Try again shortly."
    default_code = "ai_rate_limited"


class AIUpstreamUnreachableError(AIError):
    status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Could not reach the AI service."
    default_code = "ai_unreachable"


class AIRefusalError(AIError):
    status_code: int = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "The model declined to answer this request."
    default_code = "ai_refusal"


class AITruncatedError(AIError):
    status_code: int = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "The model's answer was cut off before it finished. Try a shorter request."
    default_code = "ai_truncated"
