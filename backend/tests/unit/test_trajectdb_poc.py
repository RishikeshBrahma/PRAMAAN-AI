import json

import pytest

from evaluation.trajectdb_poc import replay


def test_reference_replay_preserves_originals_and_safety():
    result = replay.run_local()
    assert len(result["scenarios"]) == 5
    assert all(case["original_unchanged"] for case in result["scenarios"])
    assert not result["native_branch_verified"]
    cases = {case["case"]: case for case in result["scenarios"]}
    assert "contradiction" in cases["conflicting_measurements"]["alternative"]["issues"]
    assert not cases["conflicting_measurements"]["alternative"]["canonical"]
    assert cases["missing_evidence"]["alternative"]["proposed_action"] == "ask"
    assert cases["unreadable_evidence"]["alternative"]["proposed_action"] == "ask"
    assert cases["incorrect_number"]["alternative"]["proposed_action"] == "confirm"
    assert cases["incorrect_next_action"]["original"]["proposed_action"] == "submit"
    assert cases["incorrect_next_action"]["alternative"]["proposed_action"] == "ask"


def test_sql_failure_filter_and_branch_lineage():
    result = replay.run_local()
    steps = {step["step_id"]: step for step in result["steps"]}
    assert all(step["outcome"] == "fail" for step in result["failed_steps"])
    for case in result["scenarios"]:
        parent = steps[case["parent_step_id"]]
        branch = [s for s in steps.values() if s["run_id"] == case["branch_run_id"]]
        assert len(branch) == 3
        assert all(s["branch_of"] == parent["step_id"] for s in branch)
        assert any(s["parent_step_id"] == parent["step_id"] for s in branch)
        assert case["branch_run_id"] != parent["run_id"]
        assert parent in result["failed_steps"]


def test_recorder_rejects_free_text_and_unapproved_tools():
    db = replay.database()
    valid = dict(run_id=replay.uid("run"), step_id=replay.uid("step"),
                 parent_step_id=None, tool_name="validate", outcome="fail",
                 latency_ms=1.0, source_ref=None)
    try:
        for key, value in [("source_ref", "secret-token"), ("tool_name", "private prompt"),
                           ("outcome", "private evidence"), ("latency_ms", float("nan"))]:
            with pytest.raises(ValueError):
                replay.record(db, **{**valid, key: value})
        replay.record(db, **valid)
        assert len(replay.rows(db)) == 1
        assert "private" not in json.dumps(replay.all_steps(db))
    finally:
        db.close()


def test_reference_does_not_import_native_sdk(monkeypatch):
    import builtins

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "trajectdb":
            raise AssertionError("reference replay must not load native SDK")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert replay.run_local()["mode"] == "sqlite_reference_and_pramaan_validation"


def test_embedded_adapter_contract_with_mock_sdk(monkeypatch):
    import sys
    from types import SimpleNamespace

    captured = {}

    class FakeDatabase:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            captured["closed"] = True

        def ingest_spans(self, spans):
            captured.setdefault("spans", []).extend(spans)
            return {"ingested": len(spans)}

        def query(self, sql):
            if "WHERE" in sql:
                captured["sql"] = sql
                rows = [s for s in captured["spans"] if s["name"].endswith("_failed")]
            else:
                rows = captured["spans"]
            return {"row_count": len(rows), "rows": rows}

    def open_db(path):
        captured["path"] = path
        return FakeDatabase()

    monkeypatch.setitem(sys.modules, "trajectdb", SimpleNamespace(open=open_db))
    result = replay.embedded_probe()
    assert captured["path"] == ":memory:"
    assert captured["closed"]
    assert len(captured["spans"]) == 30
    assert "name = 'validation_failed'" in captured["sql"]
    assert "extraction_failed" in captured["sql"]
    assert all(s["kind"] == "TOOL" for s in captured["spans"])
    assert not result["native_branch_verified"]


def test_replay_preserves_review_and_source_for_mocked_candidate():
    cases = {case['case']: case for case in replay.run_local()['scenarios']}
    case = cases['incorrect_number']
    assert case['review_decisions_unchanged']
    assert case['review_decisions'][0]['decision'] == 'confirm'
    assert case['extraction_comparison']['original_values'] == [28.0]
    assert case['extraction_comparison']['alternative_values'] == [2.8]
    assert case['extraction_comparison']['alternative_evidence_refs'] == case['evidence_refs']
    assert case['extraction_comparison']['alternative_statuses'] == ['unconfirmed']
    assert cases['conflicting_measurements']['review_decisions'] == []


def test_native_sdk_when_explicitly_enabled():
    import os

    if os.environ.get('PRAMAAN_TEST_TRAJECTDB_NATIVE') != '1':
        pytest.skip('Set PRAMAAN_TEST_TRAJECTDB_NATIVE=1 for the local DLL test')
    result = replay.embedded_probe()
    assert result['all_metadata_verified']
    assert result['original_spans_unchanged']
    assert result['submitted_spans'] == 30
    assert result['query_result']['row_count'] > 0
    assert not result['native_branch_verified']


def test_server_branch_sdk_request_contract_when_enabled(monkeypatch):
    import os

    if os.environ.get('PRAMAAN_TEST_TRAJECTDB_NATIVE') != '1':
        pytest.skip('Set PRAMAAN_TEST_TRAJECTDB_NATIVE=1 for the local SDK test')
    import trajectdb

    # Exercise the real SDK methods with transport replaced. No server is contacted.
    client = trajectdb.TrajectClient.__new__(trajectdb.TrajectClient)
    requests = []

    def capture(method, path, body):
        requests.append((method, path, body))
        return {'simulated': True}

    monkeypatch.setattr(client, '_req', capture)
    assert client.create_branch('synthetic-alternative', parent='synthetic-original')['simulated']
    client.diff_branches('synthetic-original', 'synthetic-alternative')
    assert requests[0] == ('POST', '/api/v1/branches', {
        'name': 'synthetic-alternative', 'description': '', 'parent': 'synthetic-original'})
    assert requests[1] == ('POST', '/api/v1/branches/diff', {
        'base': 'synthetic-original', 'target': 'synthetic-alternative'})
