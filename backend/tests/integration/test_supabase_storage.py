import os

import pytest

from app.core.config import get_settings
from app.storage.private import SupabasePrivateStorage

pytestmark = pytest.mark.skipif(os.getenv('RUN_SUPABASE_STORAGE_TESTS') != '1',
                                reason='Requires explicit private storage test opt-in')


def test_private_storage_synthetic_probe():
    store = SupabasePrivateStorage(get_settings())
    assert store.ready()
    # Immutable, clearly labelled probe retained for repeatable verification.
    key = 'verification/phase3-storage-probe-v1.txt'
    data = b'PRAMAAN Phase 3 synthetic storage verification probe v1\n'
    store.put(key, data, 'text/plain')
    assert store.get(key) == data
