"""Offline tests for the manual workflow. All network requests are mocked."""
from types import SimpleNamespace

import pytest
import requests
from pydantic import SecretStr

from evaluation.future_agi import manual_hosted as m

PROJECT_ID = "11111111-1111-1111-1111-111111111111"
DATASET_ID = "22222222-2222-2222-2222-222222222222"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected network request")
    monkeypatch.setattr(requests.sessions.Session, "send", forbidden)


def settings(paid=False):
    return SimpleNamespace(enable_paid_llm=paid, fi_api_key=SecretStr("test-key"),
                           fi_secret_key=SecretStr("test-secret"))


def approved(operation):
    return SimpleNamespace(authorize=operation, confirm_workspace=True, confirm_free=True)


class Response:
    def __init__(self, result, status=200):
        self.status_code = status
        self.result = result

    def json(self):
        return {"status": True, "result": self.result}


class Session:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def test_local_fixture_and_paid_guard():
    assert len(m.local_rows()) == 50
    with pytest.raises(m.Blocked, match="paid_llm_enabled"):
        m.Client(settings(True), Session([]))


def test_read_only_preflight_and_http_sanitization(monkeypatch, capsys):
    session = Session([Response({"table": [{"name": m.PROJECT, "id": PROJECT_ID}]}),
                       Response({"datasets": [], "total_pages": 1})])
    class Context:
        def __enter__(self):
            return session
        def __exit__(self, *args):
            pass
    monkeypatch.setattr(m, "get_settings", settings)
    monkeypatch.setattr(m.requests, "Session", Context)
    assert m.main([]) == 0
    output = capsys.readouterr().out
    assert "test-key" not in output and "test-secret" not in output
    assert [c[0] for c in session.calls] == ["GET", "GET"]
    assert all(c[2]["allow_redirects"] is False for c in session.calls)


@pytest.mark.parametrize("response", [Response({}, 401), Response({}, 302),
                                      requests.ConnectionError("sensitive")])
def test_http_failure_is_sanitized(response):
    client = m.Client(settings(), Session([response]))
    with pytest.raises(m.Blocked) as error:
        client.project()
    assert "sensitive" not in str(error.value)
    assert "test-key" not in str(client.http)


@pytest.mark.parametrize("operation", ["trace", "dataset"])
def test_write_requires_all_attestations(operation):
    for args in (SimpleNamespace(authorize=None, confirm_workspace=True, confirm_free=True),
                 SimpleNamespace(authorize=operation, confirm_workspace=False, confirm_free=True),
                 SimpleNamespace(authorize=operation, confirm_workspace=True, confirm_free=False)):
        with pytest.raises(m.Blocked):
            m.authorize(args, operation)


def test_import_existing_and_ambiguous_attempt(tmp_path):
    class API:
        def __init__(self):
            self.existing = DATASET_ID
            self.posts = 0
        def dataset(self):
            return self.existing
        def project(self):
            return PROJECT_ID
        def request(self, method, path, **kwargs):
            self.posts += 1
            raise m.Blocked("connection_error")
    api = API()
    assert m.import_dataset(api, approved("dataset"), tmp_path)["dataset_id"] == DATASET_ID
    assert api.posts == 0
    api.existing = None
    with pytest.raises(m.Blocked, match="connection_error"):
        m.import_dataset(api, approved("dataset"), tmp_path)
    with pytest.raises(m.Blocked, match="attempt_exists"):
        m.import_dataset(api, approved("dataset"), tmp_path)
    assert api.posts == 1


def test_dataset_integrity_and_mismatch(tmp_path):
    rows = m.local_rows()
    fields = list(rows[0])
    class API:
        def dataset(self):
            return DATASET_ID
        def request(self, method, path, **kwargs):
            assert method == "GET"
            return {"column_config": [{"column_name": f, "column_id": f} for f in fields],
                    "table": [{f: {"cell_value": row[f]} for f in fields} for row in rows],
                    "metadata": {}}
    assert m.verify_dataset(API(), tmp_path)["integrity_verified"]
    rows[0]["category"] = "changed"
    assert not m.verify_dataset(API(), tmp_path)["integrity_verified"]


def test_existing_trace_only_and_documented_contract(tmp_path):
    session = Session([Response({"table": [{"name": m.PROJECT, "id": PROJECT_ID}]}),
                       Response({"trace": {"trace_id": m.EXISTING_TRACE}, "observation_spans": [],
                                 "summary": {}, "graph": {}})])
    client = m.Client(settings(), session)
    with pytest.raises(m.Blocked, match="existing_phase_trace_verify_only"):
        m.trace_smoke(client, approved("trace"), tmp_path)
    assert not session.calls
    assert m.verify_trace(client, tmp_path)["detail_retrieved"]
    method, url, kwargs = session.calls[-1]
    assert method == "GET" and url.endswith("/tracer/trace/" + m.EXISTING_TRACE + "/")
    assert kwargs["params"] == {"project_id": PROJECT_ID}


def test_400_diagnostics_no_retry_no_secret():
    response = Response({}, 400)
    response.headers = {"X-Request-ID": "a" * 32}
    response.json = lambda: {"file": ["required"], "detail": "secret-token private evidence"}
    session = Session([response])
    client = m.Client(settings(), session)
    with pytest.raises(m.Blocked, match="http_error"):
        client.project()
    assert len(session.calls) == 1
    detail = client.http[0]
    assert detail["status"] == 400
    assert detail["request_id"] == "a" * 32
    assert "required" in detail["body"]["validation_codes"]
    assert "secret-token" not in str(detail) and "private evidence" not in str(detail)


def test_import_queues_once_without_evaluation(tmp_path):
    session = Session([Response({"table": [{"name": m.PROJECT, "id": PROJECT_ID}]}),
                       Response({"datasets": [], "total_pages": 1}),
                       Response({"dataset_id": DATASET_ID})])
    client = m.Client(settings(), session)
    result = m.import_dataset(client, approved("dataset"), tmp_path)
    assert result["state"] == "queued_unverified"
    assert result["dataset_id"] == DATASET_ID
    assert [c[0] for c in session.calls] == ["GET", "GET", "POST"]
    assert session.calls[-1][2]["data"] == {"new_dataset_name": m.NAME}
    assert m.read_state(tmp_path / "dataset.json")["sha256"] == m.CSV_SHA


def test_dataset_processing_and_unrecognized_schema(tmp_path):
    class API:
        def dataset(self):
            return DATASET_ID
        def request(self, *args, **kwargs):
            return {"is_processing_data": True}
    assert not m.verify_dataset(API(), tmp_path)["integrity_verified"]
    API.request = lambda *args, **kwargs: {"table": [], "column_config": []}
    with pytest.raises(m.Blocked, match="unrecognized_column_mapping"):
        m.verify_dataset(API(), tmp_path)


def test_ambiguous_project_and_incomplete_dataset_list():
    client = m.Client(settings(), Session([Response({"table": [
        {"name": m.PROJECT, "id": PROJECT_ID}, {"name": m.PROJECT, "id": DATASET_ID}]})]))
    with pytest.raises(m.Blocked, match="project_ambiguous"):
        client.project()
    client = m.Client(settings(), Session([Response({"datasets": []})]))
    with pytest.raises(m.Blocked, match="dataset_list_incomplete"):
        client.dataset()
