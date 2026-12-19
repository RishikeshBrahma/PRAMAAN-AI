import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_provider_keys_are_secret_and_legacy_alias_is_supported(monkeypatch):
    for name in ('OPENAI_API_KEY', 'GROQ_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'SARVAM_API_KEY'):
        monkeypatch.delenv(name, raising=False)
    for name in ('OPENAI_API_KEY', 'GROQ_API_KEY', 'GOOGLE_API_KEY', 'SARVAM_API_KEY'):
        monkeypatch.setenv(name, 'synthetic-secret-' + name)
    settings = Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory')
    for field in ('openai_api_key', 'groq_api_key', 'gemini_api_key', 'sarvam_api_key'):
        assert isinstance(getattr(settings, field), SecretStr)
    assert 'synthetic-secret-' not in repr(settings)
    assert 'synthetic-secret-' not in settings.model_dump_json()
    monkeypatch.setenv('GEMINI_API_KEY', 'preferred-synthetic-secret')
    assert Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory').gemini_api_key.get_secret_value() == 'preferred-synthetic-secret'
    monkeypatch.setenv('GEMINI_API_KEY', '')
    assert Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory').gemini_api_key.get_secret_value() == 'synthetic-secret-GOOGLE_API_KEY'


def test_paid_mode_is_rejected_without_input_leak():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
                 enable_paid_llm=True, openai_api_key='synthetic-sensitive-value')
    assert 'synthetic-sensitive-value' not in str(error.value)
