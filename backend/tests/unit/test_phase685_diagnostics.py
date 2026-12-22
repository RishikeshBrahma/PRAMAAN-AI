import asyncio
import socket

import httpx
import pytest

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.freemodel import FreeModelAdapter
from app.ai.providers.freemodel_budget import MemoryBudget
from app.ai.providers.text import TextExtraction
from test_freemodel import NOW, config, request


@pytest.mark.parametrize("status,code,detail", [
    (401, "invalid_api_key", "authentication"),
    (404, "model_not_found", "invalid_model"),
    (429, "rate_limit_exceeded", "rate_limit"),
    (402, "tokens_exhausted", "quota"),
    (400, "invalid_json", "invalid_request"),
    (503, None, "service_unavailable"),
])
def test_http_details(status, code, detail):
    transport = httpx.MockTransport(lambda _: httpx.Response(
        status, json={"error": {"code": code, "message": "private sentinel"}}))
    adapter = FreeModelAdapter(config(), MemoryBudget(NOW, 0, clock=lambda: NOW), transport=transport)
    with pytest.raises(AdapterFailure) as caught:
        asyncio.run(adapter.execute(request(), TextExtraction))
    assert caught.value.detail == detail
    assert "private sentinel" not in str(caught.value)


@pytest.mark.parametrize("body,detail", [
    (b"not json", "response_parse"),
    (b'{"model":"deepseek-v4.1-flash-1017","choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}',
     "structured_validation"),
])
def test_output_details(body, detail):
    adapter = FreeModelAdapter(config(), MemoryBudget(NOW, 0, clock=lambda: NOW),
                               transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)))
    with pytest.raises(AdapterFailure) as caught:
        asyncio.run(adapter.execute(request(), TextExtraction))
    assert caught.value.detail == detail


@pytest.mark.parametrize("dns", [True, False])
def test_connection_details(dns):
    def fail(req):
        if dns:
            try:
                raise socket.gaierror(-2, "private sentinel")
            except socket.gaierror as cause:
                raise httpx.ConnectError("connection", request=req) from cause
        raise httpx.ConnectError("private sentinel", request=req)
    adapter = FreeModelAdapter(config(), MemoryBudget(NOW, 0, clock=lambda: NOW),
                               transport=httpx.MockTransport(fail))
    with pytest.raises(AdapterFailure) as caught:
        asyncio.run(adapter.execute(request(), TextExtraction))
    assert caught.value.detail == ("dns_failure" if dns else "connectivity")


def test_timeout_detail():
    def fail(req):
        raise httpx.ReadTimeout("private sentinel", request=req)
    adapter = FreeModelAdapter(config(), MemoryBudget(NOW, 0, clock=lambda: NOW),
                               transport=httpx.MockTransport(fail))
    with pytest.raises(AdapterFailure) as caught:
        asyncio.run(adapter.execute(request(), TextExtraction))
    assert caught.value.detail == "timeout"
