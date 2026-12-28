"""Capability-aware, bounded routing. Adapters are injected; no SDKs are imported."""
import asyncio
from dataclasses import dataclass, field
import logging
import time
from typing import Literal, Protocol, cast
from uuid import UUID

from pydantic import BaseModel, ValidationError

from app.ai.observability import DiagnosticsReport, Observability, ProviderStatusReport, Run
from app.ai.providers.failures import AdapterFailure, classify
from app.ai.providers.health import Capability, HealthRegistry, Provider, Scope, Status
from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger('pramaan.provider_routing')


@dataclass(frozen=True)
class RouteRequest:
    request_id: UUID
    capability: Capability
    content: object = field(repr=False)
    source_ids: tuple[UUID, ...] = ()
    consent: bool = False
    approved_scopes: tuple[Scope, ...] | None = None
    max_attempts: int | None = None
    synthetic: bool = False

    def __post_init__(self):
        if not isinstance(self.request_id, UUID) or self.capability not in {'text', 'vision', 'stt', 'tts'}:
            raise ValueError('Invalid routing request')
        if any(not isinstance(source, UUID) for source in self.source_ids):
            raise ValueError('Invalid source identifier')
        if self.max_attempts is not None and not 1 <= self.max_attempts <= 10:
            raise ValueError('Invalid attempt budget')


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


@dataclass(frozen=True)
class AdapterResult:
    payload: object = field(repr=False)
    source_ids: tuple[UUID, ...] = ()
    usage: TokenUsage | None = None


class Adapter(Protocol):
    is_mock: bool

    async def execute(self, request: RouteRequest, schema: type[BaseModel]) -> AdapterResult: ...


@dataclass(frozen=True)
class Registration:
    scope: Scope
    adapter: Adapter = field(repr=False)
    structured: bool = True
    billing: Literal['free', 'paid', 'unknown'] = 'unknown'


@dataclass(frozen=True)
class RouteResult:
    value: BaseModel = field(repr=False)
    scope: Scope
    attempts: int
    latency_ms: float
    usage: TokenUsage | None = None
    trace_id: UUID | None = None


class ProviderUnavailable(AppError):
    def __init__(self):
        super().__init__(503, 'provider_unavailable', 'AI processing is unavailable. Retry or provide evidence manually.')


class ProviderRouter:
    def __init__(self, settings: Settings, registry: HealthRegistry, registrations: tuple[Registration, ...] = (),
                 observability: Observability | None = None):
        self.settings = settings
        self.registry = registry
        self.registrations = registrations
        self.observability = observability or Observability()
        identities = [(r.scope.provider, r.scope.capability) for r in registrations]
        if len(set(identities)) != len(identities):
            raise ValueError('Register one model per provider and capability')
        self.orders = {
            'text': self._order(settings.llm_text_order, {'groq', 'gemini', 'openai', 'freemodel'}),
            'vision': self._order(settings.llm_vision_order, {'groq', 'gemini', 'openai', 'freemodel'}),
            'stt': self._order(settings.voice_provider_order, {'sarvam'}),
            'tts': self._order(settings.voice_provider_order, {'sarvam'}),
        }
        self.free = set(self._order(settings.provider_free_tier_allowlist, {'groq', 'gemini', 'openai', 'sarvam', 'freemodel'}))

    @staticmethod
    def _order(value: str, allowed: set[str]) -> tuple[str, ...]:
        names = tuple(x.strip().lower() for x in value.split(',') if x.strip())
        if len(names) != len(set(names)) or not set(names) <= allowed:
            raise ValueError('Invalid provider order or allowlist')
        return names

    def _policy(self, registration: Registration, request: RouteRequest) -> str | None:
        if registration.scope.capability != request.capability or not registration.structured:
            return 'capability'
        if not request.consent:
            return 'consent'
        if registration.scope.provider == 'freemodel' and (not self.settings.enable_freemodel or not request.synthetic):
            return 'synthetic_only'
        if self.settings.ai_mode == 'mock' and not registration.adapter.is_mock:
            return 'mock_mode'
        if not registration.adapter.is_mock:
            enabled = (self.settings.enable_live_speech if request.capability in {'stt', 'tts'}
                       else self.settings.enable_live_vision if request.capability == 'vision'
                       else self.settings.enable_live_llm)
            if not enabled:
                return 'mock_mode'
        if registration.billing == 'unknown' or registration.billing == 'paid' and not self.settings.enable_paid_llm:
            return 'billing_policy'
        if not registration.adapter.is_mock and registration.billing == 'free' and registration.scope.provider not in self.free:
            return 'free_tier_not_authorized'
        return None

    async def route(self, request: RouteRequest, schema: type[BaseModel]) -> RouteResult:
        started = time.monotonic()
        run = Run()
        budget = (self.settings.llm_text_deadline_seconds if request.capability == 'text' else
                  self.settings.llm_vision_deadline_seconds if request.capability == 'vision' else
                  self.settings.voice_deadline_seconds)
        try:
            with self.observability.span('ai.extraction', {'trace_id': str(run.trace_id),
                    'capability': request.capability}) as annotate:
                try:
                    async with asyncio.timeout(budget):
                        result = await self._route(request, schema, started, started + budget, run)
                    run.outcome = 'success'
                    run.selected_provider = result.scope.provider
                    annotate({'provider': result.scope.provider, 'model_fingerprint': result.scope.log_id().split(':')[-1],
                              'input_tokens': result.usage.input_tokens if result.usage else None,
                              'output_tokens': result.usage.output_tokens if result.usage else None,
                              'cost_usd': result.usage.estimated_cost_usd if result.usage else None})
                    return RouteResult(result.value, result.scope, result.attempts, result.latency_ms,
                                       result.usage, run.trace_id)
                except asyncio.CancelledError:
                    run.outcome = 'cancelled'
                    raise
                except AppError as error:
                    if error.code == 'ai_request_refused':
                        run.outcome = 'refusal'
                    elif error.code == 'invalid_ai_request':
                        run.outcome = 'invalid_input'
                    raise
                finally:
                    fallback_reason = next((a.outcome for a in run.attempts if a.outcome != 'success'), None)
                    if fallback_reason is None and run.skipped:
                        fallback_reason = run.skipped[0].reason
                    annotate({'outcome': run.outcome, 'attempts': len(run.attempts),
                              'reason': fallback_reason,
                              'duration_ms': (time.monotonic() - started) * 1000})
        except (TimeoutError, ProviderUnavailable):
            logger.info('request=%s outcome=unavailable latency_ms=%.1f', request.request_id, (time.monotonic() - started) * 1000)
            raise ProviderUnavailable() from None
        except AppError as error:
            logger.info('request=%s outcome=%s latency_ms=%.1f', request.request_id, error.code,
                        (time.monotonic() - started) * 1000)
            raise
        finally:
            try:
                self.observability.publish(run, (time.monotonic() - started) * 1000)
            except Exception:
                logger.warning('diagnostics_publish_failed')

    def diagnostics(self) -> DiagnosticsReport:
        providers = []
        for registration in self.registrations:
            scope = registration.scope
            try:
                global_state = self.registry.peek(Scope.provider_wide(scope.provider))
                state = self.registry.peek(scope)
                status = (global_state.status.value if global_state and global_state.status != Status.AVAILABLE
                          else state.status.value if state else 'unobserved')
            except Exception:
                status = 'registry_unavailable'
            policy = self._policy(registration, RouteRequest(UUID(int=0), scope.capability, None, consent=True)) if scope.capability != 'all' else 'capability'
            providers.append(ProviderStatusReport(provider=scope.provider, capability=scope.capability,
                model_fingerprint=scope.log_id().split(':')[-1], status=status, policy=policy))
        for provider in ('groq', 'gemini', 'openai'):
            if not any(p.provider == provider and p.capability == 'text' for p in providers):
                providers.append(ProviderStatusReport(provider=provider, capability='text',
                    model_fingerprint=None, status='unconfigured', policy='not_registered'))
        return DiagnosticsReport(future_agi=self.observability.status, providers=providers,
                                 recent=self.observability.recent())

    async def _route(self, request: RouteRequest, schema: type[BaseModel], started: float, deadline: float, run: Run) -> RouteResult:
        attempts = 0
        for name in self.orders[request.capability]:
            provider = cast(Provider, name)  # _order validates against the provider allowlist.
            registration = next((r for r in self.registrations if r.scope.provider == provider
                                 and r.scope.capability == request.capability), None)
            if registration is None:
                run.skip(provider, 'not_registered')
                logger.info('request=%s provider=%s skipped=not_registered', request.request_id, provider)
                continue
            if request.approved_scopes is not None and registration.scope not in request.approved_scopes:
                run.skip(provider, 'consent')
                continue
            reason = self._policy(registration, request)
            if reason:
                run.skip(provider, reason)
                logger.info('request=%s scope=%s skipped=%s', request.request_id, registration.scope.log_id(), reason)
                continue
            remaining = deadline - time.monotonic()
            if attempts >= min(self.settings.llm_max_calls, request.max_attempts or self.settings.llm_max_calls) or remaining <= 0:
                break
            global_lease, reason = await self._acquire(Scope.provider_wide(provider), remaining)
            if global_lease is None:
                run.skip(provider, reason)
                logger.info('request=%s provider=%s skipped=provider_%s', request.request_id, provider, reason)
                continue
            try:
                lease, reason = await self._acquire(registration.scope, remaining)
            except (ProviderUnavailable, asyncio.CancelledError):
                if global_lease.probe_token:
                    await self._update(self.registry.neutral, global_lease)
                raise
            if lease is None:
                run.skip(provider, reason)
                if global_lease.probe_token:
                    await self._update(self.registry.neutral, global_lease)
                logger.info('request=%s scope=%s skipped=%s', request.request_id, registration.scope.log_id(), reason)
                continue
            attempt_started = time.monotonic()
            try:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderUnavailable()
                attempts += 1
                logger.info('request=%s selected=%s attempt=%d recovery=%s', request.request_id,
                            registration.scope.log_id(), attempts, bool(lease.probe_token or global_lease.probe_token))
                with self.observability.span('ai.attempt', {'trace_id': str(run.trace_id), 'provider': provider,
                        'model_fingerprint': registration.scope.log_id().split(':')[-1],
                        'capability': request.capability, 'attempt': attempts}) as annotate:
                    try:
                        attempt_budget = max(0.001, remaining - min(0.05, remaining * 0.1))
                        result = await asyncio.wait_for(registration.adapter.execute(request, schema),
                            timeout=min(attempt_budget, self.settings.provider_attempt_timeout_seconds))
                        empty_candidates = result.payload == {'candidates': []}
                        if not set(result.source_ids) <= set(request.source_ids) or (request.source_ids and not result.source_ids and not empty_candidates):
                            raise AdapterFailure(kind='invalid_output', detail='structured_validation')
                        if isinstance(result.payload, dict) and not set(result.payload) <= set(schema.model_fields):
                            raise AdapterFailure(kind='invalid_output')
                        try:
                            value = schema.model_validate(result.payload)
                        except ValidationError:
                            raise AdapterFailure(kind='invalid_output', detail='structured_validation') from None
                    except (AdapterFailure, TimeoutError) as exc:
                        failure = exc if isinstance(exc, AdapterFailure) else AdapterFailure(kind='timeout')
                        category, _ = classify(provider, failure, self.registry.clock())
                        traced_category = 'timeout' if failure.kind == 'timeout' else category
                        annotate({'outcome': traced_category, 'validation': 'invalid' if category == 'invalid_output' else None,
                                  'duration_ms': (time.monotonic() - attempt_started) * 1000})
                        raise
                    else:
                        annotate({'outcome': 'success', 'validation': 'valid', 'duration_ms': (time.monotonic() - attempt_started) * 1000,
                                  'input_tokens': result.usage.input_tokens if result.usage else None,
                                  'output_tokens': result.usage.output_tokens if result.usage else None,
                                  'cost_usd': result.usage.estimated_cost_usd if result.usage else None})
                run.attempt(registration.scope, 'success', (time.monotonic() - attempt_started) * 1000, result.usage)
                await self._update(self.registry.success, lease)
                await self._update(self.registry.success, global_lease)
                logger.info('request=%s scope=%s outcome=success attempts=%d latency_ms=%.1f total_ms=%.1f input_tokens=%s output_tokens=%s cost_usd=%s',
                            request.request_id, registration.scope.log_id(), attempts,
                            (time.monotonic() - attempt_started) * 1000, (time.monotonic() - started) * 1000,
                            result.usage.input_tokens if result.usage else None,
                            result.usage.output_tokens if result.usage else None,
                            result.usage.estimated_cost_usd if result.usage else None)
                return RouteResult(value, registration.scope, attempts, (time.monotonic() - started) * 1000, result.usage)
            except (AdapterFailure, TimeoutError) as exc:
                failure = exc if isinstance(exc, AdapterFailure) else AdapterFailure(kind='timeout')
                category, impact = classify(provider, failure, self.registry.clock())
                run.attempt(registration.scope, category, (time.monotonic() - attempt_started) * 1000, failure=failure)
                if impact:
                    if impact.status in {Status.AUTH_FAILED, Status.QUOTA_EXHAUSTED} or (
                            provider == 'freemodel' and impact.status == Status.RATE_LIMITED):
                        await self._update(self.registry.failure, global_lease, impact)
                    else:
                        await self._update(self.registry.failure, lease, impact)
                        if global_lease.probe_token:
                            await self._update(self.registry.failure, global_lease, impact)
                logger.info('request=%s scope=%s outcome=%s attempts=%d latency_ms=%.1f',
                            request.request_id, registration.scope.log_id(), category, attempts,
                            (time.monotonic() - attempt_started) * 1000)
                # A malformed FreeModel response may be an unstructured safety refusal.
                # Do not send it to another provider for a second attempt.
                if category in {'invalid_input', 'refusal', 'provider_error'} or (
                        provider == 'freemodel' and category == 'invalid_output'):
                    if category == 'invalid_input':
                        raise AppError(422, 'invalid_ai_request', 'The AI request is invalid.') from None
                    if category == 'refusal':
                        raise AppError(403, 'ai_request_refused', 'The AI request cannot be processed.') from None
                    raise ProviderUnavailable() from None
            except (ProviderUnavailable, asyncio.CancelledError):
                raise
            except Exception:
                run.attempt(registration.scope, 'adapter_error', (time.monotonic() - attempt_started) * 1000)
                logger.warning('request=%s scope=%s outcome=adapter_error', request.request_id, registration.scope.log_id())
                raise ProviderUnavailable() from None
            finally:
                try:
                    if lease.probe_token:
                        await self._update(self.registry.neutral, lease)
                finally:
                    if global_lease.probe_token:
                        await self._update(self.registry.neutral, global_lease)
        logger.info('request=%s outcome=exhausted attempts=%d latency_ms=%.1f', request.request_id, attempts,
                    (time.monotonic() - started) * 1000)
        raise ProviderUnavailable()

    @staticmethod
    async def _update(function, *args):
        try:
            await asyncio.to_thread(function, *args)
        except Exception:
            logger.warning('provider_health_update_failed')
            raise ProviderUnavailable() from None

    async def _acquire(self, scope: Scope, seconds: float):
        try:
            return await asyncio.to_thread(self.registry.acquire, scope, lease_seconds=seconds)
        except Exception:
            logger.warning('provider_health_acquire_failed')
            raise ProviderUnavailable() from None
