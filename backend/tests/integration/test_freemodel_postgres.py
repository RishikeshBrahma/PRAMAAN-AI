"""Opt-in isolated PostgreSQL accounting test. Never connects to DATABASE_URL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.freemodel_budget import PostgresBudget

BIN = os.getenv('PRAMAAN_TEST_POSTGRES_BIN')
pytestmark = pytest.mark.skipif(not BIN, reason='Requires an explicitly selected local PostgreSQL binary directory')
ROOT = Path(__file__).resolve().parents[3]


def test_accounting_is_atomic_and_survives_new_connections():
    binaries = Path(BIN).resolve()
    suffix = '.exe' if os.name == 'nt' else ''
    def binary(name):
        path = binaries / (name + suffix)
        assert path.is_file()
        return str(path)
    def run(args):
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
    with TemporaryDirectory(prefix='pramaan-freemodel-test-') as tmp:
        data = Path(tmp) / 'cluster'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        run([binary('initdb'), '-D', str(data), '-U', 'pramaan_test', '--auth=trust', '--locale=C', '--encoding=UTF8'])
        ctl = binary('pg_ctl')
        run([ctl, '-D', str(data), '-l', str(Path(tmp) / 'postgres.log'), '-o', f'-h 127.0.0.1 -p {port}', '-w', 'start'])
        try:
            url = f'postgresql+psycopg://pramaan_test@127.0.0.1:{port}/postgres'
            engine = create_engine(url, hide_parameters=True)
            try:
                with engine.begin() as conn:
                    cfg = Config(str(ROOT / 'alembic.ini'))
                    cfg.attributes['connection'] = conn
                    command.upgrade(cfg, 'head')
                anchor = datetime.now(timezone.utc) - timedelta(days=1)
                budget = PostgresBudget(sessionmaker(bind=engine), anchor, 0)
                def reserve(_):
                    try:
                        return budget.reserve('deepseek-v4.1-flash-1017')
                    except AdapterFailure as error:
                        assert error.status == 429
                        return None
                with ThreadPoolExecutor(max_workers=8) as pool:
                    leases = [x for x in pool.map(reserve, range(8)) if x]
                assert len(leases) == 3
                # Independent engine simulates a new application process.
                other = create_engine(url, hide_parameters=True)
                try:
                    resumed = PostgresBudget(sessionmaker(bind=other), anchor, 0)
                    with pytest.raises(AdapterFailure) as err:
                        resumed.reserve('glm-5.3-flash')
                    assert err.value.status == 429
                    for lease in leases:
                        resumed.settle(lease, 100)
                        resumed.settle(lease, 200)  # idempotent
                    resumed.reserve('glm-5.3-flash')
                    with pytest.raises(AdapterFailure) as err:
                        PostgresBudget(sessionmaker(bind=other), anchor, 999_999).reserve('deepseek-v4.1-flash-1017')
                    assert err.value.status == 402
                finally:
                    other.dispose()
            finally:
                engine.dispose()
        finally:
            run([ctl, '-D', str(data), '-m', 'fast', '-w', 'stop'])
