"""HTTP client for the MedDeID inference service."""

import http.client
import json
import math
import random
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .rendering.spans import validate_spans


class ServiceUnavailable(RuntimeError):
    """Transient outage exhausted its retry budget; restart the job later."""


class ServiceRejected(RuntimeError):
    """Non-retryable HTTP or response-contract error, without patient text."""


def _positive(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive and finite")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # do not forward source text or credentials to a login/other host


def _send(request, timeout, ca_file):
    handlers = [_NoRedirect()]
    if ca_file is not None:
        handlers.append(
            urllib.request.HTTPSHandler(
                context=ssl.create_default_context(cafile=ca_file)
            )
        )
    return urllib.request.build_opener(*handlers).open(request, timeout=timeout)


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 5
    initial_delay_seconds: float = 2
    max_delay_seconds: float = 60
    max_elapsed_seconds: float = 300

    def __post_init__(self):
        if type(self.attempts) is not int or not 1 <= self.attempts <= 100:
            raise ValueError("attempts must be between 1 and 100")
        for name in (
            "initial_delay_seconds",
            "max_delay_seconds",
            "max_elapsed_seconds",
        ):
            _positive(getattr(self, name), name)


@dataclass
class GatewayClient:
    base_url: str
    api_key: str | None = field(default=None, repr=False)
    timeout_seconds: float = 120
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    extra_headers: dict = field(default_factory=dict, repr=False)
    bearer_token: Callable[[], str] | None = field(default=None, repr=False)
    ca_file: str | None = None

    def __post_init__(self):
        parsed = urllib.parse.urlsplit(self.base_url)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Use a gateway base URL without credentials, query or fragment"
            )
        _positive(self.timeout_seconds, "timeout_seconds")
        self.base_url = self.base_url.rstrip("/")

    def deidentify(self, text: str, *, metadata=None, render=None) -> dict:
        """Detect and render one document using the single-document endpoint."""
        payload = {"text": text}
        if metadata is not None:
            payload["metadata"] = metadata
        if render is not None:
            payload["render"] = render
        result = self._post("/deidentify", payload)
        self._validate_result(text, result)
        return result

    def deidentify_batch(self, documents: list[dict]) -> list[dict]:
        """Return one checked response per input, in request order."""
        result = self._post("/deidentify-batch", {"documents": documents})
        records = result.get("documents")
        if not isinstance(records, list) or len(records) != len(documents):
            raise ServiceRejected("MedDeID response count differs from request count")
        for document, record in zip(documents, records, strict=True):
            if (
                not isinstance(record, dict)
                or record.get("document_id") != document["document_id"]
            ):
                raise ServiceRejected(
                    "MedDeID response document_id differs from request"
                )
            self._validate_result(document["text"], record)
        return records

    @staticmethod
    def _validate_result(text, result):
        if not isinstance(result, dict) or not isinstance(result.get("deid_text"), str):
            raise ServiceRejected("Invalid MedDeID document response")
        if not isinstance(result.get("provenance"), dict):
            raise ServiceRejected("Missing MedDeID inference provenance")
        try:
            validate_spans(text, result.get("spans"), require_surface=True)
        except ValueError as exc:
            raise ServiceRejected(
                "MedDeID detections do not match the request text"
            ) from exc

    def _post(self, endpoint, payload):
        for document in payload.get("documents", [payload]):
            render = document.get("render") or {}
            if "secret" in (render.get("pseudonymization_scope") or {}):
                raise ValueError(
                    "Supply scope identifiers only; the server supplies the key"
                )
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        headers = {**self.extra_headers, "Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        started = time.monotonic()
        for attempt in range(self.retry.attempts):
            remaining = self.retry.max_elapsed_seconds - (time.monotonic() - started)
            if remaining <= 0:
                break
            if self.bearer_token is not None:
                headers["Authorization"] = "Bearer " + self.bearer_token()
            request = urllib.request.Request(
                self.base_url + endpoint, data=data, headers=headers
            )
            retry_after = None
            try:
                with _send(
                    request, min(self.timeout_seconds, remaining), self.ca_file
                ) as response:
                    result = json.load(response)
                if not isinstance(result, dict):
                    raise ServiceRejected("Expected a MedDeID JSON object")
                return result
            except urllib.error.HTTPError as exc:
                code = exc.code
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                exc.close()
                if code not in (408, 429) and not 500 <= code <= 599:
                    raise ServiceRejected(f"MedDeID HTTP {code}") from None
            except (
                urllib.error.URLError,
                TimeoutError,
                ConnectionError,
                socket.timeout,
                http.client.HTTPException,
            ):
                pass
            except (ValueError, UnicodeError):
                raise ServiceRejected("Invalid MedDeID JSON response") from None
            if attempt + 1 == self.retry.attempts:
                break
            delay = min(
                self.retry.max_delay_seconds,
                self.retry.initial_delay_seconds * 2**attempt,
            ) * random.uniform(0.8, 1.0)
            if retry_after:
                try:
                    requested = float(retry_after)
                except ValueError:
                    try:
                        requested = (
                            parsedate_to_datetime(retry_after)
                            - datetime.now(timezone.utc)
                        ).total_seconds()
                    except (ValueError, TypeError, OverflowError):
                        requested = 0
                if math.isfinite(requested):
                    delay = max(delay, requested)
            # A long Retry-After is honored by stopping; the scheduler retries later.
            remaining = self.retry.max_elapsed_seconds - (time.monotonic() - started)
            if delay >= remaining:
                break
            time.sleep(max(0, delay))
        raise ServiceUnavailable("MedDeID unavailable after retries") from None
