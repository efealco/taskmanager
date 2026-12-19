"""Fake Anthropic client for tests. No network, no API key, deterministic output."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2


def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


def tool_use(name: str, tool_input: dict[str, Any], block_id: str = "toolu_1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=tool_input)


def message(
    content: list, stop_reason: str = "end_turn", parsed: Any = None, input_tokens: int = 100, output_tokens: int = 50
) -> SimpleNamespace:
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        parsed_output=parsed,
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
    )


def api_status_error(status: int) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(status, request=request)
    if status == 429:
        return anthropic.RateLimitError("rate limited", response=response, body=None)
    return anthropic.APIStatusError("upstream failure", response=response, body=None)


def connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))


class _FakeStream:
    def __init__(self, chunks: list[str], final: Any, error: Exception | None = None):
        self._chunks = chunks
        self._final = final
        self._error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    @property
    def text_stream(self) -> Iterator[str]:
        yield from self._chunks
        if self._error is not None:
            raise self._error

    def get_final_message(self) -> Any:
        return self._final


class FakeMessages:
    def __init__(self):
        self.create_queue: list[Any] = []
        self.parse_queue: list[Any] = []
        self.stream_chunks: list[str] = []
        self.stream_final: Any = None
        self.stream_error: Exception | None = None
        self.raise_on_call: Exception | None = None
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def _next(self, queue: list[Any], kind: str) -> Any:
        if self.raise_on_call is not None:
            raise self.raise_on_call
        if not queue:
            raise AssertionError(f"No queued {kind} response")
        return queue.pop(0)

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(("create", kwargs))
        return self._next(self.create_queue, "create")

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(("parse", kwargs))
        return self._next(self.parse_queue, "parse")

    def stream(self, **kwargs: Any) -> _FakeStream:
        self.calls.append(("stream", kwargs))
        if self.raise_on_call is not None:
            raise self.raise_on_call
        return _FakeStream(self.stream_chunks, self.stream_final, self.stream_error)


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()
