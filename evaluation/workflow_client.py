"""Test-only adapter to run the Phase 6.6 scenario through Phase 7 events."""
import hashlib
import json
import re

import httpx


class WorkflowClient:
    def __init__(self, client):
        self.client = client

    def get(self, *args, **kwargs):
        return self.client.get(*args, **kwargs)

    def request(self, method, path, **kwargs):
        match = re.fullmatch(r'/api/v1/sessions/([^/]+)/(.*)', path)
        if method != 'POST' or not match:
            return self.client.request(method, path, **kwargs)
        sid, operation = match.groups()
        body = kwargs.get('json', {})
        patterns = [
            (r'speech/transcriptions/([^/]+)', 'transcribe', 'audio_id'),
            (r'images/([^/]+)/analyze', 'image', 'image_id'),
            (r'documents/([^/]+)/analyze', 'document', 'document_id'),
        ]
        command = None
        for pattern, kind, field in patterns:
            found = re.fullmatch(pattern, operation)
            if found:
                command = {'kind': kind, field: found[1], 'options': body}
                break
        if operation in ('speech/extract', 'text/extract'):
            command = {'kind': 'speech' if operation.startswith('speech') else 'text', 'options': body}
        elif operation == 'observations':
            command = {'kind': 'record', 'observation': body}
        elif operation == 'confirmations':
            command = {'kind': 'confirm', 'confirmation': body}
        if command is None:
            return self.client.request(method, path, **kwargs)
        headers = dict(kwargs.get('headers', {}))
        headers.setdefault('Idempotency-Key', 'bench-' + hashlib.sha256(
            (path + json.dumps(body, sort_keys=True)).encode()).hexdigest())
        response = self.client.post(f'/api/v1/sessions/{sid}/workflow', headers=headers, json=command)
        if response.status_code != 200:
            return response
        result = response.json()
        if result['error_code'] or result['result'] is None:
            return httpx.Response(503, json={'error': 'workflow_interrupted'})
        return httpx.Response(201 if operation == 'observations' else 200, json=result['result'])
