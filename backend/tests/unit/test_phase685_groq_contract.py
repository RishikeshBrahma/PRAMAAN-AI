import json
import asyncio
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.router import RouteRequest
from app.ai.providers.text import TextAdapter, TextExtraction, TextInput, TextSource


def test_groq_wire_schema():
    content = TextInput(sources=(TextSource(id=uuid4(), text="Synthetic length 150 cm"),),
                        field_keys=("length",))
    adapter = TextAdapter("groq", "openai/gpt-oss-120b", SecretStr("synthetic"))
    url, _, body = adapter._request(content, TextExtraction)
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert body["max_completion_tokens"] == 2048
    assert set(body) == {"model", "messages", "response_format", "max_completion_tokens"}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert json.loads(body["messages"][1]["content"])["field_keys"] == ["length"]
    fmt = body["response_format"]["json_schema"]
    assert fmt["strict"] and fmt["schema"]["additionalProperties"] is False
    candidate = fmt["schema"]["$defs"]["Candidate"]
    assert candidate["additionalProperties"] is False
    assert set(candidate["required"]) == set(candidate["properties"])
    assert candidate["properties"]["value"]["anyOf"] == [
        {"type": "string"}, {"type": "number"}, {"type": "null"}]


def test_other_provider_schemas_unchanged():
    content = TextInput(sources=(TextSource(id=uuid4(), text="Synthetic"),), field_keys=("length",))
    for provider in ("gemini", "openai"):
        _, _, body = TextAdapter(provider, "test-model", SecretStr("synthetic"))._request(content, TextExtraction)
        schema = (body["generationConfig"]["responseJsonSchema"] if provider == "gemini"
                  else body["response_format"]["json_schema"]["schema"])
        assert schema == TextExtraction.model_json_schema()


def test_groq_http_400_contract():
    source = TextSource(id=uuid4(), text="Synthetic length 150 cm")
    request = RouteRequest(uuid4(), "text", TextInput(sources=(source,), field_keys=("length",)),
                           (source.id,), consent=True)

    def respond(req):
        body = json.loads(req.content)
        assert body["response_format"]["json_schema"]["strict"] is True
        return httpx.Response(400, json={"error": {"code": "invalid_json_schema", "message": "private sentinel"}})

    adapter = TextAdapter("groq", "openai/gpt-oss-120b", SecretStr("synthetic"),
                          transport=httpx.MockTransport(respond))
    with pytest.raises(AdapterFailure) as caught:
        asyncio.run(adapter.execute(request, TextExtraction))
    assert caught.value.detail == "invalid_schema"
    assert "private sentinel" not in str(caught.value)
