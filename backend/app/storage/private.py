import hashlib
from threading import Lock
from typing import Protocol
from urllib.parse import quote
from uuid import UUID

import httpx

from app.core.config import Settings
from app.core.errors import AppError


def evidence_object_key(repository, record) -> str:
    """Resolve a duplicate alias without violating the unique storage-key constraint."""
    current = record
    seen = set()
    for _ in range(4):
        if current.evidence.id in seen:
            break
        seen.add(current.evidence.id)
        duplicate = (current.quality or {}).get('duplicate_of')
        if not duplicate:
            return current.object_key
        try:
            original = repository.evidence(UUID(duplicate))
        except (ValueError, TypeError):
            break
        if (not original or original.evidence.session_id != record.evidence.session_id
                or original.sha256 != record.sha256 or original.evidence.modality != record.evidence.modality):
            break
        current = original
    raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')


class EvidenceStorage(Protocol):
    def ready(self) -> bool: ...
    def put(self, key: str, data: bytes, mime: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class MemoryEvidenceStorage:
    def __init__(self):
        self._objects: dict[str, bytes] = {}
        self._lock = Lock()

    def ready(self) -> bool:
        return True

    def put(self, key: str, data: bytes, mime: str) -> None:
        with self._lock:
            if key in self._objects and self._objects[key] != data:
                raise AppError(409, 'object_conflict', 'Evidence object already exists.')
            self._objects[key] = data

    def get(self, key: str) -> bytes:
        with self._lock:
            return self._objects[key]


class SupabasePrivateStorage:
    def __init__(self, settings: Settings):
        self.base = settings.supabase_url.rstrip('/')
        self.bucket = settings.supabase_storage_bucket
        key = settings.supabase_service_role_key.get_secret_value()
        self._headers = {'apikey': key, 'Authorization': 'Bearer ' + key}

    def _url(self, key: str) -> str:
        return f'{self.base}/storage/v1/object/{quote(self.bucket, safe="")}/{quote(key, safe="/")}'

    def ready(self) -> bool:
        try:
            response = httpx.get(f'{self.base}/storage/v1/bucket/{quote(self.bucket, safe="")}',
                                 headers=self._headers, timeout=10, follow_redirects=False)
            return response.status_code == 200 and response.json().get('public') is False
        except (httpx.HTTPError, ValueError):
            return False

    def put(self, key: str, data: bytes, mime: str) -> None:
        if not self.ready():
            raise AppError(503, 'storage_unavailable', 'Private evidence storage is unavailable.')
        try:
            response = httpx.post(self._url(key), content=data,
                                  headers={**self._headers, 'Content-Type': mime, 'x-upsert': 'false'},
                                  timeout=30, follow_redirects=False)
            if response.status_code in (200, 201):
                return
            if response.status_code in (400, 409):
                # A prior upload may have succeeded before the database transaction failed.
                if hashlib.sha256(self.get(key)).digest() == hashlib.sha256(data).digest():
                    return
        except httpx.HTTPError:
            pass
        raise AppError(503, 'storage_unavailable', 'Evidence could not be stored.')

    def get(self, key: str) -> bytes:
        url = self._url(key).replace('/storage/v1/object/', '/storage/v1/object/authenticated/', 1)
        try:
            response = httpx.get(url, headers=self._headers, timeout=30, follow_redirects=False)
            if response.status_code == 200:
                return response.content
        except httpx.HTTPError:
            pass
        raise AppError(503, 'storage_unavailable', 'Evidence could not be retrieved.')
