"""Exercise the installed OpenAI SDK with an in-memory HTTP transport."""

import json
import sys
from pathlib import Path

import httpx2
import pytest

from chama_ledger import main
from chama_ledger.extract import extract, read_messages


@pytest.fixture
def azure(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "ledger-test")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "dummy-secret")
    requests = []
    response = {"content": Path("data/demo.json").read_text(), "role": "assistant"}

    def handle_request(self, request):
        requests.append(request)
        return httpx2.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": "ledger-test",
                "choices": [{"index": 0, "finish_reason": "stop", "message": response}],
            },
        )

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", handle_request)
    return requests, response


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.openai.azure.com/",
        "https://example.openai.azure.com/openai/v1/",
    ],
)
def test_azure_sdk_through_report(azure, monkeypatch, tmp_path, endpoint):
    requests, _ = azure
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", endpoint)
    out = tmp_path / "ledger.json"
    monkeypatch.setattr(
        sys, "argv", ["chama-ledger", "--no-input", "--output", str(out)]
    )
    main()
    (request,) = requests
    assert (
        str(request.url)
        == "https://example.openai.azure.com/openai/v1/chat/completions"
    )
    assert request.headers["authorization"] == "Bearer dummy-secret"
    body = json.loads(request.content)
    assert body["model"] == "ledger-test"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    data = json.loads(body["messages"][1]["content"])
    assert len(data["messages"]) == 60
    assert data["treasurer"] == "Wanjiku"
    assert "dummy-secret" not in out.read_text()
    assert json.loads(out.read_text())["totals"]["paid"] == 19750


@pytest.mark.parametrize("content", [None, '{"proposals":[]}', "malformed"])
def test_failed_extraction_does_not_overwrite_report(
    azure, monkeypatch, tmp_path, content
):
    _, response = azure
    response.update(content=content, refusal="refused" if content is None else None)
    output = tmp_path / "ledger.json"
    output.write_text("existing")
    monkeypatch.setattr(
        sys, "argv", ["chama-ledger", "--no-input", "--output", str(output)]
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert output.read_text() == "existing"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com.fake.com"),
        ("AZURE_OPENAI_ENDPOINT", "http://example.openai.azure.com"),
        ("AZURE_OPENAI_DEPLOYMENT", "<your-deployment-name>"),
        ("AZURE_OPENAI_API_KEY", ""),
    ],
)
def test_missing_or_invalid_settings_block_request(azure, monkeypatch, name, value):
    requests, _ = azure
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        extract(read_messages("1/12/26, 09:00 - Mercy: Hi"), "Wanjiku")
    assert requests == []
