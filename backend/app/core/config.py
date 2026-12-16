from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env', env_file_encoding='utf-8', extra='ignore', enable_decoding=False)

    app_env: Literal['local', 'test', 'staging', 'production'] = 'local'
    ai_mode: Literal['mock'] = 'mock'
    api_prefix: str = '/api/v1'
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ['http://localhost:3000', 'http://localhost:8501'])
    mock_jwt_secret: SecretStr | None = None
    mock_jwt_issuer: str = 'pramaan-local'
    mock_jwt_audience: str = 'pramaan-api'
    log_level: Literal['DEBUG', 'INFO', 'WARNING', 'ERROR'] = 'INFO'
    max_upload_bytes: int = Field(default=26_214_400, gt=0)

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
        if self.app_env not in {'local', 'test'}:
            raise ValueError('Phase 2 mock authentication is restricted to local and test environments')
        if self.mock_jwt_secret and len(self.mock_jwt_secret.get_secret_value()) < 32:
            raise ValueError('MOCK_JWT_SECRET must contain at least 32 characters')
        if any('*' in origin for origin in self.cors_allowed_origins):
            raise ValueError('CORS origins must be explicit')
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
