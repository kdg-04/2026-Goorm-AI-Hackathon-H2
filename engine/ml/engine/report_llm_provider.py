"""Minimal OpenAI Responses API transport for CityFlow report drafts."""

from __future__ import annotations

from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
import json
from math import isfinite
import re
from queue import Empty, SimpleQueue
from socket import SHUT_RDWR, socket
from threading import BoundedSemaphore, Thread
from time import monotonic, sleep
from typing import Any, Literal, TypedDict, Unpack

DEFAULT_MODEL = "gpt-6.2-sol"

_API_HOST = "api.openai.com"
_API_PATH = "/v1/responses"
_DEADLINE_SECONDS = 18.0
_SOCKET_TIMEOUT_SECONDS = 12.0
_MAX_REQUEST_BYTES = 16_384
_MAX_RESPONSE_BYTES = 65_536
_MAX_OUTPUT_TOKENS = 1_800
_MAX_ATTEMPTS = 2
_MAX_RETRY_DELAY_SECONDS = 2
_TRANSPORT_SLOTS = BoundedSemaphore(8)

Reason = Literal["api_error", "rate_limit", "timeout", "output_invalid"]


class _ResponseMetadata(TypedDict, total=False):
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    estimated_cost_usd: float | None
    elapsed_ms: int
    attempts: int


class ProviderError(RuntimeError):
    def __init__(self, reason: Reason, **metadata: Unpack[_ResponseMetadata]) -> None:
        super().__init__(reason)
        self.reason = reason
        self.model = metadata.get("model")
        self.input_tokens = metadata.get("input_tokens")
        self.output_tokens = metadata.get("output_tokens")
        self.cached_input_tokens = metadata.get("cached_input_tokens")
        self.estimated_cost_usd = metadata.get("estimated_cost_usd")
        self.elapsed_ms = metadata.get("elapsed_ms")
        self.attempts = metadata.get("attempts")


@dataclass(frozen=True)
class ProviderResult:
    output: dict[str, Any]
    model: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    elapsed_ms: int
    attempts: int
    cached_input_tokens: int | None = None


@dataclass(frozen=True)
class _HttpResult:
    status: int
    retry_after: str | None = None
    body: bytes = b""


def generate_structured(
    *, instructions: str, facts: dict[str, Any], schema: dict[str, Any], model: str, api_key: str,
) -> ProviderResult:
    """Generate one JSON object with a bounded, non-streaming API request."""
    started = monotonic()
    deadline = started + _DEADLINE_SECONDS
    if model != DEFAULT_MODEL:
        raise ProviderError("api_error")
    try:
        payload = {
            "model": model,
            "instructions": instructions,
            "input": json.dumps(facts, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
            "store": False,
            "service_tier": "default",
            "reasoning": {"effort": "low"},
            "max_output_tokens": _MAX_OUTPUT_TOKENS,
            "text": {"format": {"type": "json_schema", "name": "cityflow_report", "strict": True, "schema": schema}},
        }
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise ProviderError("api_error") from None
    if len(body) > _MAX_REQUEST_BYTES:
        raise ProviderError("api_error")

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            response = _send(body, api_key, deadline)
        except ProviderError as error:
            raise ProviderError(error.reason, attempts=attempt, elapsed_ms=_elapsed_ms(started)) from None
        if response.status == 200:
            return _parse_response(response.body, started, attempt)
        if response.status != 429:
            raise ProviderError("api_error", attempts=attempt, elapsed_ms=_elapsed_ms(started))
        wait = _retry_delay(response.retry_after)
        if attempt == _MAX_ATTEMPTS or wait is None or wait >= deadline - monotonic():
            raise ProviderError("rate_limit", attempts=attempt, elapsed_ms=_elapsed_ms(started))
        sleep(wait)
    raise ProviderError("rate_limit")


def _retry_delay(header: str | None) -> float | None:
    # Retry a rejected request only when OpenAI gives a bounded delay in seconds.
    if header is None or re.fullmatch(r"[0-9]{1,3}", header) is None:
        return None
    delay = int(header)
    return float(max(delay, 1)) if delay <= _MAX_RETRY_DELAY_SECONDS else None


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ProviderError("timeout")
    return remaining


def _elapsed_ms(started: float) -> int:
    return int((monotonic() - started) * 1_000)


def _send(body: bytes, api_key: str, deadline: float) -> _HttpResult:
    # DNS and a slowly delivered HTTP header can outlive a socket inactivity timeout.
    # Waiting separately gives the caller a wall-clock deadline in both cases.
    if not _TRANSPORT_SLOTS.acquire(timeout=_remaining(deadline)):
        raise ProviderError("timeout")
    result: SimpleQueue[_HttpResult | Reason] = SimpleQueue()
    connected: SimpleQueue[socket] = SimpleQueue()

    def exchange() -> None:
        try:
            result.put(_exchange(body, api_key, deadline, connected))
        except ProviderError as error:
            result.put(error.reason)
        except TimeoutError:
            result.put("timeout")
        except (OSError, HTTPException, ValueError):
            result.put("api_error")
        finally:
            _TRANSPORT_SLOTS.release()

    worker = Thread(target=exchange, name="cityflow-report-response", daemon=True)
    try:
        worker.start()
    except RuntimeError:
        _TRANSPORT_SLOTS.release()
        raise ProviderError("api_error") from None
    try:
        response = result.get(timeout=_remaining(deadline))
    except (Empty, ProviderError):
        # Interrupt an in-flight HTTP read or write once the caller's budget expires.
        try:
            connected.get_nowait().shutdown(SHUT_RDWR)
        except (Empty, OSError):
            pass
        raise ProviderError("timeout") from None
    if isinstance(response, str):
        raise ProviderError(response)
    return response


def _exchange(body: bytes, api_key: str, deadline: float, connected: SimpleQueue[socket]) -> _HttpResult:
    # HTTPSConnection verifies TLS and does not follow redirects or use ambient proxies.
    conn = HTTPSConnection(_API_HOST, timeout=min(_SOCKET_TIMEOUT_SECONDS, _remaining(deadline)))
    try:
        conn.connect()
        if conn.sock is None:
            raise ProviderError("api_error")
        sock = conn.sock
        connected.put(sock)
        sock.settimeout(min(_SOCKET_TIMEOUT_SECONDS, _remaining(deadline)))
        conn.request("POST", _API_PATH, body=body, headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        sock.settimeout(min(_SOCKET_TIMEOUT_SECONDS, _remaining(deadline)))
        with conn.getresponse() as response:
            if response.status != 200:
                retry_after = response.getheader("Retry-After") if response.status == 429 else None
                return _HttpResult(status=response.status, retry_after=retry_after)
            if response.length is not None and response.length > _MAX_RESPONSE_BYTES:
                raise ProviderError("output_invalid")
            content = bytearray()
            while not response.isclosed():
                sock.settimeout(min(_SOCKET_TIMEOUT_SECONDS, _remaining(deadline)))
                chunk = response.read1(min(8_192, _MAX_RESPONSE_BYTES + 1 - len(content)))
                if not chunk:
                    break
                content.extend(chunk)
                if len(content) > _MAX_RESPONSE_BYTES:
                    raise ProviderError("output_invalid")
            if response.length not in (0, None):
                raise ProviderError("output_invalid")
            return _HttpResult(status=response.status, body=bytes(content))
    finally:
        conn.close()


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _token_count(value: Any) -> int | None:
    return value if type(value) is int and 0 <= value <= 1_050_000 else None


def _strict_json(value: bytes | str) -> Any:
    def reject_constant(_: str) -> None:
        raise ValueError

    def unique_object(entries: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(entries)
        if len(obj) != len(entries):
            raise ValueError
        return obj

    def finite_number(text: str) -> float:
        number = float(text)
        if not isfinite(number):
            raise ValueError
        return number

    return json.loads(value, parse_constant=reject_constant, parse_float=finite_number, object_pairs_hook=unique_object)


def _parse_response(body: bytes, started: float, attempts: int) -> ProviderResult:
    timing = {"elapsed_ms": _elapsed_ms(started), "attempts": attempts}
    if len(body) > _MAX_RESPONSE_BYTES:
        raise ProviderError("output_invalid", **timing)
    try:
        response = _strict_json(body)
    except (ValueError, RecursionError):
        raise ProviderError("output_invalid", **timing) from None
    if not isinstance(response, dict):
        raise ProviderError("output_invalid", **timing)

    model = response.get("model")
    if model != DEFAULT_MODEL:
        model = None
    usage = _object(response.get("usage"))
    input_tokens = _token_count(usage.get("input_tokens"))
    output_tokens = _token_count(usage.get("output_tokens"))
    details = _object(usage.get("input_tokens_details"))
    cached_tokens = _token_count(details.get("cached_tokens"))
    cost = _estimate_cost(response, model, input_tokens, output_tokens, details)
    try:
        output = _response_output(response)
        if model is None:
            raise ProviderError("output_invalid")
    except (ProviderError, ValueError, RecursionError) as error:
        reason = error.reason if isinstance(error, ProviderError) else "output_invalid"
        raise ProviderError(
            reason, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
            cached_input_tokens=cached_tokens, estimated_cost_usd=cost, **timing,
        ) from None
    return ProviderResult(
        output=output, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
        estimated_cost_usd=cost, elapsed_ms=_elapsed_ms(started),
        attempts=attempts, cached_input_tokens=cached_tokens,
    )


def _response_output(response: dict[str, Any]) -> dict[str, Any]:
    if response.get("status") == "failed":
        raise ProviderError("api_error")
    if response.get("status") != "completed" or response.get("error") is not None:
        raise ProviderError("output_invalid")
    items = response.get("output")
    if not isinstance(items, list) or any(
        _object(item).get("type") not in ("reasoning", "message") for item in items
    ):
        raise ProviderError("output_invalid")
    messages = [item for item in items if item["type"] == "message"]
    if len(messages) != 1 or messages[0].get("role") != "assistant" or messages[0].get("status") != "completed":
        raise ProviderError("output_invalid")
    content = messages[0].get("content")
    if not isinstance(content, list) or len(content) != 1:
        raise ProviderError("output_invalid")
    item = _object(content[0])
    if item.get("type") != "output_text" or not isinstance(item.get("text"), str):
        raise ProviderError("output_invalid")
    output = _strict_json(item["text"])
    if not isinstance(output, dict):
        raise ProviderError("output_invalid")
    return output


def _estimate_cost(
    response: dict[str, Any], model: str | None, input_tokens: int | None,
    output_tokens: int | None, details: dict[str, Any],
) -> float | None:
    if model is None or response.get("service_tier", "default") != "default":
        return None
    if input_tokens is None or output_tokens is None:
        return None
    cached = _token_count(details.get("cached_tokens", 0))
    written = _token_count(details.get("cache_write_tokens", 0))
    if cached is None or written is None or cached + written > input_tokens:
        return None
    # Standard USD per million tokens at the default 30-minute cache retention.
    # See https://developers.openai.com/api/docs/models/gpt-6.2-sol
    uncached_rate, cache_rate, write_rate, output_rate = 2.00, 0.10, 2.50, 10.00
    if input_tokens > 272_000:
        uncached_rate *= 2
        cache_rate *= 2
        write_rate *= 2
        output_rate *= 1.5
    uncached = input_tokens - cached - written
    return (uncached * uncached_rate + cached * cache_rate + written * write_rate + output_tokens * output_rate) / 1_000_000
