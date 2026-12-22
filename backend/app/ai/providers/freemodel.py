"""Optional, synthetic-only FreeModel structured text adapter."""
import asyncio
import json
import logging
from math import ceil

from pydantic import BaseModel

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.freemodel_budget import Budget, MODEL_MULTIPLIERS, RESERVATION
from app.ai.providers.health import Scope
from app.ai.providers.router import Registration, RouteRequest
from app.ai.providers.text import INSTRUCTION, TextAdapter, TextExtraction, TextInput
from app.core.config import Settings

logger = logging.getLogger('pramaan.freemodel')

# Official model pages document JSON mode for both. Vision is deliberately not registered.
# Multiplier and output weight are from the official pricing table.
FREE_MODELS = MODEL_MULTIPLIERS


class FreeModelAdapter(TextAdapter):
    def __init__(self, settings: Settings, budget: Budget, *, transport=None):
        model = settings.freemodel_model
        if model not in FREE_MODELS or not settings.freemodel_api_key:
            raise ValueError('Unsupported FreeModel configuration')
        if settings.freemodel_base_url.rstrip('/') != 'https://freemodel.in/v1':
            raise ValueError('Invalid FreeModel endpoint')
        super().__init__('openai', model, settings.freemodel_api_key,
                         timeout=settings.provider_attempt_timeout_seconds, transport=transport,
                         live_enabled=settings.enable_freemodel and settings.enable_live_llm and settings.ai_mode == 'live')
        self.provider = 'freemodel'
        self.base_url = settings.freemodel_base_url.rstrip('/')
        self.budget = budget
        self.enabled = (settings.enable_freemodel and settings.freemodel_account_confirmed_free
                        and not settings.enable_paid_llm)

    def _request(self, content: TextInput, schema: type[BaseModel]):
        body = {'model': self.model, 'messages': [
            {'role': 'system', 'content': INSTRUCTION},
            {'role': 'user', 'content': json.dumps(content.model_dump(mode='json'), ensure_ascii=False)}],
            'response_format': {'type': 'json_schema', 'json_schema': {
                'name': 'text_extraction', 'strict': True, 'schema': schema.model_json_schema()}},
            'max_tokens': 2048}
        return self.base_url + '/chat/completions', {'Authorization': 'Bearer ' + self._key.get_secret_value()}, body

    def _decode(self, body: dict):
        try:
            choice = body['choices'][0]
            if (choice.get('finish_reason') in {'safety', 'refusal', 'blocked', 'content_filter'}
                    or choice['message'].get('refusal')):
                raise AdapterFailure(kind='refusal')
            if body.get('model') != self.model:
                raise AdapterFailure(kind='invalid_output', detail='structured_validation')
        except (KeyError, IndexError, TypeError, AttributeError):
            raise AdapterFailure(kind='invalid_output', detail='structured_validation') from None
        return super()._decode(body)

    async def execute(self, request: RouteRequest, schema: type[BaseModel]):
        if (not self.enabled or not request.synthetic or not request.consent or request.capability != 'text'
                or schema is not TextExtraction or not isinstance(request.content, TextInput)
                or set(request.source_ids) != {s.id for s in request.content.sources}):
            raise AdapterFailure(kind='invalid_input')
        # The gateway has a 128k context limit. Bound all serialized input before reserving.
        _, _, body = self._request(request.content, schema)
        if len(json.dumps(body, ensure_ascii=False).encode('utf-8')) > 64_000:
            raise AdapterFailure(kind='invalid_input')
        try:
            lease = await asyncio.to_thread(self.budget.reserve, self.model)
        except AdapterFailure:
            raise
        except Exception:
            logger.warning('allowance_reservation_unavailable')
            raise AdapterFailure(kind='connection') from None
        # Unknown outcomes retain the full reservation. Cancellation or process loss is conservative.
        amount = RESERVATION
        try:
            try:
                result = await super().execute(request, schema)
            except AdapterFailure as error:
                if error.status == 402 and error.code == 'tokens_exhausted':
                    from datetime import datetime, timezone
                    _, error.quota_reset_at = self.budget.cycle(datetime.now(timezone.utc))
                raise
            usage = result.usage
            if usage and usage.input_tokens is not None and usage.output_tokens is not None:
                # Reasoning tokens may be included in completion tokens. Charge an extra half
                # of completion tokens conservatively under the published reasoning formula.
                actual = ceil((usage.input_tokens + 1.5 * usage.output_tokens) * FREE_MODELS[self.model])
                amount = actual
            return result
        finally:
            try:
                await asyncio.shield(asyncio.to_thread(self.budget.settle, lease, amount))
            except Exception:
                # The reservation remains charged and its concurrency lease expires.
                logger.warning('allowance_settlement_unavailable')


def freemodel_registrations(settings: Settings, budget: Budget | None) -> tuple[Registration, ...]:
    if not (settings.enable_freemodel and settings.ai_mode == 'live' and settings.enable_live_llm
            and not settings.enable_paid_llm and settings.freemodel_account_confirmed_free
            and settings.freemodel_api_key and settings.freemodel_api_key.get_secret_value()
            and settings.freemodel_model in FREE_MODELS and budget is not None):
        return ()
    adapter = FreeModelAdapter(settings, budget)
    return (Registration(Scope('freemodel', settings.freemodel_model, 'text'), adapter, billing='free'),)
