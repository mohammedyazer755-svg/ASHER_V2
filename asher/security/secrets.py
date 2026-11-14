"""Opt-in Windows Credential Manager storage; never a model-visible tool.

Existing process environment credentials remain supported. No .env, database,
audit or transcript migration is performed. The owner must explicitly provision
credentials through a local trusted caller, never a chat message.
"""
import os
import re


class WindowsCredentialStore:
    def _target(self, name):
        if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9_-]{1,80}', name):
            raise ValueError('Invalid ASHER credential name')
        return 'ASHER/provider/' + name

    def _api(self):
        if os.name != 'nt':
            raise OSError('Windows Credential Manager is unavailable')
        import ctypes as C
        from ctypes import wintypes as W
        class Credential(C.Structure):
            _fields_ = [('Flags',W.DWORD),('Type',W.DWORD),('TargetName',W.LPWSTR),
                ('Comment',W.LPWSTR),('LastWritten',W.FILETIME),('CredentialBlobSize',W.DWORD),
                ('CredentialBlob',C.POINTER(W.BYTE)),('Persist',W.DWORD),('AttributeCount',W.DWORD),
                ('Attributes',C.c_void_p),('TargetAlias',W.LPWSTR),('UserName',W.LPWSTR)]
        api = C.WinDLL('advapi32', use_last_error=True)
        api.CredReadW.argtypes = [W.LPCWSTR,W.DWORD,W.DWORD,C.POINTER(C.POINTER(Credential))]
        api.CredReadW.restype = W.BOOL
        api.CredWriteW.argtypes = [C.POINTER(Credential),W.DWORD]
        api.CredWriteW.restype = W.BOOL
        api.CredDeleteW.argtypes = [W.LPCWSTR,W.DWORD,W.DWORD]
        api.CredDeleteW.restype = W.BOOL
        api.CredFree.argtypes = [C.c_void_p]
        return C, W, Credential, api

    def get(self, name):
        target = self._target(name)
        C, W, Credential, api = self._api()
        ptr = C.POINTER(Credential)()
        if not api.CredReadW(target, 1, 0, C.byref(ptr)):
            if C.get_last_error() == 1168: return ''
            raise OSError('Credential read unavailable')
        try:
            if ptr.contents.CredentialBlobSize > 2560:
                raise ValueError('Credential exceeds supported size')
            return C.string_at(ptr.contents.CredentialBlob, ptr.contents.CredentialBlobSize).decode('utf-8')
        finally:
            api.CredFree(ptr)

    def set(self, name, value, *, confirmed=False):
        target = self._target(name)
        if not confirmed: raise PermissionError('Explicit local credential setup is required')
        encoded = str(value).encode('utf-8')
        if not encoded or len(encoded) > 2560: raise ValueError('Credential size is invalid')
        C, W, Credential, api = self._api()
        blob = (W.BYTE * len(encoded)).from_buffer_copy(encoded)
        item = Credential(Type=1, TargetName=target, CredentialBlobSize=len(encoded),
            CredentialBlob=blob, Persist=2, UserName='ASHER')  # current user, local machine persistence
        try:
            if not api.CredWriteW(C.byref(item), 0): raise OSError('Credential write unavailable')
        finally:
            C.memset(blob, 0, len(encoded))

    def delete(self, name, *, confirmed=False):
        target = self._target(name)
        if not confirmed: raise PermissionError('Explicit local credential deletion is required')
        C, W, Credential, api = self._api()
        if not api.CredDeleteW(target, 1, 0) and C.get_last_error() != 1168:
            raise OSError('Credential deletion unavailable')


def openai_key():
    ephemeral = os.getenv('OPENAI_API_KEY', '').strip()
    if ephemeral: return ephemeral
    if os.getenv('ASHER_CREDENTIAL_STORE', '') != 'windows': return ''
    try:
        return WindowsCredentialStore().get('openai')
    except (OSError, ValueError, UnicodeError):
        return ''


def groq_key():
    """Resolve a Groq key without conflating it with speech/OpenAI credentials."""
    ephemeral = os.getenv('GROQ_API_KEY', '').strip()
    if ephemeral:
        return ephemeral
    if os.getenv('ASHER_CREDENTIAL_STORE', '') != 'windows':
        return ''
    try:
        return WindowsCredentialStore().get('groq')
    except (OSError, ValueError, UnicodeError):
        return ''


def gemini_key():
    value = os.getenv('GEMINI_API_KEY', '').strip()
    if value:
        return value
    if os.getenv('ASHER_CREDENTIAL_STORE', '') == 'windows':
        try:
            return WindowsCredentialStore().get('gemini')
        except (OSError, ValueError, UnicodeError):
            pass
    return ''
