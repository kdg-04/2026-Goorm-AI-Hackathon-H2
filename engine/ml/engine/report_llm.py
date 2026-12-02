"""Opt-in narration with a bounded in-process cache and a fail-closed result."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import Future, TimeoutError
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from threading import Lock
from time import monotonic
from typing import Any

from ml.engine.report_llm_grounding import prepare_grounding, validate_selection
from ml.engine.report_llm_provider import DEFAULT_MODEL, ProviderError, generate_structured


KEY_ENV = "CITYFLOW_OPENAI_API_KEY"
MODEL_ENV = "CITYFLOW_REPORT_LLM_MODEL"
_CACHE_TTL_SECONDS = 600
_CACHE_MAX_ENTRIES = 128
_MAX_INFLIGHT = 8
_WAIT_SECONDS = 19.0
_LOCK = Lock()
_CACHE: OrderedDict[str, tuple[float, dict, dict]] = OrderedDict()
_PENDING: dict[str, Future] = {}


def clear_report_llm_cache() -> None:
    """Discard completed cache entries, leaving in-flight work intact."""
    with _LOCK:
        _CACHE.clear()


def template_generation() -> dict[str, Any]:
    return {
        "mode": "TEMPLATE", "model": None, "requested_model": None, "provider": None,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "validation": "NOT_REQUESTED", "fallback_reason": None, "elapsed_ms": 0,
        "provider_elapsed_ms": None, "input_tokens": None, "output_tokens": None,
        "cached_input_tokens": None, "estimated_cost_usd": None, "attempts": 0,
        "cache_hit": False, "scope": None,
    }


def _elapsed(start: float) -> int:
    return round((monotonic() - start) * 1000)


def _fallback(model: str, reason: str, start: float, result: Any = None) -> tuple[None, dict]:
    return None, {
        **template_generation(), "mode": "FALLBACK", "requested_model": model,
        "provider": "openai", "fallback_reason": reason, "elapsed_ms": _elapsed(start),
        "validation": "FAIL" if reason in ("invalid_input", "output_invalid") else "NOT_EVALUATED",
        **_measurements(result),
    }


def _measurements(result: Any) -> dict:
    return {
        "model": getattr(result, "model", None),
        "provider_elapsed_ms": getattr(result, "elapsed_ms", None),
        "input_tokens": getattr(result, "input_tokens", None),
        "output_tokens": getattr(result, "output_tokens", None),
        "cached_input_tokens": getattr(result, "cached_input_tokens", None),
        "estimated_cost_usd": getattr(result, "estimated_cost_usd", None),
        "attempts": getattr(result, "attempts", 0) or 0,
    }


def _generate(grounding: Any, model: str, api_key: str, start: float) -> tuple[dict | None, dict]:
    try:
        response = generate_structured(instructions=grounding.instructions, facts=grounding.facts,
                                       schema=grounding.schema, model=model, api_key=api_key)
    except ProviderError as exc:
        return _fallback(model, exc.reason, start, exc)
    try:
        narrative = validate_selection(grounding, response.output)
    except ValueError:
        return _fallback(model, "output_invalid", start, response)
    return narrative, {
        **template_generation(), "mode": "LLM", "requested_model": model, "provider": "openai",
        "validation": "PASS", "elapsed_ms": _elapsed(start), "scope": "narrative_only",
        **_measurements(response),
    }


def _cache_key(kind: str, body: dict, grounding: Any, model: str, api_key: str) -> str | None:
    try:
        serialized = json.dumps(
            [kind, body, grounding.instructions, grounding.facts, grounding.schema, model],
            sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
        ).encode()
    except (TypeError, ValueError, RecursionError):
        # Renderable legacy objects can opt in, but don't share or cache them
        # without a canonical snapshot representation.
        return None
    return sha256(sha256(api_key.encode()).digest() + serialized).hexdigest()


def _reuse(result: tuple[dict | None, dict], start: float) -> tuple[dict | None, dict]:
    narrative, metadata = result
    return deepcopy(narrative), {
        **metadata, "cache_hit": True, "elapsed_ms": _elapsed(start), "provider_elapsed_ms": 0,
        "attempts": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0,
        "estimated_cost_usd": 0.0,
    }


def generate_report_narrative(*, kind: str, body: dict) -> tuple[dict | None, dict]:
    start = monotonic()
    model = os.environ.get(MODEL_ENV, DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if model != DEFAULT_MODEL:
        return _fallback(DEFAULT_MODEL, "unsupported_model", start)
    api_key = os.environ.get(KEY_ENV, "").strip()
    if not api_key:
        return _fallback(model, "missing_api_key", start)
    try:
        grounding = prepare_grounding(kind=kind, body=body)
    except (TypeError, ValueError, OverflowError):
        return _fallback(model, "invalid_input", start)
    key = _cache_key(kind, body, grounding, model, api_key)
    if key is None:
        try:
            return _generate(grounding, model, api_key, start)
        except Exception:
            return _fallback(model, "internal_error", start)

    with _LOCK:
        cached = _CACHE.get(key)
        if cached and cached[0] > monotonic():
            _CACHE.move_to_end(key)
            return _reuse(cached[1:], start)
        _CACHE.pop(key, None)
        pending = _PENDING.get(key)
        leader = pending is None
        if leader:
            if len(_PENDING) >= _MAX_INFLIGHT:
                return _fallback(model, "busy", start)
            pending = _PENDING[key] = Future()
    if not leader:
        try:
            return _reuse(pending.result(timeout=max(0, _WAIT_SECONDS - (monotonic() - start))), start)
        except TimeoutError:
            return _fallback(model, "timeout", start)

    result = None
    try:
        result = _generate(grounding, model, api_key, start)
    except Exception:
        # Report rendering must survive an unexpected provider/validation bug.
        # Avoid interpolating arbitrary exception content from the network.
        result = _fallback(model, "internal_error", start)
    finally:
        with _LOCK:
            _PENDING.pop(key, None)
            if result is not None:
                if result[0] is not None:
                    _CACHE[key] = (monotonic() + _CACHE_TTL_SECONDS, *deepcopy(result))
                    if len(_CACHE) > _CACHE_MAX_ENTRIES:
                        _CACHE.popitem(last=False)
                pending.set_result(deepcopy(result))
            else:
                pending.cancel()
    return result
