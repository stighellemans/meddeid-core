import io
import json

import pytest

from meddeid_core import client
from meddeid_core.client import GatewayClient, ServiceRejected


def reply(data):
    return io.BytesIO(json.dumps(data).encode())


def test_client_refreshes_token_on_retry_and_checks_batch(monkeypatch):
    tokens = iter(["first", "second"])
    seen = []
    response = {
        "document_id": "d1",
        "deid_text": "[Name:Other]",
        "spans": [{"begin": 0, "end": 3, "text": "Ada", "label": "Name:Other"}],
        "provenance": {"contract_version": "meddeid.inference-provenance.v1"},
    }

    def send(request, timeout, ca_file):
        seen.append(
            (
                request.full_url,
                request.get_header("Authorization"),
                json.loads(request.data),
            )
        )
        assert timeout > 0
        if len(seen) == 1:
            raise TimeoutError()
        return reply({"documents": [response]})

    monkeypatch.setattr(client, "_send", send)
    monkeypatch.setattr(client.time, "sleep", lambda seconds: None)
    gateway = GatewayClient(
        "https://gateway.invalid", bearer_token=lambda: next(tokens)
    )
    documents = [
        {"document_id": "d1", "text": "Ada", "render": {"keep_original": ["Date"]}}
    ]
    assert gateway.deidentify_batch(documents) == [response]
    assert seen == [
        (
            "https://gateway.invalid/deidentify-batch",
            "Bearer " + token,
            {"documents": documents},
        )
        for token in ("first", "second")
    ]
    gateway.bearer_token = None
    response["document_id"] = "other"
    with pytest.raises(ServiceRejected, match="document_id"):
        gateway.deidentify_batch(documents)


def test_single_response_must_match_source_and_key_stays_local(monkeypatch):
    def send(request, timeout, ca_file):
        assert request.full_url.endswith("/deidentify")
        assert json.loads(request.data)["render"] == {"categories": ["Name"]}
        return reply(
            {
                "deid_text": "example",
                "provenance": {},
                "spans": [{"begin": 0, "end": 3, "text": "Bob", "label": "Name:Other"}],
            }
        )

    monkeypatch.setattr(client, "_send", send)
    gateway = GatewayClient("https://gateway.invalid")
    with pytest.raises(ServiceRejected, match="request text"):
        gateway.deidentify("Ada", render={"categories": ["Name"]})
    with pytest.raises(ValueError, match="scope identifiers"):
        gateway.deidentify(
            "Ada", render={"pseudonymization_scope": {"secret": "private"}}
        )
