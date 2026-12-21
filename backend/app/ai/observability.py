"""Best-effort, metadata-only tracing and bounded process-local diagnostics."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import logging
import math
import os
import re
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict

from app.ai.providers.health import Scope
from app.core.config import Settings

logger = logging.getLogger('pramaan.observability')
_local_only: ContextVar[bool] = ContextVar('pramaan_local_observability', default=False)
SpanName = Literal['ai.extraction', 'ai.attempt', 'intelligence.evaluate', 'image.quality', 'image.ocr', 'vision.extract', 'document.extract', 'workflow.execute', 'workflow.node']
SAFE_ATTRIBUTES = frozenset({'trace_id', 'provider', 'model_fingerprint', 'capability', 'attempt',
                            'outcome', 'reason', 'duration_ms', 'input_tokens', 'output_tokens',
                            'cost_usd', 'attempts', 'pages', 'ocr_pages', 'node', 'validation'})
SAFE_ENUMS = {
    'provider': {'groq', 'gemini', 'openai', 'sarvam', 'freemodel'},
    'capability': {'text', 'vision', 'stt', 'tts'},
    'node': {'load', 'speech', 'image', 'document', 'typed', 'human', 'resume', 'refresh',
             'awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
             'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested'},
    'validation': {'valid', 'invalid'},
    'outcome': {'success', 'unavailable', 'cancelled', 'invalid_output', 'invalid_input', 'refusal',
                'unsupported', 'auth_failed', 'rate_limited', 'quota_exhausted', 'degraded', 'provider_error',
                'awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
                'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested',
                'adapter_error', 'paid_restricted'},
    'reason': {'not_registered', 'capability', 'consent', 'mock_mode', 'billing_policy', 'free_tier_not_authorized',
               'deadline', 'disabled', 'auth_failed', 'quota_reset_unknown', 'cooldown', 'recovery_in_progress',
               'available', 'recovery', 'synthetic_only', 'rate_limited', 'quota_exhausted',
               'degraded', 'unsupported', 'invalid_output', 'adapter_error', 'provider_error'},
}


def safe_attributes(attributes: dict) -> dict:
    result = {}
    for key, value in attributes.items():
        if key not in SAFE_ATTRIBUTES:
            continue
        if key in SAFE_ENUMS:
            if isinstance(value, str) and value in SAFE_ENUMS[key]:
                result[key] = value
        elif key == 'trace_id':
            try:
                result[key] = str(UUID(str(value)))
            except (ValueError, TypeError):
                pass
        elif key == 'model_fingerprint':
            if isinstance(value, str) and re.fullmatch(r'[a-f0-9]{12}', value):
                result[key] = value
        elif type(value) in (int, float) and 0 <= value <= 1e12 and math.isfinite(value):
            result[key] = value
    return result


class AttemptReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    provider: str
    model_fingerprint: str
    outcome: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class SkippedReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    provider: str
    reason: str


class RouteReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    trace_id: UUID
    selected_provider: str | None = None
    outcome: str = 'unavailable'
    fallback_reason: str | None = None
    latency_ms: float = 0
    attempts: tuple[AttemptReport, ...] = ()
    skipped: tuple[SkippedReport, ...] = ()


class ProviderStatusReport(BaseModel):
    provider: str
    capability: str
    model_fingerprint: str | None
    status: str
    policy: str | None = None


class DiagnosticsReport(BaseModel):
    future_agi: str
    providers: list[ProviderStatusReport]
    recent: list[RouteReport]


@dataclass
class Run:
    trace_id: UUID = field(default_factory=uuid4)
    selected_provider: str | None = None
    outcome: str = 'unavailable'
    attempts: list[AttemptReport] = field(default_factory=list)
    skipped: list[SkippedReport] = field(default_factory=list)

    def attempt(self, scope: Scope, outcome: str, latency_ms: float, usage=None):
        self.attempts.append(AttemptReport(provider=scope.provider, model_fingerprint=scope.log_id().split(':')[-1],
            outcome=outcome, latency_ms=round(latency_ms, 1),
            input_tokens=usage.input_tokens if usage else None, output_tokens=usage.output_tokens if usage else None,
            estimated_cost_usd=usage.estimated_cost_usd if usage else None))

    def skip(self, provider: str, reason: str):
        self.skipped.append(SkippedReport(provider=provider, reason=reason))


class FutureAgiSink:
    """Manual spans only. Never install auto-instrumentors or attach application payloads."""
    def __init__(self, provider):
        self.provider = provider
        self.tracer = provider.get_tracer('pramaan.ai')

    @classmethod
    def create(cls, settings: Settings):
        if not settings.fi_api_key or not settings.fi_secret_key:
            raise ValueError('Missing tracing credentials')
        # SDK 1.5.2 reads these variables for its HTTP destination.
        if any(os.getenv(name, 'https://api.futureagi.com').rstrip('/') != 'https://api.futureagi.com'
               for name in ('FI_BASE_URL', 'FI_TRACES_URL')):
            raise ValueError('Unapproved trace destination')
        if os.getenv('FI_PROJECT_VERSION_NAME', 'DEFAULT_PROJECT_VERSION_NAME') != 'DEFAULT_PROJECT_VERSION_NAME':
            raise ValueError('Unapproved trace resource metadata')
        from fi_instrumentation import register
        from fi_instrumentation.fi_types import ProjectType
        provider = register(project_name='pramaan-ai', project_type=ProjectType.OBSERVE, batch=True,
            set_global_tracer_provider=False, verbose=False, timeout=2, export_timeout_millis=2000,
            max_queue_size=256, max_export_batch_size=64,
            headers={'X-Api-Key': settings.fi_api_key.get_secret_value(),
                     'X-Secret-Key': settings.fi_secret_key.get_secret_value()})
        return cls(provider)

    def span(self, name, attributes, root):
        from opentelemetry.context import Context
        return self.tracer.start_as_current_span(name, attributes=attributes,
            context=Context() if root else None, record_exception=False, set_status_on_exception=False)

    def close(self):
        self.provider.shutdown()


class Observability:
    def __init__(self, sink=None, status='disabled'):
        self.sink, self.status = sink, status
        self._reports: deque[RouteReport] = deque(maxlen=100)
        self._lock = Lock()

    @classmethod
    def from_settings(cls, settings: Settings):
        if not settings.enable_future_agi:
            return cls()
        try:
            return cls(FutureAgiSink.create(settings), 'configured')
        except Exception:
            logger.warning('future_agi_initialization_failed')
            return cls(status='unavailable')

    @contextmanager
    def local_only(self):
        """Suppress hosted exports for the current operation and its child tasks."""
        token = _local_only.set(True)
        try:
            yield
        finally:
            _local_only.reset(token)

    @contextmanager
    def span(self, name: SpanName, attributes: dict, *, root=False):
        # Callers supply only fixed enums, generated IDs, fingerprints and numeric metrics.
        safe = safe_attributes(attributes)
        manager = None
        span = None
        if self.status == 'configured' and self.sink and not _local_only.get() and name in {'ai.extraction', 'ai.attempt', 'intelligence.evaluate', 'image.quality', 'image.ocr', 'vision.extract', 'document.extract', 'workflow.execute', 'workflow.node'}:
            try:
                manager = self.sink.span(name, safe, root)
                span = manager.__enter__()
            except Exception:
                manager = None
                logger.warning('trace_start_failed')
        def annotate(values):
            if span:
                try:
                    span.set_attributes(safe_attributes(values))
                except Exception:
                    logger.warning('trace_attribute_failed')
        try:
            yield annotate
        finally:
            if manager:
                try:
                    # Do not pass application exceptions to an exporter.
                    manager.__exit__(None, None, None)
                except Exception:
                    logger.warning('trace_end_failed')

    def publish(self, run: Run, latency_ms: float):
        reason = next((a.outcome for a in run.attempts if a.outcome != 'success'), None)
        if reason is None and run.skipped:
            reason = run.skipped[0].reason
        report = RouteReport(trace_id=run.trace_id, selected_provider=run.selected_provider, outcome=run.outcome,
            fallback_reason=reason,
            latency_ms=round(latency_ms, 1), attempts=tuple(run.attempts), skipped=tuple(run.skipped))
        with self._lock:
            self._reports.appendleft(report)

    def recent(self) -> list[RouteReport]:
        with self._lock:
            return list(self._reports)

    def close(self):
        if self.sink:
            try:
                self.sink.close()
            except Exception:
                logger.warning('trace_shutdown_failed')
