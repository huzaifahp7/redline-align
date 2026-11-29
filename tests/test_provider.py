import json

import httpx
import pytest

from redline_align.providers import OpenRouterClient, ProviderError


def response(content='{"ok":true}'):
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"total_tokens": 9},
    }


def test_cache_repeats_and_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-secret-never-log")
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        assert request.url.path == "/api/v1/chat/completions"
        return httpx.Response(200, json=response())

    with OpenRouterClient(
        cache_dir=tmp_path / "cache",
        env_file=tmp_path / "absent",
        transport=httpx.MockTransport(handler),
    ) as client:
        args = dict(model="fixture/model", messages=[{"role": "user", "content": "Fixture"}])
        first = client.complete_json(**args, request_id="repeat-1")
        cached = client.complete_json(**args, request_id="repeat-1")
        second = client.complete_json(**args, request_id="repeat-2")
    assert len(requests) == 2
    assert first["content"] == cached["content"]
    assert cached["cached"] is True
    assert first["request_hash"] != second["request_hash"]
    assert requests[0]["provider"] == {"allow_fallbacks": False, "require_parameters": True}
    for path in tmp_path.rglob("*.json"):
        assert "test-secret-never-log" not in path.read_text()


def test_malformed_success_is_saved_and_never_silently_retried(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response("not JSON"))

    with OpenRouterClient(
        cache_dir=tmp_path, env_file=tmp_path / "absent", transport=httpx.MockTransport(handler)
    ) as client:
        for _ in range(2):
            with pytest.raises(ProviderError, match="malformed"):
                client.complete_json(
                    model="fixture/model",
                    messages=[{"role": "user", "content": "Fixture"}],
                    request_id="same",
                )
    assert len(calls) == 1
    assert len(list(tmp_path.rglob("response.json"))) == 1


def test_retry_budget_persists_across_process_restarts(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    monkeypatch.setattr("redline_align.providers.time.sleep", lambda _: None)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503, json={"error": "temporary"})

    for _ in range(2):
        with OpenRouterClient(
            cache_dir=tmp_path, env_file=tmp_path / "absent", transport=httpx.MockTransport(handler)
        ) as client:
            with pytest.raises(ProviderError):
                client.complete_json(
                    model="fixture/model",
                    messages=[{"role": "user", "content": "Fixture"}],
                    request_id="same",
                )
    assert len(calls) == 3


def test_public_catalog_does_not_send_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")

    def handler(request):
        assert "authorization" not in request.headers
        assert request.url.path == "/api/v1/models"
        return httpx.Response(200, json={"data": [{"id": "fixture"}]})

    with OpenRouterClient(
        cache_dir=tmp_path, env_file=tmp_path / "absent", transport=httpx.MockTransport(handler)
    ) as client:
        assert client.catalog() == [{"id": "fixture"}]
