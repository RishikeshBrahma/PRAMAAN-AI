"""Best-effort, metadata-only tracing and bounded process-local diagnostics."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
import logging
import math
import os
import re
from threading import Lock, Thread
from time import monotonic, time_ns
from typing import Literal, get_args
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict

from app.ai.providers.health import Scope
from app.core.config import Settings

logger = logging.getLogger('pramaan.observability')
_local_only: ContextVar[bool] = ContextVar('pramaan_local_observability', default=False)
_correlation: ContextVar[str | None] = ContextVar('pramaan_trace_correlation', default=None)
_active_spans: ContextVar[tuple] = ContextVar('pramaan_active_spans', default=())
_local_span_ids: ContextVar[tuple[str, ...]] = ContextVar('pramaan_local_span_ids', default=())
SpanName = Literal[
    'ai.extraction', 'ai.attempt', 'intelligence.evaluate', 'image.quality', 'image.ocr',
    'vision.extract', 'document.extract', 'workflow.execute', 'workflow.node', 'evidence.ingest',
    'privacy.screen', 'privacy.validate', 'speech.process', 'speech.synthesize', 'observation.extract',
    'observation.record', 'observation.confirm', 'evidence.graph', 'evidence.plan', 'image.process',
    'document.process', 'dossier.generate', 'expert.review', 'validation.rule', 'validation.contradiction',
    'observation.normalize',
]
SPAN_NAMES = frozenset(get_args(SpanName))
SAFE_ATTRIBUTES = frozenset({'trace_id', 'correlation_id', 'provider', 'model_fingerprint', 'capability', 'attempt',
                            'outcome', 'reason', 'duration_ms', 'input_tokens', 'output_tokens',
                            'cost_usd', 'attempts', 'pages', 'ocr_pages', 'node', 'validation', 'validation_code',
                            'code', 'end_time_ns'})
SAFE_ENUMS = {
    'provider': {'groq', 'gemini', 'openai', 'sarvam', 'freemodel'},
    'capability': {'text', 'vision', 'stt', 'tts'},
    'node': {'load', 'speech', 'image', 'document', 'typed', 'human', 'resume', 'refresh',
             'awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
             'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested',
             'deterministic_validation'},
    'validation': {'valid', 'invalid'},
    'validation_code': {'required', 'source', 'range', 'rectangle_area', 'tolerance'},
    'code': {'provider_unavailable', 'workflow_deadline', 'user_interrupted', 'timeout', 'missing', 'unconfirmed',
             'contradiction', 'invalid', 'source_required', 'context_clarification', 'rule_fail', 'rule_unknown',
             'outside_authority', 'unresolved_evidence', 'revision_conflict', 'invalid_source', 'invalid_value',
             'unknown_field', 'poor_evidence', 'context_required', 'required', 'source', 'range',
             'rectangle_area', 'tolerance'},
    'outcome': {'success', 'unavailable', 'cancelled', 'invalid_output', 'invalid_input', 'refusal',
                'unsupported', 'auth_failed', 'rate_limited', 'quota_exhausted', 'degraded', 'provider_error',
                'awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
                'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested',
                'adapter_error', 'paid_restricted', 'timeout', 'validation_failure', 'missing_evidence',
                'contradiction', 'needs_review'},
    'reason': {'not_registered', 'capability', 'consent', 'mock_mode', 'billing_policy', 'free_tier_not_authorized',
               'deadline', 'disabled', 'auth_failed', 'quota_reset_unknown', 'cooldown', 'recovery_in_progress',
               'available', 'recovery', 'synthetic_only', 'rate_limited', 'quota_exhausted',
               'degraded', 'unsupported', 'invalid_output', 'adapter_error', 'provider_error', 'safe_escalation',
               'review_required', 'rework_requested'},
}


def safe_attributes(attributes: dict) -> dict:
    result = {}
    for key, value in attributes.items():
        if key not in SAFE_ATTRIBUTES:
            continue
        if key in SAFE_ENUMS:
            if isinstance(value, str) and value in SAFE_ENUMS[key]:
                result[key] = value
        elif key in {'trace_id', 'correlation_id'}:
            try:
                result[key] = str(UUID(str(value)))
            except (ValueError, TypeError):
                pass
        elif key == 'model_fingerprint':
            if isinstance(value, str) and re.fullmatch(r'[a-f0-9]{12}', value):
                result[key] = value
        elif key == 'end_time_ns':
            if type(value) is int and 0 <= value <= 2_000_000_000_000_000_000:
                result[key] = value
        elif type(value) in (int, float) and 0 <= value <= 1e12 and math.isfinite(value):
            result[key] = value
    return result


class AttemptReport(BaseModel):
    model_config = ConfigDict(frozen=True)
    provider: str
    model_fingerprint: str
    outcome: str
    failure_detail: str | None = None
    http_status: int | None = None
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

    def attempt(self, scope: Scope, outcome: str, latency_ms: float, usage=None, failure=None):
        self.attempts.append(AttemptReport(provider=scope.provider, model_fingerprint=scope.log_id().split(':')[-1],
            outcome=outcome, failure_detail=failure.detail if failure else None,
            http_status=failure.status if failure else None, latency_ms=round(latency_ms, 1),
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
        try:
            self.provider.force_flush(timeout_millis=1500)
        finally:
            self.provider.shutdown()


class Observability:
    def __init__(self, sink=None, status='disabled', trajectory_store=None):
        self.sink, self.status = sink, status
        self.trajectory_store = trajectory_store
        self._reports: deque[RouteReport] = deque(maxlen=100)
        self._lock = Lock()
        self._closed = False

    @classmethod
    def from_settings(cls, settings: Settings, trajectory_store=None):
        if not settings.enable_future_agi:
            return cls(trajectory_store=trajectory_store)
        try:
            return cls(FutureAgiSink.create(settings), 'configured', trajectory_store)
        except Exception:
            logger.warning('future_agi_initialization_failed')
            return cls(status='unavailable', trajectory_store=trajectory_store)

    @contextmanager
    def local_only(self):
        """Suppress hosted exports for the current operation and its child tasks."""
        token = _local_only.set(True)
        try:
            yield
        finally:
            _local_only.reset(token)

    @contextmanager
    def session_trace(self, session_id: UUID):
        """Bind spans emitted inside a request to an existing session UUID."""
        token = _correlation.set(str(session_id))
        try:
            yield
        finally:
            _correlation.reset(token)

    @contextmanager
    def span(self, name: SpanName, attributes: dict, *, root=False):
        hosted = self.status == 'configured' and self.sink is not None and not _local_only.get()
        local = self.trajectory_store is not None and self.trajectory_store.enabled
        if (not (hosted or local) or self._closed or name not in SPAN_NAMES):
            yield lambda values: None
            return
        safe = safe_attributes(attributes)
        active = _active_spans.get()
        identity = (name, safe.get('node'), safe.get('provider'), safe.get('validation_code'))
        if identity in active:
            yield lambda values: None
            return
        # Detach top-level operations from ambient instrumentation. Nested calls
        # always inherit the current workflow, even across LangGraph nodes.
        correlation = _correlation.get()
        correlation_token = None
        if correlation is None:
            correlation = (safe.get('trace_id') if root else None) or str(uuid4())
            correlation_token = _correlation.set(correlation)
        safe['correlation_id'] = correlation
        trace_id = UUID(correlation).hex
        safe['trace_id'] = str(UUID(correlation))
        active_token = _active_spans.set((*active, identity))
        parent_ids = _local_span_ids.get()
        span_id = uuid4().hex[:16]
        parent_span_id = parent_ids[-1] if parent_ids else None
        span_ids_token = _local_span_ids.set((*parent_ids, span_id))
        local_started_ns = time_ns()
        local_started = monotonic()
        local_attributes = dict(safe)
        span = None
        manager = None
        if hosted:
            try:
                manager = self.sink.span(name, safe, not active)
                span = manager.__enter__()
            except Exception:
                manager = None
                span = None
                logger.warning('trace_start_failed')

        def annotate(values):
            nonlocal local_attributes
            updates = safe_attributes(values)
            local_attributes.update(updates)
            if span:
                try:
                    hosted_updates = dict(updates)
                    hosted_updates.pop('correlation_id', None)
                    span.set_attributes(hosted_updates)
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
            if local and self.trajectory_store is not None:
                ended_ns = time_ns()
                local_attributes['end_time_ns'] = ended_ns
                local_attributes['duration_ms'] = max(0.0, (monotonic() - local_started) * 1000)
                try:
                    self.trajectory_store.record({
                        'trace_id': trace_id, 'span_id': span_id, 'parent_span_id': parent_span_id,
                        'name': name, 'kind': 'TOOL', 'start_ns': local_started_ns,
                        'duration_ms': local_attributes['duration_ms'], 'attributes': local_attributes,
                    })
                except Exception:
                    logger.warning('trajectdb_enqueue_failed')
            _local_span_ids.reset(span_ids_token)
            _active_spans.reset(active_token)
            if correlation_token is not None:
                _correlation.reset(correlation_token)

    @contextmanager
    def operation(self, name: SpanName):
        """Fixed-name service boundary. Never inspect arguments or return values."""
        started = monotonic()
        with self.span(name, {}) as annotate:
            try:
                yield
            except Exception as exc:
                annotate(_failure_metadata(exc))
                raise
            else:
                annotate({'outcome': 'success'})
            finally:
                annotate({'duration_ms': (monotonic() - started) * 1000})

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

    def close(self, timeout_seconds: float = 2.5):
        with self._lock:
            if self._closed:
                return
            self._closed = True
        if not self.sink and not self.trajectory_store:
            return
        def shutdown():
            if self.sink:
                try:
                    self.sink.close()
                except Exception:
                    logger.warning('trace_shutdown_failed')
            if self.trajectory_store:
                try:
                    self.trajectory_store.close()
                except Exception:
                    logger.warning('trajectdb_shutdown_failed')
        # Bound the caller even if an SDK/exporter ignores its transport deadline.
        worker = Thread(target=shutdown, name='pramaan-trace-shutdown', daemon=True)
        try:
            worker.start()
        except RuntimeError:
            logger.warning('trace_shutdown_unavailable')
            return
        worker.join(max(0, min(timeout_seconds, 2.5)))
        if worker.is_alive():
            logger.warning('trace_shutdown_deadline')


def _failure_metadata(exc: Exception) -> dict:
    """Map exception types/codes to fixed, non-payload telemetry."""
    class_name = type(exc).__name__
    if isinstance(exc, TimeoutError) or class_name in {'ReadTimeout', 'ConnectTimeout'}:
        return {'outcome': 'timeout', 'code': 'timeout', 'reason': 'deadline'}
    if class_name == 'AdapterFailure':
        if getattr(exc, 'kind', None) == 'timeout' or getattr(exc, 'detail', None) == 'timeout':
            return {'outcome': 'timeout', 'code': 'timeout', 'reason': 'deadline'}
        if getattr(exc, 'kind', None) == 'invalid_output':
            return {'outcome': 'validation_failure', 'code': 'rule_fail', 'validation': 'invalid'}
        return {'outcome': 'provider_error', 'reason': 'provider_error'}
    if class_name == 'ProviderUnavailable':
        return {'outcome': 'provider_error', 'code': 'provider_unavailable', 'reason': 'provider_error'}
    error_code = getattr(exc, 'code', None)
    if error_code == 'workflow_deadline':
        return {'outcome': 'timeout', 'code': 'workflow_deadline', 'reason': 'deadline'}
    if error_code in {'provider_unavailable'}:
        return {'outcome': 'provider_error', 'code': error_code, 'reason': 'provider_error'}
    if error_code in {'invalid_value', 'invalid_source', 'unknown_field', 'poor_evidence', 'context_required'}:
        return {'outcome': 'validation_failure', 'code': error_code, 'validation': 'invalid'}
    return {'outcome': 'unavailable'}


def observed(name: SpanName):
    """Instrument a synchronous service method using its existing observability instance."""
    def decorate(function):
        @wraps(function)
        def wrapped(self, *args, **kwargs):
            obs = getattr(self, 'observability', None) or self.obs
            with obs.operation(name):
                return function(self, *args, **kwargs)
        return wrapped
    return decorate
