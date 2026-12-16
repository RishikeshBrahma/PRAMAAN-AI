"""Windows user-bound encryption for development credentials."""
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.core.config import ROOT

VAULT_PATH = ROOT / 'local_data' / 'dev-auth.dpapi'


def _protect(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != 'nt':
        raise RuntimeError('Development credential storage requires Windows DPAPI.')

    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]

    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, result = Blob(len(data), buffer), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    if decrypt:
        operation = crypt.CryptUnprotectData
        operation.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    else:
        operation = crypt.CryptProtectData
        operation.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    operation.restype = wintypes.BOOL
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise RuntimeError('Windows credential encryption failed.')
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        kernel.LocalFree(result.data)


def load_vault(path: Path = VAULT_PATH) -> dict:
    return json.loads(_protect(path.read_bytes(), decrypt=True).decode('utf-8'))


def save_vault(data: dict, path: Path = VAULT_PATH, create: bool = False) -> None:
    encrypted = _protect(json.dumps(data).encode('utf-8'))
    path.parent.mkdir(parents=True, exist_ok=True)
    if create:
        with path.open('xb') as stream:
            stream.write(encrypted)
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(encrypted)
    try:
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
