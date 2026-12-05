"""OpenRouter requests with retry limits, saved attempts and cached responses."""

import json
import os
import time
from pathlib import Path
from threading import Event
from typing import Any

import httpx
from dotenv import load_dotenv

from redline_align.artifacts import canonical_json, digest, write_json
from redline_align.budget import BudgetExceeded, RequestBudget

API_BASE = "https://openrouter.ai/api/v1"


class ProviderError(RuntimeError):
    """Report provider failures without exposing credentials or response bodies."""


class ProviderHTTPError(ProviderError):
    """Non-retryable request/authentication error with a safe status code."""

    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"OpenRouter returned HTTP {status_code}")


class ProviderTransportError(ProviderError):
    """A transport interruption requiring a batch stop with billing left unsettled."""


def api_key_available(env_file: Path) -> bool:
    """Load only the requested dotenv file and report presence, never its value."""
    load_dotenv(env_file, override=False)
    return bool(os.getenv("OPENROUTER_API_KEY", "").strip())


def check_model_support(client, path: Path, models: dict, parameters: dict) -> None:
    """Check request parameters and authentication once per run."""
    if path.exists():
        return
    catalog = {model["id"]: model for model in client.catalog()}
    selected = {}
    for role, settings in parameters.items():
        model = catalog[models["roles"][role]]
        if (set(settings) | {"seed", "response_format"}) - set(model["supported_parameters"]):
            raise ValueError(f"Unsupported request parameters: {role}")
        selected[role] = model
    if not client.check_key():
        raise ProviderError("Authentication failed")
    write_json(path, selected)


class OpenRouterClient:
    """Use request locks to prevent duplicate cache writes.

    A distinct request_id is required for intentional repeated judgments. Timeouts
    may occur after provider billing, so each attempt is logged and retries are bounded.
    """

    def __init__(
        self,
        *,
        cache_dir: Path,
        env_file: Path,
        max_attempts: int = 3,
        timeout_seconds: float = 120,
        transport: httpx.BaseTransport | None = None,
        budget: RequestBudget | None = None,
        halt_on_transport_error: bool = False,
    ) -> None:
        if max_attempts < 1 or max_attempts > 3:
            raise ValueError("max_attempts must be between one and three")
        load_dotenv(env_file, override=False)
        self._key = os.getenv("OPENROUTER_API_KEY", "").strip()
        self.cache_dir = cache_dir
        self.max_attempts = max_attempts
        self.budget = budget
        self.halt_on_transport_error = halt_on_transport_error
        self._http = httpx.Client(
            base_url=API_BASE,
            timeout=timeout_seconds,
            transport=transport,
            follow_redirects=False,
        )

    def __enter__(self) -> "OpenRouterClient":
        return self

    def __exit__(self, *args: object) -> None:
        self._http.close()

    def catalog(self) -> list[dict]:
        """Read public model metadata without sending an API key."""
        try:
            response = self._http.get("/models")
            response.raise_for_status()
            return response.json()["data"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ProviderError("OpenRouter model catalog request failed") from exc

    def check_key(self) -> bool:
        """Check authentication and return a boolean."""
        if not self._key:
            return False
        try:
            response = self._http.get("/key", headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as exc:
            raise ProviderError("OpenRouter authentication check failed") from exc
        if response.status_code in {401, 403}:
            return False
        if response.status_code != 200:
            raise ProviderError(f"OpenRouter key-status HTTP {response.status_code}")
        return True

    def complete_json(
        self,
        *,
        model: str,
        messages: list[dict],
        request_id: str,
        parameters: dict[str, Any] | None = None,
    ) -> dict:
        """Make a billable JSON request, or replay its stored raw response.

        Malformed content is persisted and returned as an explicit failure, never
        silently repaired. Routing and parameter requirements are part of the cache key.
        """
        if not model or not request_id or not messages:
            raise ValueError("Explicit model, request_id, and messages are required")
        parameters = parameters or {}
        forbidden = {"model", "models", "messages", "provider", "stream", "response_format"}
        if forbidden.intersection(parameters):
            raise ValueError("Parameters cannot override model, messages, routing, or JSON mode")
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "response_format": {"type": "json_object"},
            "provider": {"allow_fallbacks": False, "require_parameters": True},
            **parameters,
        }
        if self.budget is not None:
            payload["provider"]["max_price"] = self.budget.max_price(model)
        request = {"endpoint": API_BASE, "request_id": request_id, "payload": payload}
        request_hash = digest(request)
        directory = self.cache_dir / request_hash
        response_path = directory / "response.json"
        if response_path.exists():
            return self._parse_response(json.loads(response_path.read_text()), request_hash, True)
        if not self._key:
            raise ProviderError("OPENROUTER_API_KEY is not configured")
        directory.mkdir(parents=True, exist_ok=True)
        lock = directory / "request.lock"
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise ProviderError(
                "Request is active or interrupted; inspect its cache before retrying"
            ) from exc
        os.close(descriptor)
        try:
            if response_path.exists():
                return self._parse_response(
                    json.loads(response_path.read_text()), request_hash, True
                )
            write_json(directory / "request.json", request)
            prior_attempts = len(list(directory.glob("attempt-*.json")))
            if prior_attempts >= self.max_attempts:
                raise ProviderError("Request exhausted its recorded attempt budget")
            for attempt in range(prior_attempts + 1, self.max_attempts + 1):
                attempt_id = f"{request_hash}/{attempt}"
                if self.budget is not None:
                    self.budget.reserve(attempt_id, payload)
                log: dict[str, Any] = {"attempt": attempt, "status": "dispatched"}
                write_json(directory / f"attempt-{attempt}.json", log)
                try:
                    response = self._http.post(
                        "/chat/completions",
                        json=payload,
                        headers={"Authorization": f"Bearer {self._key}"},
                    )
                except httpx.TransportError as exc:
                    log["status"] = "transport_failure"
                    log["error_type"] = type(exc).__name__
                    log["cause_type"] = type(exc.__cause__).__name__ if exc.__cause__ else None
                    write_json(directory / f"attempt-{attempt}.json", log)
                    if self.budget is not None:
                        self.budget.reconcile(attempt_id, None, status="transport_failure")
                    if self.halt_on_transport_error:
                        raise ProviderTransportError(
                            "Transport interrupted; preserve reservation and stop dispatch"
                        ) from exc
                else:
                    log["http_status"] = response.status_code
                    try:
                        raw = response.json()
                    except ValueError:
                        raw = {"unparsed_body": response.text}
                    log["response"] = raw
                    log["status"] = "received"
                    write_json(directory / f"attempt-{attempt}.json", log)
                    if self.budget is not None:
                        self.budget.reconcile(
                            attempt_id, raw, status=f"http_{response.status_code}"
                        )
                    if response.status_code == 200:
                        write_json(response_path, raw)
                        return self._parse_response(raw, request_hash, False)
                    if response.status_code != 429 and response.status_code < 500:
                        raise ProviderHTTPError(response.status_code)
                if attempt < self.max_attempts:
                    time.sleep(min(2**attempt, 8))
            raise ProviderError("OpenRouter request failed after bounded retries")
        finally:
            lock.unlink(missing_ok=True)

    @staticmethod
    def _parse_response(raw: dict, request_hash: str, cached: bool) -> dict:
        try:
            choice = raw["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise ValueError("Incomplete completion")
            content = json.loads(choice["message"]["content"])
            if not isinstance(content, dict):
                raise ValueError("Expected a JSON object")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(
                "Response is incomplete or malformed; raw attempt was preserved"
            ) from exc
        return {
            "content": content,
            "usage": raw.get("usage", {}),
            "provider": raw.get("provider"),
            "served_model": raw.get("model"),
            "response_id": raw.get("id"),
            "request_hash": request_hash,
            "cached": cached,
        }


class RequestStore:
    """One immutable task file per logical call; no retries based on its verdict."""

    def __init__(self, output: Path, client, models: dict, config: dict):
        self.output, self.client, self.models, self.config = output, client, models, config
        self.halted = Event()

    def request(
        self, request_id: str, role: str, schema, prompt: str, local: dict, seed: int
    ) -> dict:
        if self.halted.is_set():
            raise ProviderError("Collection halted after an infrastructure error")
        wire = schema.model_json_schema()
        supplied = {**local}
        if "provenance" in schema.model_fields:
            supplied["provenance"] = None
        for name in supplied:
            wire["properties"].pop(name, None)
        wire["required"] = [key for key in wire.get("required", []) if key not in supplied]
        messages = [
            {
                "role": "user",
                "content": prompt
                + "\n\nReturn exactly one JSON object matching this JSON schema:\n"
                + canonical_json(wire),
            }
        ]
        provenance = {
            "model": self.models["roles"][role],
            "request_id": request_id,
            "prompt_hash": digest(messages),
            "seed": seed,
        }
        identity = digest(
            {
                "messages": messages,
                "local": local,
                "provenance": provenance,
                "parameters": self.config["parameters"][role],
            }
        )
        path = self.output / "tasks" / f"{digest(request_id)}.json"
        if path.exists():
            saved = json.loads(path.read_text())
            if saved["input_hash"] != identity:
                raise ValueError("Logical task inputs changed on resume")
            if saved.get("permanent_http_error"):
                self.halted.set()
                raise ProviderHTTPError(saved["permanent_http_error"])
            if saved.get("transport_interruption"):
                self.halted.set()
                raise ProviderTransportError("Preserved transport interruption requires recovery")
            return saved
        item = {"request_id": request_id, "input_hash": identity, "provenance": provenance}
        try:
            response = self.client.complete_json(
                model=provenance["model"],
                messages=messages,
                request_id=request_id,
                parameters={**self.config["parameters"][role], "seed": seed},
            )
            content = response["content"]
            if set(content) & set(supplied):
                raise ValueError("Response supplied locally controlled metadata")
            if "provenance" in supplied:
                supplied["provenance"] = provenance
            record = schema.model_validate({**content, **supplied})
            item.update(
                status="ok",
                record=record.model_dump(mode="json"),
                response={key: value for key, value in response.items() if key != "content"},
            )
        except BudgetExceeded:
            # Stop dispatch when the request allowance is exhausted.
            raise
        except ProviderHTTPError as exc:
            item.update(
                status="failed", error_type=type(exc).__name__, permanent_http_error=exc.status_code
            )
            write_json(path, item)
            self.halted.set()
            raise
        except ProviderTransportError as exc:
            item.update(status="failed", error_type=type(exc).__name__, transport_interruption=True)
            write_json(path, item)
            self.halted.set()
            raise
        except (ValueError, ProviderError) as exc:
            # Pydantic errors can echo model content; retain raw data in the cache only.
            item.update(status="failed", error_type=type(exc).__name__)
        write_json(path, item)
        return item
