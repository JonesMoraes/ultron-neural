"""DPAPI no Windows; chaveiro do sistema no Linux/macOS. Sem fallback em texto."""
import base64
import ctypes
import hashlib
import json
import os
import tempfile
import time
from commercial_paths import get_data_dir

def _dpapi(raw: bytes, decrypt: bool = False) -> bytes:
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(raw)
    incoming = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    free = ctypes.WinDLL('kernel32', use_last_error=True).LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise RuntimeError('Não foi possível acessar o cofre protegido do usuário.')
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        free(ctypes.cast(outgoing.data, ctypes.c_void_p))

def _identity():
    return hashlib.sha256(str(get_data_dir().resolve()).encode()).hexdigest()

def read_secrets() -> dict:
    if os.name == 'nt':
        path = get_data_dir() / 'secrets.dpapi'
        if not path.exists():
            return {}
        try:
            return json.loads(_dpapi(base64.b64decode(path.read_bytes()), decrypt=True))
        except Exception:
            raise RuntimeError('O cofre local está ilegível; reconfigure suas credenciais.') from None
    import keyring
    raw = keyring.get_password('EloCommercial', _identity())
    return json.loads(raw) if raw else {}

def _replace_encrypted(path, payload: bytes) -> None:
    # A scanner can briefly hold a newly written file open on Windows.
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(payload)
        for delay in (0.025, 0.05, 0.1, None):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if delay is None:
                    raise
                time.sleep(delay)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def write_secrets(values: dict) -> None:
    raw = json.dumps(values, ensure_ascii=False).encode('utf-8')
    if os.name == 'nt':
        path = get_data_dir() / 'secrets.dpapi'
        _replace_encrypted(path, base64.b64encode(_dpapi(raw)))
    else:
        import keyring
        keyring.set_password('EloCommercial', _identity(), raw.decode('utf-8'))
