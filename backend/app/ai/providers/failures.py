"""Classify only structured provider metadata. Raw error messages are never retained."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Literal, Mapping

from app.ai.providers.health import Impact, Provider, Status


class AdapterFailure(Exception):
    def __init__(self, *, kind: Literal['http', 'timeout', 'connection', 'invalid_input', 'invalid_output', 'refusal'] = 'http',
                 status: int | None = None, code: str | None = None, retry_after: str | None = None,
                 quota_reset_at: datetime | None = None, detail: str | None = None):
        super().__init__('Provider request failed')
        self.detail = detail if detail in {'dns_failure', 'connectivity', 'timeout', 'authentication', 'invalid_model',
            'rate_limit', 'quota', 'invalid_request', 'response_parse', 'structured_validation', 'refusal',
            'service_unavailable', 'invalid_schema', 'invalid_request'} else None
        self.kind = kind
        self.status = status
        self.code = code
        self.retry_after = retry_after
        self.quota_reset_at = quota_reset_at

    @classmethod
    def from_http(cls, status: int, code: str | None, headers: Mapping[str, str], *,
                  quota_reset_at: datetime | None = None) -> 'AdapterFailure':
        retry = next((v for k, v in headers.items() if k.lower() == 'retry-after'), None)
        return cls(status=status, code=code, retry_after=retry, quota_reset_at=quota_reset_at,
                   detail='service_unavailable' if status == 503 else None)


def retry_time(value: str | None, now: datetime) -> datetime | None:
    if not value or len(value) > 100:
        return None
    try:
        if value.strip().isdigit():
            seconds = int(value.strip())
            if seconds > 31_536_000:
                return datetime.max.replace(tzinfo=timezone.utc)
            return now + timedelta(seconds=max(1, seconds))
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            return None
        return max(now + timedelta(seconds=1), date.astimezone(timezone.utc))
    except (ValueError, TypeError, OverflowError):
        return None


# Codes must explicitly describe exhausted quota. Generic RESOURCE_EXHAUSTED
# and HTTP 429 can describe short rate windows and are treated as rate limits.
QUOTA_CODES = {
    'openai': {'insufficient_quota', 'billing_hard_limit_reached', 'billing_limit_reached', 'credit_balance_exhausted',
               'organization_spend_limit_exceeded', 'project_spend_limit_exceeded', 'api_key_spend_limit_exceeded',
               'organization_usage_limit_exceeded'},
    'groq': {'insufficient_quota', 'quota_exhausted', 'daily_limit_exceeded'},
    'gemini': {'quota_exhausted', 'daily_limit_exceeded', 'billing_disabled'},
    'sarvam': {'quota_exhausted', 'insufficient_quota', 'daily_limit_exceeded'},
}
RATE_CODES = {'rate_limit_exceeded', 'rate_limit_error', 'too_many_requests', 'resource_exhausted', 'slow_down'}
INPUT_CODES = {'invalid_request_error', 'invalid_argument', 'invalid_input', 'context_length_exceeded',
               'unprocessable_entity', 'unsupported_parameter'}
UNSUPPORTED_CODES = {'model_not_found', 'unsupported_model', 'model_not_supported', 'unsupported_capability'}
REFUSAL_CODES = {'content_policy_violation', 'safety', 'refusal', 'blocked', 'content_filter',
                 'moderation_blocked', 'safety_violation', 'policy_violation'}


def classify(provider: Provider, error: AdapterFailure, now: datetime) -> tuple[str, Impact | None]:
    code = (error.code or '').lower()[:100]
    if error.kind == 'refusal' or code in REFUSAL_CODES:
        return 'refusal', None
    if error.kind in {'invalid_input', 'invalid_output'}:
        return error.kind, None
    if provider == 'freemodel':
        if code in {'upgrade_required', 'paid_plan_required', 'free_plan_restricted', 'plan_tokens_used'}:
            return 'paid_restricted', Impact(Status.DISABLED, 'billing_restricted')
        if error.status == 402:
            return 'quota_exhausted', Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted',
                                             quota_reset_at=error.quota_reset_at)
        if code in {'model_not_available', 'model_not_found', 'unsupported_model'}:
            return 'unsupported', Impact(Status.DISABLED, 'unsupported_model')
        if error.status in {401, 403} or code in {'telegram_verification_required', 'insufficient_scope'}:
            return 'auth_failed', Impact(Status.AUTH_FAILED, 'auth_failed')
        if error.status == 429 or code in {'account_rate_limit_exceeded', 'too_many_concurrent',
                                          'free_tpm_limit', 'rate_limit_exceeded'}:
            retry = retry_time(error.retry_after, now)
            # A very long server delay requires an operator reset instead of an early retry.
            if retry is not None and (retry - now).total_seconds() > 86400:
                return 'rate_limited', Impact(Status.DISABLED, 'rate_limited')
            return 'rate_limited', Impact(Status.RATE_LIMITED, 'rate_limited', retry)
    if code in UNSUPPORTED_CODES:
        return 'unsupported', Impact(Status.DISABLED, 'unsupported_model')
    if code in INPUT_CODES:
        return 'invalid_input', None
    retry = retry_time(error.retry_after, now)
    if provider == 'sarvam' and error.status == 402:
        return 'quota_exhausted', Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted')
    if code in QUOTA_CODES.get(provider, set()):
        reset = error.quota_reset_at
        if reset is not None:
            reset = reset.astimezone(timezone.utc) if reset.tzinfo is not None and reset > now else None
        return 'quota_exhausted', Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted', retry, reset)
    if error.status in {401, 403} or code in {'invalid_api_key', 'api_key_invalid', 'authentication_error', 'unauthenticated', 'permission_denied'}:
        return 'auth_failed', Impact(Status.AUTH_FAILED, 'auth_failed')
    if error.status in {400, 404, 422}:
        return 'invalid_input', None
    if error.status == 429 or code in RATE_CODES:
        return 'rate_limited', Impact(Status.RATE_LIMITED, 'rate_limited', retry)
    if error.kind in {'timeout', 'connection'} or (error.status is not None and error.status >= 500):
        return 'degraded', Impact(Status.DEGRADED, error.kind if error.kind != 'http' else 'server_error', retry)
    return 'provider_error', None
