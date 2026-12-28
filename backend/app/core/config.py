from functools import lru_cache
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.privacy import RetentionPolicy

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env', env_file_encoding='utf-8', extra='ignore', enable_decoding=False, hide_input_in_errors=True, populate_by_name=True)

    app_env: Literal['local', 'test', 'staging', 'production'] = 'local'
    ai_mode: Literal['mock', 'live'] = 'mock'
    enable_live_llm: bool = False
    enable_live_speech: bool = False
    enable_live_vision: bool = False
    enable_local_ocr: bool = False
    pdf_max_pages: int = Field(default=50, ge=1, le=200)
    pdf_render_dpi: int = Field(default=150, ge=72, le=300)
    pdf_processing_seconds: float = Field(default=45, ge=1, le=180)
    pdf_max_render_pixels: int = Field(default=12_000_000, ge=100_000, le=16_000_000)
    tesseract_executable: str = 'tesseract'
    tesseract_data_dir: str = ''
    tesseract_languages: str = 'eng'
    groq_vision_model: str = ''
    gemini_vision_model: str = ''
    openai_vision_model: str = ''
    groq_vision_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    gemini_vision_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    openai_vision_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    enable_paid_llm: bool = False
    enable_future_agi: bool = False
    enable_trajectdb_tracing: bool = False
    trajectdb_path: str = Field(default='local_data/pramaan-traces.tdb', min_length=1, max_length=1000)
    trajectdb_lib_path: str = ''
    fi_api_key: SecretStr | None = None
    fi_secret_key: SecretStr | None = None
    persistence_mode: Literal['memory', 'postgres'] = 'memory'
    auth_mode: Literal['mock', 'supabase'] = 'mock'
    database_url: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    sarvam_api_key: SecretStr | None = None
    enable_freemodel: bool = False
    freemodel_api_key: SecretStr | None = None
    freemodel_base_url: str = 'https://freemodel.in/v1'
    freemodel_model: str = 'deepseek-v4.1-flash-1017'
    freemodel_account_confirmed_free: bool = False
    freemodel_cycle_anchor: datetime | None = None
    freemodel_initial_used_tokens: int | None = Field(default=None, ge=0, le=1_000_000)
    sarvam_speech_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    groq_text_model: str = ''
    gemini_text_model: str = ''
    openai_text_model: str = ''
    groq_text_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    gemini_text_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    openai_text_billing: Literal['free', 'paid', 'unknown'] = 'unknown'
    llm_text_order: str = 'groq,gemini,openai'
    llm_vision_order: str = 'gemini,openai,groq'
    voice_provider_order: str = 'sarvam'
    provider_free_tier_allowlist: str = ''
    llm_max_calls: int = Field(default=3, ge=1, le=10)
    llm_text_deadline_seconds: float = Field(default=12, gt=0, le=120)
    llm_vision_deadline_seconds: float = Field(default=25, gt=0, le=120)
    voice_deadline_seconds: float = Field(default=25, gt=0, le=120)
    provider_rate_cooldown_seconds: int = Field(default=60, ge=1, le=86400)
    provider_degraded_cooldown_seconds: int = Field(default=60, ge=1, le=86400)
    provider_probe_grace_seconds: int = Field(default=5, ge=1, le=60)
    provider_attempt_timeout_seconds: float = Field(default=8, gt=0, le=120)
    supabase_url: str | None = None
    supabase_publishable_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = 'authenticated'
    supabase_jwks_url: str | None = None
    supabase_storage_bucket: str | None = None
    api_prefix: str = '/api/v1'
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ['http://localhost:3000', 'http://localhost:8501'])
    mock_jwt_secret: SecretStr | None = None
    mock_jwt_issuer: str = 'pramaan-local'
    mock_jwt_audience: str = 'pramaan-api'
    log_level: Literal['DEBUG', 'INFO', 'WARNING', 'ERROR'] = 'INFO'
    max_upload_bytes: int = Field(default=26_214_400, gt=0)
    privacy_retention_policy: RetentionPolicy = Field(default_factory=RetentionPolicy)

    @field_validator('freemodel_cycle_anchor', 'freemodel_initial_used_tokens', mode='before')
    @classmethod
    def empty_freemodel_account_fields(cls, value: object) -> object:
        return None if value == '' else value

    @field_validator('cors_allowed_origins', mode='before')
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(',') if origin.strip()]
        return value

    @field_validator('api_prefix')
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        if not value.startswith('/') or value.endswith('/'):
            raise ValueError('API prefix must start with / and have no trailing /')
        return value

    @model_validator(mode='after')
    def validate_local_mode(self) -> 'Settings':
        if self.freemodel_base_url.rstrip('/') != 'https://freemodel.in/v1':
            raise ValueError('FreeModel endpoint must be the official HTTPS endpoint')
        if self.freemodel_cycle_anchor is not None and self.freemodel_cycle_anchor.tzinfo is None:
            raise ValueError('FreeModel cycle anchor must include a timezone')
        if not self.gemini_api_key or not self.gemini_api_key.get_secret_value():
            self.gemini_api_key = self.google_api_key
        if self.ai_mode == 'live' and not (self.enable_live_llm or self.enable_live_speech or self.enable_live_vision):
            raise ValueError('Live mode requires explicit enablement')
        if self.enable_paid_llm and not (self.ai_mode == 'live' and self.enable_live_llm):
            raise ValueError('Paid LLM calls require explicit live enablement')
        if self.enable_trajectdb_tracing and self.app_env not in {'local', 'test'}:
            raise ValueError('TrajectDB tracing is restricted to local and test environments')
        if self.enable_live_speech and self.ai_mode != 'live':
            raise ValueError('Live speech requires explicit live mode')
        if self.enable_live_vision and self.ai_mode != 'live':
            raise ValueError('Live vision requires explicit live mode')
        if self.tesseract_languages not in {'eng', 'hin', 'ori', 'eng+hin', 'eng+ori', 'eng+hin+ori'}:
            raise ValueError('Unsupported OCR language selection')
        if self.auth_mode == 'mock' and self.app_env not in {'local', 'test'}:
            raise ValueError('Mock authentication is restricted to local and test environments')
        if self.persistence_mode == 'postgres' and not self.database_url:
            raise ValueError('PostgreSQL requires DATABASE_URL')
        if self.persistence_mode == 'postgres' and self.auth_mode == 'mock':
            raise ValueError('PostgreSQL requires Supabase authentication')
        if self.auth_mode == 'supabase':
            if self.persistence_mode != 'postgres':
                raise ValueError('Supabase authentication requires PostgreSQL profiles')
            if not (self.supabase_url and self.supabase_url.startswith('https://') and self.supabase_jwt_issuer
                    and self.supabase_jwks_url and self.supabase_service_role_key and self.supabase_publishable_key
                    and self.supabase_storage_bucket):
                raise ValueError('Supabase configuration is incomplete')
            base = self.supabase_url.rstrip('/')
            if self.supabase_jwt_issuer.rstrip('/') != base + '/auth/v1' or self.supabase_jwks_url != base + '/auth/v1/.well-known/jwks.json':
                raise ValueError('Supabase issuer and JWKS must match the configured project')
        if self.mock_jwt_secret and len(self.mock_jwt_secret.get_secret_value()) < 32:
            raise ValueError('MOCK_JWT_SECRET must contain at least 32 characters')
        if any('*' in origin for origin in self.cors_allowed_origins):
            raise ValueError('CORS origins must be explicit')
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
