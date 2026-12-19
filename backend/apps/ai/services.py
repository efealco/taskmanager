"""Single service layer for every Claude call.

All features go through `AIService`, which owns the model, effort, retry policy, error
mapping and the `AIRequestLog` row written for each call. Tests inject a fake client with
`set_client()`; production builds the real SDK client lazily from settings.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import anthropic
from django.conf import settings

from .exceptions import (
    AIError,
    AIRateLimitedError,
    AIRefusalError,
    AITruncatedError,
    AIUnavailableError,
    AIUpstreamUnreachableError,
)
from .models import AIRequestLog

logger = logging.getLogger(__name__)

_state: dict[str, Any] = {"override": None, "sdk": None}


def set_client(client: Any) -> None:
    """Inject a client (tests). Pass None to return to settings-driven behaviour."""
    _state["override"] = client


def is_configured() -> bool:
    return _state["override"] is not None or bool(settings.ANTHROPIC_API_KEY)


def _sdk_client() -> anthropic.Anthropic:
    if _state["sdk"] is None:
        _state["sdk"] = anthropic.Anthropic(
            api_key=settings.ANTHROPIC_API_KEY,
            timeout=settings.ANTHROPIC_TIMEOUT_SECONDS,
            max_retries=settings.ANTHROPIC_MAX_RETRIES,
        )
    return _state["sdk"]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @classmethod
    def from_message(cls, message: Any) -> Usage:
        u = getattr(message, "usage", None)
        if u is None:
            return cls()
        return cls(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        )

    def as_dict(self) -> dict[str, int]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
        }


@dataclass
class CallContext:
    feature: str
    project: Any = None
    user: Any = None
    started: float = field(default_factory=time.monotonic)


class AIService:
    def __init__(self, client: Any, model: str | None = None, effort: str | None = None):
        self.client = client
        self.model = model or settings.ANTHROPIC_MODEL
        self.effort = effort or settings.ANTHROPIC_EFFORT

    # ── Logging and error mapping ───────────────────────────────────────────
    def _log(
        self,
        ctx: CallContext,
        *,
        outcome: str,
        message: Any = None,
        usage: Usage | None = None,
        stop_reason: str = "",
        error_type: str = "",
    ) -> None:
        usage = usage or Usage()
        try:
            AIRequestLog.objects.create(
                feature=ctx.feature,
                model=self.model,
                effort=self.effort,
                outcome=outcome,
                stop_reason=stop_reason or getattr(message, "stop_reason", "") or "",
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
                latency_ms=int((time.monotonic() - ctx.started) * 1000),
                error_type=error_type,
                project=ctx.project,
                user=ctx.user,
            )
        except Exception:  # observability must never break the user's request
            logger.exception("Failed to write AIRequestLog")

    @staticmethod
    def map_sdk_error(exc: Exception) -> AIError:
        if isinstance(exc, anthropic.RateLimitError):
            return AIRateLimitedError()
        if isinstance(exc, anthropic.APIConnectionError):  # includes APITimeoutError
            return AIUpstreamUnreachableError()
        if isinstance(exc, anthropic.APIStatusError):
            err = AIError(detail=f"The AI service returned HTTP {exc.status_code}.", code="ai_upstream_error")
            err.status_code = 502
            return err
        return AIError()

    @contextmanager
    def _guard(self, ctx: CallContext) -> Iterator[None]:
        """Turn SDK exceptions into AIError and log failures. Use around every SDK call."""
        try:
            yield
        except anthropic.APIError as exc:
            self._log(ctx, outcome=AIRequestLog.Outcome.ERROR, error_type=type(exc).__name__)
            raise self.map_sdk_error(exc) from exc

    def _check_stop(self, ctx: CallContext, message: Any, usage: Usage) -> None:
        stop = getattr(message, "stop_reason", None)
        if stop == "refusal":
            self._log(ctx, outcome=AIRequestLog.Outcome.REFUSAL, message=message, usage=usage)
            raise AIRefusalError()
        if stop == "max_tokens":
            self._log(ctx, outcome=AIRequestLog.Outcome.TRUNCATED, message=message, usage=usage)
            raise AITruncatedError()

    # ── Public API ──────────────────────────────────────────────────────────
    def create(
        self,
        *,
        feature: str,
        max_tokens: int,
        messages: list,
        system: str | None = None,
        tools: list | None = None,
        project: Any = None,
        user: Any = None,
    ) -> Any:
        """Non-streaming call used by the triage tool loop. Returns the raw Message."""
        ctx = CallContext(feature=feature, project=project, user=user)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            "output_config": {"effort": self.effort},
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools
        with self._guard(ctx):
            message = self.client.messages.create(**kwargs)
        usage = Usage.from_message(message)
        self._log(ctx, outcome=AIRequestLog.Outcome.OK, message=message, usage=usage)
        return message

    def parse(
        self,
        *,
        feature: str,
        output_format: type,
        max_tokens: int,
        messages: list,
        system: str | None = None,
        project: Any = None,
        user: Any = None,
    ) -> Any:
        """Structured output. Returns the parsed Pydantic instance; raises on refusal or truncation."""
        ctx = CallContext(feature=feature, project=project, user=user)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            "output_format": output_format,
            "output_config": {"effort": self.effort},
        }
        if system:
            kwargs["system"] = system
        with self._guard(ctx):
            message = self.client.messages.parse(**kwargs)
        usage = Usage.from_message(message)
        self._check_stop(ctx, message, usage)
        parsed = getattr(message, "parsed_output", None)
        if parsed is None:
            self._log(
                ctx, outcome=AIRequestLog.Outcome.ERROR, message=message, usage=usage, error_type="no_parsed_output"
            )
            raise AIError(detail="The AI response did not match the expected format.", code="ai_bad_output")
        self._log(ctx, outcome=AIRequestLog.Outcome.OK, message=message, usage=usage)
        return parsed

    @contextmanager
    def stream_text(
        self,
        *,
        feature: str,
        max_tokens: int,
        messages: list,
        system: str | None = None,
        project: Any = None,
        user: Any = None,
    ) -> Iterator[tuple[Iterator[str], Callable[[], Usage]]]:
        """Yield (text_iterator, finish) where finish() logs the call and returns its Usage."""
        ctx = CallContext(feature=feature, project=project, user=user)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            "output_config": {"effort": self.effort},
        }
        if system:
            kwargs["system"] = system
        state: dict[str, Any] = {}

        def text_iter(stream: Any) -> Iterator[str]:
            yield from stream.text_stream
            state["message"] = stream.get_final_message()

        def finish() -> Usage:
            message = state.get("message")
            if message is None:
                self._log(ctx, outcome=AIRequestLog.Outcome.ERROR, error_type="incomplete_stream")
                return Usage()
            usage = Usage.from_message(message)
            self._check_stop(ctx, message, usage)
            self._log(ctx, outcome=AIRequestLog.Outcome.OK, message=message, usage=usage)
            return usage

        with self._guard(ctx):
            with self.client.messages.stream(**kwargs) as stream:
                yield text_iter(stream), finish


def get_service() -> AIService:
    """Return a configured service or raise AIUnavailableError (-> HTTP 503)."""
    if not is_configured():
        raise AIUnavailableError()
    override = _state["override"]
    client = override if override is not None else _sdk_client()
    return AIService(client)
