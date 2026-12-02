import json
from threading import Event
from time import monotonic

import pytest

from ml.engine import report_llm_provider as provider


def _generate(*, model=provider.DEFAULT_MODEL, facts=None):
    return provider.generate_structured(
        instructions="저장된 근거만 사용", facts={"count": 2} if facts is None else facts,
        schema={
            "type": "object", "properties": {"summary": {"type": "string"}},
            "required": ["summary"], "additionalProperties": False,
        },
        model=model, api_key="test-token",
    )


def _envelope(*, text='{"summary":"두 건의 보수 검토"}'):
    return {
        "model": "gpt-6.2-sol",
        "status": "completed",
        "service_tier": "default",
        "error": None,
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "role": "assistant", "status": "completed",
             "content": [{"type": "output_text", "text": text}]},
        ],
        "usage": {
            "input_tokens": 1_000, "output_tokens": 200,
            "input_tokens_details": {"cached_tokens": 400, "cache_write_tokens": 100},
        },
    }


def _ok(envelope=None):
    return provider._HttpResult(200, body=json.dumps(_envelope() if envelope is None else envelope).encode())


def test_responses_request_and_actual_model_usage(monkeypatch):
    def send(body, api_key, deadline):
        request = json.loads(body)
        assert api_key == "test-token"
        assert 0 < deadline - monotonic() <= 18
        assert request["model"] == "gpt-6.2-sol"
        assert request["instructions"] == "저장된 근거만 사용"
        assert json.loads(request["input"]) == {"count": 2}
        assert request["store"] is False
        assert request["service_tier"] == "default"
        assert request["reasoning"] == {"effort": "low"}
        assert request["max_output_tokens"] == 1_800
        format_config = request["text"]["format"]
        assert format_config["type"] == "json_schema"
        assert format_config["strict"] is True
        assert format_config["schema"]["additionalProperties"] is False
        return _ok()

    monkeypatch.setattr(provider, "_send", send)
    result = _generate()
    assert result.output == {"summary": "두 건의 보수 검토"}
    assert result.model == "gpt-6.2-sol"
    assert (result.input_tokens, result.cached_input_tokens, result.output_tokens) == (1_000, 400, 200)
    assert result.estimated_cost_usd == pytest.approx(0.00329)
    assert result.attempts == 1
    assert result.elapsed_ms >= 0


@pytest.mark.parametrize("facts", [{"field": "한" * 16_384}, {"field": float("nan")}])
def test_rejects_unserializable_or_oversized_input_before_network(monkeypatch, facts):
    monkeypatch.setattr(provider, "_send", lambda *_: pytest.fail("Unexpected request"))
    with pytest.raises(provider.ProviderError, match="^api_error$"):
        _generate(facts=facts)


def test_reviewed_model_is_required_before_network(monkeypatch):
    monkeypatch.setattr(provider, "_send", lambda *_: pytest.fail("Unexpected request"))
    with pytest.raises(provider.ProviderError, match="^api_error$"):
        _generate(model="gpt-6.2-sol-2026-10-01")


@pytest.mark.parametrize("model", ["gpt-6.2-sol-2026-10-01", "gpt-6.2-astra", "unrelated-private-value", None])
def test_rejects_unreviewed_response_model_before_exporting_metadata(monkeypatch, model):
    response = _envelope()
    response["model"] = model
    monkeypatch.setattr(provider, "_send", lambda *_: _ok(response))
    with pytest.raises(provider.ProviderError, match="^output_invalid$") as exc:
        _generate()
    assert exc.value.model is None
    assert exc.value.estimated_cost_usd is None


@pytest.mark.parametrize(
    ("status", "retry_after", "expected_reason", "attempts"),
    [(401, None, "api_error", 1), (302, None, "api_error", 1), (500, None, "api_error", 1),
     (503, "1", "api_error", 1), (429, None, "rate_limit", 1), (429, "10", "rate_limit", 1),
     (429, "1", "rate_limit", 2)],
)
def test_retries_only_bounded_rate_limit(monkeypatch, status, retry_after, expected_reason, attempts):
    waits = []
    monkeypatch.setattr(provider, "sleep", waits.append)
    monkeypatch.setattr(provider, "_send", lambda *_: provider._HttpResult(status, retry_after))
    with pytest.raises(provider.ProviderError, match=f"^{expected_reason}$") as exc:
        _generate()
    assert exc.value.attempts == attempts
    assert waits == ([1.0] if attempts == 2 else [])


def test_rate_limit_retry_uses_same_deadline_and_can_succeed(monkeypatch):
    deadlines = []

    def send(body, key, deadline):
        deadlines.append(deadline)
        return provider._HttpResult(429, "1") if len(deadlines) == 1 else _ok()

    monkeypatch.setattr(provider, "_send", send)
    monkeypatch.setattr(provider, "sleep", lambda _: None)
    assert _generate().attempts == 2
    assert len(deadlines) == 2 and deadlines[0] == deadlines[1]


def test_rate_limit_retry_skipped_if_delay_exceeds_deadline(monkeypatch):
    monkeypatch.setattr(provider, "_DEADLINE_SECONDS", 0.25)
    monkeypatch.setattr(provider, "sleep", lambda _: pytest.fail("Unexpected sleep"))
    monkeypatch.setattr(provider, "_send", lambda *_: provider._HttpResult(429, "1"))
    with pytest.raises(provider.ProviderError, match="^rate_limit$") as exc:
        _generate()
    assert exc.value.attempts == 1


@pytest.mark.parametrize(
    "kind", ["incomplete", "refusal", "invalid_json", "non_object", "duplicate_key", "nonfinite", "overflow"],
)
def test_rejects_bad_outputs_and_preserves_sanitized_usage(monkeypatch, kind):
    response = _envelope()
    content = response["output"][1]["content"][0]
    if kind == "incomplete":
        response["status"] = "incomplete"
    elif kind == "refusal":
        content.update(type="refusal", refusal="private data")
    else:
        content["text"] = {
            "invalid_json": "private data", "non_object": "[]",
            "duplicate_key": '{"summary":"private data","summary":"two"}', "nonfinite": '{"value": NaN}',
            "overflow": '{"value": 1e999}',
        }[kind]
    monkeypatch.setattr(provider, "_send", lambda *_: _ok(response))
    with pytest.raises(provider.ProviderError, match="^output_invalid$") as exc:
        _generate()
    assert exc.value.model == response["model"]
    assert exc.value.attempts == 1
    assert exc.value.input_tokens == 1_000
    assert exc.value.output_tokens == 200
    assert exc.value.estimated_cost_usd == pytest.approx(0.00329)


@pytest.mark.parametrize(("input_tokens", "expected"), [(272_000, 0.54529), (272_001, 1.089584)])
def test_estimated_cost_uses_long_context_threshold(monkeypatch, input_tokens, expected):
    response = _envelope()
    response["usage"]["input_tokens"] = input_tokens
    monkeypatch.setattr(provider, "_send", lambda *_: _ok(response))
    assert _generate().estimated_cost_usd == pytest.approx(expected)


@pytest.mark.parametrize(
    "usage",
    [None, {}, {"input_tokens": False, "output_tokens": 3},
     {"input_tokens": 10, "output_tokens": 3, "input_tokens_details": {"cached_tokens": 20}}],
)
def test_incomplete_or_bad_usage_has_no_price_estimate(monkeypatch, usage):
    response = _envelope()
    response["usage"] = usage
    monkeypatch.setattr(provider, "_send", lambda *_: _ok(response))
    assert _generate().estimated_cost_usd is None


class _Socket:
    def __init__(self):
        self.closed = Event()

    def settimeout(self, timeout):
        assert timeout > 0

    def shutdown(self, how):
        self.closed.set()


class _Response:
    def __init__(self, body, length):
        self.body = body
        self.status = 200
        self.length = length
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def isclosed(self):
        return self.closed

    def read1(self, size):
        chunk, self.body = self.body[:size], self.body[size:]
        if self.length is not None:
            self.length -= len(chunk)
        if not self.body:
            self.closed = True
        return chunk


def test_transport_uses_official_tls_host_and_rejects_oversized_chunked_response(monkeypatch):
    fake_response = _Response(b"a" * (provider._MAX_RESPONSE_BYTES + 1), None)

    class Connection:
        def __init__(self, host, *, timeout):
            assert host == "api.openai.com"
            assert timeout <= provider._SOCKET_TIMEOUT_SECONDS
            self.sock = _Socket()

        def connect(self):
            pass

        def request(self, method, path, *, body, headers):
            assert method == "POST"
            assert path == "/v1/responses"
            assert headers["Authorization"] == "Bearer test-token"

        def getresponse(self):
            return fake_response

        def close(self):
            pass

    monkeypatch.setenv("OPENAI_BASE_URL", "https://invalid.example")
    monkeypatch.setenv("HTTPS_PROXY", "https://invalid.example")
    monkeypatch.setattr(provider, "HTTPSConnection", Connection)
    with pytest.raises(provider.ProviderError, match="^output_invalid$"):
        _generate()

    fake_response = _Response(_ok().body, len(_ok().body))
    assert _generate().output == {"summary": "두 건의 보수 검토"}

    fake_response = _Response(_ok().body, len(_ok().body) + 1)
    with pytest.raises(provider.ProviderError, match="^output_invalid$"):
        _generate()


def test_wall_clock_deadline_interrupts_stalled_http_header(monkeypatch):
    sock = _Socket()
    finished = Event()

    class Connection:
        def __init__(self, *_, **__):
            self.sock = sock

        def connect(self):
            pass

        def request(self, *_, **__):
            pass

        def getresponse(self):
            sock.closed.wait(2)
            raise OSError("private remote failure")

        def close(self):
            finished.set()

    monkeypatch.setattr(provider, "_DEADLINE_SECONDS", 0.08)
    monkeypatch.setattr(provider, "HTTPSConnection", Connection)
    started = monotonic()
    with pytest.raises(provider.ProviderError, match="^timeout$") as exc:
        _generate()
    assert exc.value.attempts == 1
    assert monotonic() - started < 1
    assert sock.closed.is_set()
    assert finished.wait(1)
