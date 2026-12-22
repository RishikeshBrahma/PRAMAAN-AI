"""Rehearse only 0005 to 0006 in a new disposable loopback PostgreSQL cluster."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[3]


def migration_sql():
    path = ROOT / 'backend/migrations/versions/0006_reports.py'
    spec = importlib.util.spec_from_file_location('reports_migration', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buffer = io.StringIO()
    context = MigrationContext.configure(dialect=postgresql.dialect(paramstyle='named'), opts={
        'as_sql': True, 'output_buffer': buffer, 'literal_binds': True})
    with Operations.context(context):
        module.upgrade()
    return buffer.getvalue()


def schema_snapshot(conn):
    """Compare structural definitions without reading application rows."""
    queries = {
        'tables': """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='pramaan' AND c.relkind IN ('r','p') ORDER BY 1""",
        'columns': """SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,
            pg_get_expr(d.adbin,d.adrelid) FROM pg_attribute a
            JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
            LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
            WHERE n.nspname='pramaan' AND c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped
            ORDER BY 1,a.attnum""",
        'constraints': """SELECT c.relname,k.conname,pg_get_constraintdef(k.oid)
            FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='pramaan' ORDER BY 1,2""",
        'indexes': """SELECT tablename,indexname,indexdef FROM pg_indexes
            WHERE schemaname='pramaan' ORDER BY 1,2""",
        'triggers': """SELECT c.relname,t.tgname,pg_get_triggerdef(t.oid),t.tgenabled
            FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='pramaan' AND NOT t.tgisinternal ORDER BY 1,2""",
        'functions': """SELECT p.proname,pg_get_functiondef(p.oid)
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='pramaan' AND p.prokind='f' ORDER BY 1,2""",
    }
    return {name: [list(row) for row in conn.execute(text(sql))] for name, sql in queries.items()}


def rehearse(bin_dir, snapshot_output=None):
    binaries = Path(bin_dir).resolve()
    suffix = '.exe' if os.name == 'nt' else ''

    def run(name, *args):
        subprocess.run([str(binaries / (name + suffix)), *map(str, args)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)

    with tempfile.TemporaryDirectory(prefix='pramaan-reports-rehearsal-') as tmp:
        data = Path(tmp) / 'data'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        run('initdb', '-D', data, '-U', 'pramaan_test', '--auth=trust', '--locale=C', '--encoding=UTF8')
        run('pg_ctl', '-D', data, '-l', Path(tmp) / 'postgres.log', '-o', f'-h 127.0.0.1 -p {port}', '-w', 'start')
        engine = create_engine(f'postgresql+psycopg://pramaan_test@127.0.0.1:{port}/postgres', hide_parameters=True)
        try:
            with engine.begin() as conn:
                conn.execute(text('CREATE ROLE anon'))
                conn.execute(text('CREATE ROLE authenticated'))
                cfg = Config(str(ROOT / 'alembic.ini'))
                cfg.attributes['connection'] = conn
                command.upgrade(cfg, '0005_reviewer')
                ids = {name: str(uuid4()) for name in ('profile', 'template', 'order', 'session', 'observation', 'report', 'review')}
                conn.execute(text("INSERT INTO pramaan.profiles (id,role) VALUES (:profile,'expert')"), ids)
                conn.execute(text("""INSERT INTO pramaan.task_templates
                    (id,version,name,simulated,approved,fields,rules,actions)
                    VALUES (:template,1,'Synthetic migration fixture',true,false,'[]','[]','[]')"""), ids)
                conn.execute(text("""INSERT INTO pramaan.work_orders
                    (id,template_id,created_by,site,priority,status,revision)
                    VALUES (:order,:template,:profile,'Synthetic','low','assigned',1)"""), ids)
                conn.execute(text("""INSERT INTO pramaan.task_sessions
                    (id,order_id,worker_id,status,revision,completed,required,issues)
                    VALUES (:session,:order,:profile,'active',1,0,1,'[]')"""), ids)
                conn.execute(text("""INSERT INTO pramaan.observations
                    (id,session_id,field_key,revision,payload)
                    VALUES (:observation,:session,'synthetic',1,'{}')"""), ids)
                if snapshot_output:
                    snapshot_output.parent.mkdir(parents=True, exist_ok=True)
                    snapshot_output.write_text(json.dumps(schema_snapshot(conn), indent=2), encoding='utf-8')
            with engine.begin() as conn:
                cfg.attributes['connection'] = conn
                command.upgrade(cfg, '0006_reports')
                assert conn.execute(text('SELECT version_num FROM public.pramaan_alembic_version')).scalar_one() == '0006_reports'
                for table in ('profiles', 'task_templates', 'work_orders', 'task_sessions', 'observations'):
                    assert conn.execute(text(f'SELECT count(*) FROM pramaan.{table}')).scalar_one() == 1
                for table in ('reports', 'expert_reviews'):
                    assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=CAST(:t AS regclass)"),
                                        {'t': 'pramaan.' + table}).scalar_one()
                    for role in ('anon', 'authenticated'):
                        assert not conn.execute(text('SELECT has_table_privilege(:r,:t,\'SELECT\')'),
                                                {'r': role, 't': 'pramaan.' + table}).scalar_one()
                    assert len(inspect(conn).get_foreign_keys(table, schema='pramaan')) >= 1
                conn.execute(text("""INSERT INTO pramaan.reports (id,session_id,version,payload)
                    VALUES (:report,:session,1,'{}')"""), ids)
                conn.execute(text("""INSERT INTO pramaan.expert_reviews (id,report_id,session_id,reviewer_id,payload)
                    VALUES (:review,:report,:session,:profile,'{}')"""), ids)
                for table in ('observations', 'reports', 'expert_reviews'):
                    for statement in (f'UPDATE pramaan.{table} SET id=id', f'DELETE FROM pramaan.{table}'):
                        try:
                            with conn.begin_nested():
                                conn.execute(text(statement))
                        except DBAPIError:
                            pass
                        else:
                            raise AssertionError('Immutable history mutation succeeded')
                for statement in (
                    "INSERT INTO pramaan.reports (id,session_id,version,payload) VALUES (gen_random_uuid(),:session,1,'{}')",
                    "INSERT INTO pramaan.reports (id,session_id,version,payload) VALUES (gen_random_uuid(),:session,0,'{}')",
                    "INSERT INTO pramaan.expert_reviews (id,report_id,session_id,reviewer_id,payload) VALUES (gen_random_uuid(),:report,:session,:profile,'{}')",
                ):
                    try:
                        with conn.begin_nested():
                            conn.execute(text(statement), ids)
                    except DBAPIError:
                        pass
                    else:
                        raise AssertionError('Constraint did not reject invalid row')
        finally:
            engine.dispose()
            run('pg_ctl', '-D', data, '-m', 'fast', '-w', 'stop')
    return '0005 to 0006 rehearsal passed: records, foreign keys, RLS, grants, immutability and version constraints'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--postgres-bin', required=True)
    parser.add_argument('--sql-output', type=Path, required=True)
    parser.add_argument('--snapshot-output', type=Path)
    args = parser.parse_args()
    args.sql_output.parent.mkdir(parents=True, exist_ok=True)
    args.sql_output.write_text(migration_sql(), encoding='utf-8')
    print(rehearse(args.postgres_bin, args.snapshot_output))
