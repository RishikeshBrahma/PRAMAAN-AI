"""Manual Future AGI verification. No network calls occur on import."""
import argparse
import csv
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from uuid import UUID

import requests

from app.core.config import get_settings

BASE = "https://api.futureagi.com"
PROJECT = "pramaan-ai"
NAME = "PRAMAAN-synthetic-v1.0.0"
HERE = Path(__file__).resolve().parent
CSV = HERE / "future-agi-import-v1.0.0.csv"
CSV_SHA = "ab46fc84f1f760cfb4e2162e44caab1bbad4e597eab50321305d468e635f1b41"
STATE = HERE.parents[1] / "tmp" / "phase684-hosted"
JSON_COLUMNS = {"input", "expected_output", "evaluation_criteria"}
EXISTING_TRACE = "eb80d2da7828429c9199a364904f953e"
SAFE_FIELDS = {"file", "new_dataset_name", "model_type", "source", "column_roles",
               "import_options", "project_id", "session_id", "trace_ids", "id",
               "non_field_errors", "detail", "error", "errors"}


def error_details(response):
    """Retain schema diagnostics only. Never echo arbitrary server text."""
    details = {}
    for header in ("X-Request-ID", "X-Correlation-ID"):
        value = getattr(response, "headers", {}).get(header, "")
        if re.fullmatch(r"[a-fA-F0-9-]{16,64}", value):
            details["request_id"] = value
            break
    try:
        body = response.json()
    except (ValueError, AttributeError):
        return details
    if isinstance(body, dict):
        fields = sorted(k for k in body if k in SAFE_FIELDS)
        nested = body.get("errors")
        if isinstance(nested, dict):
            fields = sorted(set(fields) | {k for k in nested if k in SAFE_FIELDS})
        details["validation_fields"] = fields
        # Classify known validation phrases without returning arbitrary text.
        text = json.dumps(body).lower()
        codes = [code for phrase, code in (
            ("required", "required"), ("duplicate", "duplicate"),
            ("already exists", "already_exists"), ("invalid", "invalid"),
            ("unsupported", "unsupported"), ("too large", "too_large"),
            ("quota", "quota")) if phrase in text]
        details["body"] = {"type": "object", "recognized_fields": fields,
                           "validation_codes": codes}
    else:
        details["body"] = {"type": type(body).__name__}
    return details


class Blocked(Exception):
    """A sanitized, fixed classification suitable for console output."""


def uuid_string(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise Blocked("invalid_identifier") from None


def write_state(path, value, exclusive=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x" if exclusive else "w", encoding="utf-8") as f:
        json.dump(value, f, indent=2)
        f.write("\n")


def read_state(path):
    if not path.exists():
        raise Blocked("attempt_receipt_missing")
    return json.loads(path.read_text(encoding="utf-8"))


def local_rows():
    if hashlib.sha256(CSV.read_bytes()).hexdigest() != CSV_SHA:
        raise Blocked("dataset_hash_mismatch")
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 50 or len({r["case_id"] for r in rows}) != 50:
        raise Blocked("dataset_count_mismatch")
    return rows


class Client:
    def __init__(self, settings, session):
        if settings.enable_paid_llm:
            raise Blocked("paid_llm_enabled")
        if not settings.fi_api_key or not settings.fi_secret_key:
            raise Blocked("credentials_missing")
        self.settings, self.session = settings, session
        self.headers = {"X-Api-Key": settings.fi_api_key.get_secret_value(),
                        "X-Secret-Key": settings.fi_secret_key.get_secret_value()}
        self.http = []

    def request(self, method, path, **kwargs):
        try:
            r = self.session.request(method, BASE + path, headers=self.headers,
                                     timeout=(5, 15), allow_redirects=False, **kwargs)
        except requests.RequestException:
            self.http.append({"method": method, "path": path, "status": None,
                              "classification": "connection_error"})
            raise Blocked("connection_error") from None
        entry = {"method": method, "path": path, "status": r.status_code}
        self.http.append(entry)
        if not 200 <= r.status_code < 300:
            entry.update(error_details(r))
            raise Blocked("http_error")
        try:
            body = r.json()
            if body.get("status", True) is not True or not isinstance(body.get("result"), dict):
                raise Blocked("api_unsuccessful")
            return body["result"]
        except (ValueError, AttributeError):
            raise Blocked("unexpected_response") from None

    def project(self):
        result = self.request("GET", "/tracer/project/list_projects/",
                              params={"name": PROJECT, "project_type": "observe", "page_size": 100})
        rows = result.get("table")
        if not isinstance(rows, list) or result.get("metadata", {}).get("total_pages", 1) > 1:
            raise Blocked("project_list_incomplete")
        matches = [r for r in rows if r.get("name") == PROJECT]
        if len(matches) != 1:
            raise Blocked("project_ambiguous_or_missing")
        return uuid_string(matches[0].get("id"))

    def dataset(self):
        matches = []
        for page in range(20):
            result = self.request("GET", "/model-hub/develops/get-datasets/",
                                  params={"search_text": NAME, "page": page, "page_size": 100})
            rows = result.get("datasets")
            if not isinstance(rows, list) or not isinstance(result.get("total_pages"), int):
                raise Blocked("dataset_list_incomplete")
            matches.extend(r for r in rows if r.get("name") == NAME)
            if page + 1 >= result["total_pages"]:
                break
        else:
            raise Blocked("dataset_list_incomplete")
        if len(matches) > 1:
            raise Blocked("duplicate_dataset_names")
        return uuid_string(matches[0]["id"]) if matches else None


def authorize(args, operation):
    if (args.authorize != operation or not args.confirm_workspace or not args.confirm_free):
        raise Blocked("explicit_workspace_and_operation_free_authorization_required")


def trace_smoke(client, args, state):
    authorize(args, "trace")
    raise Blocked("existing_phase_trace_verify_only")
    project = client.project()


def verify_trace(client, state):
    project = client.project()
    tid = EXISTING_TRACE
    receipt_path = state / "trace.json"
    if receipt_path.exists():
        receipt = read_state(receipt_path)
        if receipt.get("project_id") != project or receipt.get("trace_id") != tid:
            raise Blocked("trace_receipt_mismatch")
    # Retrieve by ID, scoped to the project. The session-list endpoint does
    # not document trace_ids as a query parameter.
    detail = client.request("GET", f"/tracer/trace/{tid}/", params={"project_id": project})
    trace = detail.get("trace")
    if not isinstance(trace, dict):
        raise Blocked("unexpected_trace_schema")
    returned = trace.get("trace_id") or trace.get("id")
    if not returned or str(returned).replace("-", "").lower() != tid:
        raise Blocked("trace_identity_unverified")
    return {"trace_id": tid, "project_id": project, "detail_retrieved": True}


def import_dataset(client, args, state):
    authorize(args, "dataset")
    local_rows()
    client.project()
    existing = client.dataset()
    if existing:
        return {"state": "existing_verify_integrity", "dataset_id": existing}
    path = state / "dataset.json"
    receipt = {"operation": "dataset", "state": "attempt_started", "name": NAME, "sha256": CSV_SHA}
    try:
        write_state(path, receipt, exclusive=True)
    except FileExistsError:
        raise Blocked("dataset_attempt_exists_check_remote_before_any_retry") from None
    with CSV.open("rb") as f:
        result = client.request("POST", "/model-hub/develops/create-dataset-from-local-file/",
                                files={"file": (CSV.name, f, "text/csv")},
                                data={"new_dataset_name": NAME})
    receipt.update(dataset_id=uuid_string(result.get("dataset_id")), state="queued_unverified")
    write_state(path, receipt)
    return receipt


def verify_dataset(client, state):
    expected = local_rows()
    did = client.dataset()
    if not did:
        raise Blocked("dataset_not_found")
    receipt_path = state / "dataset.json"
    if receipt_path.exists():
        recorded = read_state(receipt_path).get("dataset_id")
        if recorded and recorded != did:
            raise Blocked("dataset_id_mismatch")
    result = client.request("GET", f"/model-hub/develops/{did}/get-dataset-table/",
                            params={"page_size": 100, "current_page_index": 0, "exact_snapshot": "true"})
    if result.get("is_processing_data"):
        return {"dataset_id": did, "state": "processing", "integrity_verified": False}
    table, columns = result.get("table"), result.get("column_config")
    if not isinstance(table, list) or not isinstance(columns, list):
        raise Blocked("unexpected_dataset_schema")
    mapping = {}
    for col in columns:
        key = col.get("column_name") or col.get("name")
        ident = col.get("column_id") or col.get("id")
        if key and ident:
            if key in mapping:
                raise Blocked("duplicate_columns")
            mapping[key] = str(ident)
    fields = set(expected[0])
    if not fields <= mapping.keys():
        raise Blocked("unrecognized_column_mapping")
    def cell(row, field):
        value = row.get(mapping[field])
        return value.get("cell_value") if isinstance(value, dict) else value
    actual = {}
    for row in table:
        cid = cell(row, "case_id")
        if not isinstance(cid, str) or cid in actual:
            raise Blocked("invalid_or_duplicate_case_id")
        actual[cid] = row
    mismatches = 0
    for row in expected:
        remote = actual.get(row["case_id"])
        if remote is None:
            mismatches += 1
            continue
        for field in fields:
            value = cell(remote, field)
            try:
                if field in JSON_COLUMNS:
                    value = json.loads(value) if isinstance(value, str) else value
                    target = json.loads(row[field])
                else:
                    target = row[field]
                if value != target:
                    mismatches += 1
            except (ValueError, TypeError):
                mismatches += 1
    meta = result.get("metadata", {})
    complete = (not meta.get("next_cursor") and not result.get("next_cursor")
                and meta.get("total_rows", len(table)) == len(expected)
                and len(table) == len(expected))
    return {"dataset_id": did, "records_seen": len(table), "expected_records": len(expected),
            "mismatches": mismatches, "integrity_verified": complete and mismatches == 0}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", nargs="?", default="preflight",
                        choices=["preflight", "trace", "verify-trace", "import", "verify-dataset"])
    parser.add_argument("--authorize", choices=["trace", "dataset"])
    parser.add_argument("--confirm-workspace", action="store_true",
                        help="Operator verified key belongs to Hacktivators / Default Workspace")
    parser.add_argument("--confirm-free", action="store_true",
                        help="Operator verified this operation's current zero-cost eligibility")
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    client = None
    try:
        settings = get_settings()
        # Never allow alternate exporter destinations or injected resource metadata.
        if any(os.environ.get(k) for k in ("FI_BASE_URL", "FI_TRACES_URL", "FI_PROJECT_VERSION_NAME",
                                           "OTEL_RESOURCE_ATTRIBUTES", "OTEL_SERVICE_NAME",
                                           "OTEL_TRACES_SAMPLER", "OTEL_SDK_DISABLED")):
            raise Blocked("endpoint_or_resource_override")
        with requests.Session() as session:
            client = Client(settings, session)
            if args.mode == "preflight":
                rows = local_rows()
                result = {"project_id": client.project(), "existing_dataset_id": client.dataset(),
                          "local_records": len(rows), "sha256": CSV_SHA, "writes": 0}
            elif args.mode == "trace":
                result = trace_smoke(client, args, STATE)
            elif args.mode == "verify-trace":
                result = verify_trace(client, STATE)
            elif args.mode == "import":
                result = import_dataset(client, args, STATE)
            else:
                result = verify_dataset(client, STATE)
        print(json.dumps({"result": result, "http": client.http}, indent=2))
        return 0
    except (Blocked, OSError, ValueError, KeyError, TypeError) as error:
        reason = str(error) if isinstance(error, Blocked) else type(error).__name__
        print(json.dumps({"blocked": reason, "http": client.http if client else []}, indent=2))
        return 1
    except Exception as error:
        print(json.dumps({"blocked": type(error).__name__, "http": client.http if client else []}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
