"""Optional local, best-effort TrajectDB trace storage.

The embedded SDK is intentionally imported only when explicitly enabled. Spans
are queued without blocking application work; this store is never authoritative.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from queue import Full, Queue
import re
from threading import Event, Lock, Thread
from typing import Any
from uuid import UUID
import logging

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings

logger = logging.getLogger('pramaan.trajectdb')
_STOP = object()


class TraceStoreUnavailable(RuntimeError):
    """Safe signal for an admin trace lookup when local storage is unavailable."""


class RuntimeTraceSpan(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    span_id: str = Field(pattern=r'^[a-f0-9]{16}$')
    parent_span_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{16}$')
    name: str = Field(min_length=1, max_length=80)
    started_at: datetime
    ended_at: datetime
    duration_ms: float = Field(ge=0, le=1_000_000_000_000)
    outcome: str | None = Field(default=None, max_length=40)
    provider: str | None = Field(default=None, max_length=20)
    model_fingerprint: str | None = Field(default=None, pattern=r'^[a-f0-9]{12}$')
    validation: str | None = Field(default=None, max_length=10)
    code: str | None = Field(default=None, max_length=40)
    reason: str | None = Field(default=None, max_length=40)


class RuntimeSessionTrace(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    trace_id: UUID
    spans: list[RuntimeTraceSpan]


class TrajectDBTraceStore:
    def __init__(self, db=None, *, enabled: bool, unavailable: bool = False, queue_size: int = 512):
        self.enabled = enabled
        self._db = db
        self._unavailable = unavailable
        self._queue: Queue = Queue(maxsize=queue_size)
        self._lock = Lock()
        self._closed = False
        self._worker: Thread | None = None
        if db is not None:
            self._worker = Thread(target=self._write_loop, name='pramaan-trajectdb-writer', daemon=True)
            self._worker.start()

    @classmethod
    def from_settings(cls, settings: Settings) -> 'TrajectDBTraceStore':
        if not settings.enable_trajectdb_tracing:
            return cls(enabled=False)
        try:
            import trajectdb

            path = settings.trajectdb_path
            if path != ':memory:':
                Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
            db = trajectdb.open(path, lib_path=settings.trajectdb_lib_path or None)
            return cls(db, enabled=True)
        except Exception:
            # Do not log SDK/native loader details, paths, or exception contents.
            logger.warning('trajectdb_initialization_failed')
            return cls(enabled=True, unavailable=True)

    @property
    def available(self) -> bool:
        return self.enabled and not self._unavailable and self._db is not None and not self._closed

    def record(self, span: dict[str, Any]) -> None:
        if not self.available:
            return
        try:
            self._queue.put_nowait(span)
        except Full:
            logger.warning('trajectdb_queue_full')

    def _write_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _STOP:
                    return
                if isinstance(item, Event):
                    item.set()
                    continue
                if self._unavailable:
                    continue
                self._db.ingest_span(item)
            except Exception:
                # Telemetry is deliberately fail-open for the primary workflow.
                self._unavailable = True
                logger.warning('trajectdb_write_failed')
            finally:
                self._queue.task_done()

    def _flush(self, timeout: float = 1.0) -> None:
        if not self.available:
            raise TraceStoreUnavailable
        barrier = Event()
        try:
            self._queue.put(barrier, timeout=min(timeout, 0.1))
        except Full:
            raise TraceStoreUnavailable from None
        if not barrier.wait(timeout):
            raise TraceStoreUnavailable
        if self._unavailable:
            raise TraceStoreUnavailable

    def query(self, session_id: UUID) -> list[dict[str, Any]]:
        if not self.enabled or not self.available:
            raise TraceStoreUnavailable
        self._flush()
        trace_id = session_id.hex
        # UUID.hex is a validated, fixed 32-character lower-case identifier.
        try:
            result = self._db.query(
                "SELECT trace_id, span_id, parent_span_id, name, start_ns, duration_ms, attributes "
                f"FROM spans WHERE trace_id = '{trace_id}' ORDER BY start_ns, span_id"
            )
        except Exception:
            self._unavailable = True
            raise TraceStoreUnavailable from None
        rows = result.get('rows', []) if isinstance(result, dict) else []
        return [row for row in rows if isinstance(row, dict)]

    @staticmethod
    def public_span(row: dict[str, Any]) -> dict[str, Any]:
        from app.ai.observability import SPAN_NAMES, safe_attributes

        attrs = safe_attributes(row.get('attributes') if isinstance(row.get('attributes'), dict) else {})
        if row.get('name') not in SPAN_NAMES:
            raise TraceStoreUnavailable
        start_ns = row.get('start_ns')
        duration_ms = row.get('duration_ms')
        span_id = row.get('span_id')
        parent_span_id = row.get('parent_span_id')
        if (type(start_ns) is not int or start_ns < 0 or type(duration_ms) not in (int, float)
                or not isfinite(duration_ms) or not 0 <= duration_ms <= 1_000_000_000_000
                or not isinstance(span_id, str) or not re.fullmatch(r'[a-f0-9]{16}', span_id)
                or parent_span_id is not None and (not isinstance(parent_span_id, str)
                    or not re.fullmatch(r'[a-f0-9]{16}', parent_span_id))):
            raise TraceStoreUnavailable
        end_ns = attrs.get('end_time_ns')
        if type(end_ns) is not int or end_ns < start_ns:
            end_ns = start_ns + int(float(duration_ms) * 1_000_000)
        try:
            started = datetime.fromtimestamp(start_ns / 1_000_000_000, tz=timezone.utc)
            ended = datetime.fromtimestamp(end_ns / 1_000_000_000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise TraceStoreUnavailable from None
        return {
            'span_id': span_id,
            'parent_span_id': parent_span_id,
            'name': row['name'],
            'started_at': started,
            'ended_at': ended,
            'duration_ms': float(duration_ms),
            'outcome': attrs.get('outcome'),
            'provider': attrs.get('provider'),
            'model_fingerprint': attrs.get('model_fingerprint'),
            'validation': attrs.get('validation'),
            'code': attrs.get('code'),
            'reason': attrs.get('reason'),
        }

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        if self._worker is None:
            return
        try:
            self._queue.put(_STOP, timeout=0.1)
            self._worker.join(timeout=1.0)
            if not self._worker.is_alive():
                self._db.close()
        except Exception:
            logger.warning('trajectdb_shutdown_failed')
