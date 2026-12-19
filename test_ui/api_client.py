"""HTTP-only client for the temporary testing console."""
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from dotenv import dotenv_values


def console_setting(name: str) -> str | None:
    """Read only the requested console setting; process environment takes precedence."""
    if name in os.environ:
        return os.environ[name]
    return dotenv_values(Path(__file__).resolve().parents[1] / '.env', interpolate=False).get(name)


class ConsoleError(Exception):
    """A safe message suitable for display."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


SAFE_ERROR_CODES = frozenset({
    'unauthorized', 'forbidden', 'not_found', 'validation_error', 'invalid_source',
    'poor_evidence', 'unknown_field', 'revision_conflict', 'reason_required',
    'invalid_value', 'context_required', 'prerequisite_required', 'invalid_state',
    'unsupported_media', 'invalid_size', 'not_ready', 'profile_not_provisioned',
    'idempotency_conflict', 'provider_unavailable',
})


def trusted_url(value: str, *, allow_local: bool) -> str:
    parsed = urlsplit(value)
    local = parsed.hostname in {'localhost', '127.0.0.1', '::1'}
    if (not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
            or not (parsed.scheme == 'https' or allow_local and local and parsed.scheme == 'http')):
        raise ConsoleError('The configured service URL is invalid.')
    return value.rstrip('/')


@dataclass(repr=False)
class AuthSession:
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)


class ConsoleClient:
    def __init__(self, api_url=None, supabase_url=None, publishable_key=None, transport=None):
        self.api_url = trusted_url(api_url or console_setting('API_BASE_URL') or 'http://127.0.0.1:8000/api/v1', allow_local=True)
        self.supabase_url = supabase_url
        self.publishable_key = publishable_key
        self.transport = transport

    def _request(self, method, url, *, binary=False, **kwargs):
        try:
            with httpx.Client(timeout=httpx.Timeout(20, connect=5), follow_redirects=False, trust_env=False,
                              transport=self.transport) as client:
                response = client.request(method, url, **kwargs)
            if not 200 <= response.status_code < 300:
                request_id = response.headers.get('x-request-id', '')
                try:
                    request_id = str(UUID(request_id))
                except ValueError:
                    request_id = ''
                suffix = f' Request ID {request_id}.' if request_id else ''
                try:
                    body = response.json()
                    code = body.get('code') if isinstance(body, dict) else None
                except ValueError:
                    code = None
                label = f' ({code})' if isinstance(code, str) and code in SAFE_ERROR_CODES else ''
                raise ConsoleError(f'Service returned HTTP {response.status_code}{label}.{suffix}', response.status_code)
            if binary:
                expected = 'audio/wav' if binary is True else binary
                if response.headers.get('content-type', '').split(';')[0] != expected:
                    raise ConsoleError('The service returned an invalid binary response.')
                return response.content
            return response.json() if response.content else None
        except (httpx.HTTPError, ValueError):
            raise ConsoleError('The service could not be reached or returned an invalid response.') from None

    def _token(self, grant, body):
        supabase_url = self.supabase_url or console_setting('SUPABASE_URL')
        publishable_key = self.publishable_key or console_setting('SUPABASE_PUBLISHABLE_KEY')
        if not supabase_url or not publishable_key:
            raise ConsoleError('Supabase sign-in is not configured for this console.')
        base = trusted_url(supabase_url, allow_local=False)
        result = self._request('POST', base + '/auth/v1/token', params={'grant_type': grant},
                               headers={'apikey': publishable_key}, json=body)
        if not isinstance(result, dict) or not isinstance(result.get('access_token'), str):
            raise ConsoleError('Sign-in did not return a user session.')
        return AuthSession(result['access_token'], result.get('refresh_token'))

    def sign_in(self, email, password):
        return self._token('password', {'email': email, 'password': password})

    def refresh(self, auth):
        if not auth.refresh_token:
            raise ConsoleError('Sign in again to refresh your session.')
        return self._token('refresh_token', {'refresh_token': auth.refresh_token})

    def api(self, method, path, auth=None, key=None, **kwargs):
        if not path.startswith('/') or path.startswith('//'):
            raise ConsoleError('Invalid API path.')
        headers = {}
        if auth:
            headers['Authorization'] = 'Bearer ' + auth.access_token
        if key:
            headers['Idempotency-Key'] = key
        return self._request(method, self.api_url + path, headers=headers, **kwargs)


def resource_id(value):
    try:
        return str(UUID(str(value)))
    except ValueError:
        raise ConsoleError('Enter a valid resource UUID.') from None
