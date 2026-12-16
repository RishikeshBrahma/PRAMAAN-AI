import os
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.devtools.provision_users import map_profile, require_development
from app.devtools.vault import load_vault, save_vault


def test_development_guard_and_existing_role_protection():
    with pytest.raises(RuntimeError):
        require_development(SimpleNamespace(app_env='production', auth_mode='supabase', persistence_mode='postgres'))
    factory = MagicMock()
    db = factory.begin.return_value.__enter__.return_value
    db.get.return_value = SimpleNamespace(role='worker')
    with pytest.raises(RuntimeError):
        map_profile(factory, uuid4(), 'admin', 'Synthetic')
    db.add.assert_not_called()


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI is required')
def test_vault_is_encrypted_and_round_trips(tmp_path):
    path = tmp_path / 'credentials.dpapi'
    data = {'password': 'synthetic-test-value'}
    save_vault(data, path, create=True)
    assert b'synthetic-test-value' not in path.read_bytes()
    assert load_vault(path) == data
    with pytest.raises(FileExistsError):
        save_vault(data, path, create=True)
