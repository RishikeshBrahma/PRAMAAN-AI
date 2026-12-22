"""Read-only Future AGI diagnostics. Uses the configured network and TLS controls."""
import json
import socket
from pathlib import Path

import requests
from app.core.config import get_settings

BASE = "https://api.futureagi.com"
DEST = Path(__file__).with_name("connectivity-v1.0.0-phase6.8.4.json")


def check():
    settings = get_settings()
    report = {"paid_enabled": settings.enable_paid_llm,
              "key_present": bool(settings.fi_api_key),
              "secret_present": bool(settings.fi_secret_key)}
    try:
        addresses = socket.getaddrinfo("api.futureagi.com", 443, type=socket.SOCK_STREAM)
        report["dns"] = {"status": "resolved", "address_count": len(addresses)}
    except OSError as error:
        report["dns"] = {"status": "failed", "classification": type(error).__name__}
    with requests.Session() as session:
        # Retain environment proxy and certificate settings. Never follow redirects.
        def get(path, headers=None, params=None):
            try:
                response = session.get(BASE + path, headers=headers, params=params,
                                       timeout=(5, 8), allow_redirects=False)
                result = {"endpoint": BASE + path, "http_status": response.status_code,
                          "tls": "verified", "classification": "http_response"}
                return result, response
            except requests.exceptions.RequestException as error:
                if isinstance(error, requests.exceptions.SSLError):
                    kind = "tls_error"
                elif isinstance(error, requests.exceptions.ProxyError):
                    kind = "proxy_error"
                elif isinstance(error, requests.exceptions.Timeout):
                    kind = "timeout"
                elif isinstance(error, requests.exceptions.ConnectionError):
                    kind = "connection_error"
                else:
                    kind = "request_error"
                return {"endpoint": BASE + path, "http_status": None,
                        "tls": "unverified", "classification": kind,
                        "exception_type": type(error).__name__}, None
        report["https"], response = get("/")
        if response is not None:
            response.close()
        if settings.enable_paid_llm or not settings.fi_api_key or not settings.fi_secret_key:
            report["authenticated_reads"] = "blocked_by_configuration"
            return report
        headers = {"X-Api-Key": settings.fi_api_key.get_secret_value(),
                   "X-Secret-Key": settings.fi_secret_key.get_secret_value()}
        for label, path, params in (
            ("projects", "/tracer/project/list_projects/",
             {"name": "pramaan-ai", "project_type": "observe", "page_size": 100}),
            ("datasets", "/model-hub/develops/get-datasets/", {"page_size": 1}),
        ):
            result, response = get(path, headers, params)
            if response is not None:
                try:
                    if response.status_code == 200:
                        payload = response.json()
                        result["api_success"] = payload.get("status") is True
                        if label == "projects":
                            rows = payload.get("result", {}).get("table", [])
                            result["matching_observe_projects"] = sum(
                                p.get("name") == "pramaan-ai" for p in rows)
                    elif response.status_code in (401, 403):
                        result["classification"] = "authentication_or_permission_denied"
                except (ValueError, AttributeError, TypeError):
                    result["classification"] = "unexpected_response_schema"
                finally:
                    response.close()
            report[label] = result
    return report


if __name__ == "__main__":
    result = check()
    DEST.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))

