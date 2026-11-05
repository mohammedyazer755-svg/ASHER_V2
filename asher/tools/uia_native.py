"""Windows-only UIA backend. Imported only inside an owned, bounded worker."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as W
import os
from pathlib import Path

from asher.tools.uia import UIAError
from asher.tools.windows import foreground_window, process_image, visible_windows, window_process_id


def _bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype, function.argtypes = result, arguments
    return function


class NativeUIA:
    def __init__(self):
        if os.name != 'nt':
            raise UIAError('unsupported')
        self.user = ctypes.WinDLL('user32', use_last_error=True)
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.advapi = ctypes.WinDLL('advapi32', use_last_error=True)
        self.close = _bind(self.kernel, 'CloseHandle', W.BOOL, W.HANDLE)
        self._controls = {}

    def _desktop_name(self, handle):
        needed = W.DWORD()
        buffer = ctypes.create_unicode_buffer(256)
        function = _bind(self.user, 'GetUserObjectInformationW', W.BOOL,
                         W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD))
        if not function(handle, 2, buffer, ctypes.sizeof(buffer), ctypes.byref(needed)):
            raise UIAError('secure_desktop')
        return buffer.value

    def desktop_guard(self):
        desktop = _bind(self.user, 'OpenInputDesktop', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)(0, False, 1)
        if not desktop:
            raise UIAError('secure_desktop')
        try:
            thread_id = _bind(self.kernel, 'GetCurrentThreadId', W.DWORD)()
            own = _bind(self.user, 'GetThreadDesktop', W.HANDLE, W.DWORD)(thread_id)
            if self._desktop_name(desktop).casefold() != 'default' or self._desktop_name(own).casefold() != 'default':
                raise UIAError('secure_desktop')
        finally:
            _bind(self.user, 'CloseDesktop', W.BOOL, W.HANDLE)(desktop)

    def _process_identity(self, pid):
        handle = _bind(self.kernel, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)(0x1000, False, pid)
        if not handle:
            raise UIAError('inaccessible_target')
        token = W.HANDLE()
        try:
            if not _bind(self.advapi, 'OpenProcessToken', W.BOOL, W.HANDLE, W.DWORD,
                         ctypes.POINTER(W.HANDLE))(handle, 8, ctypes.byref(token)):
                raise UIAError('inaccessible_target')
            info = _bind(self.advapi, 'GetTokenInformation', W.BOOL, W.HANDLE, ctypes.c_int,
                         ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD))
            for info_class in (20, 26):  # Elevation and UIAccess: both must be absent.
                value, needed = W.DWORD(), W.DWORD()
                if not info(token, info_class, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(needed)):
                    raise UIAError('inaccessible_target')
                if value.value:
                    raise UIAError('elevated_target')
            needed = W.DWORD()
            info(token, 25, None, 0, ctypes.byref(needed))  # TokenIntegrityLevel
            if not 0 < needed.value <= 4096:
                raise UIAError('inaccessible_target')
            buffer = ctypes.create_string_buffer(needed.value)
            if not info(token, 25, buffer, len(buffer), ctypes.byref(needed)):
                raise UIAError('inaccessible_target')
            sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p)).contents.value
            count = _bind(self.advapi, 'GetSidSubAuthorityCount', ctypes.POINTER(ctypes.c_ubyte), ctypes.c_void_p)(sid)[0]
            level = _bind(self.advapi, 'GetSidSubAuthority', ctypes.POINTER(W.DWORD), ctypes.c_void_p, W.DWORD)(sid, count - 1)[0]
            if level > 0x2000:
                raise UIAError('elevated_target')
            session, own_session = W.DWORD(), W.DWORD()
            session_fn = _bind(self.kernel, 'ProcessIdToSessionId', W.BOOL, W.DWORD, ctypes.POINTER(W.DWORD))
            if not session_fn(pid, ctypes.byref(session)) or not session_fn(os.getpid(), ctypes.byref(own_session)) or session.value != own_session.value:
                raise UIAError('inaccessible_target')
            times = [W.FILETIME() for _ in range(4)]
            if not _bind(self.kernel, 'GetProcessTimes', W.BOOL, W.HANDLE,
                         *([ctypes.POINTER(W.FILETIME)] * 4))(handle, *(ctypes.byref(v) for v in times)):
                raise UIAError('inaccessible_target')
            return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        finally:
            if token:
                self.close(token)
            self.close(handle)

    def windows(self, profile):
        self.desktop_guard()
        self._process_identity(os.getpid())  # Fail closed even when ASHER itself is elevated.
        windows = []
        for handle, title in visible_windows():
            if title != profile.title:
                continue
            pid = window_process_id(handle)
            executable = process_image(pid)
            if not executable or os.path.normcase(os.path.realpath(executable)) != os.path.normcase(os.path.realpath(profile.executable)):
                continue
            if Path(executable).name.casefold() in {'consent.exe', 'credentialuibroker.exe', 'logonui.exe', 'winlogon.exe', 'lsass.exe'}:
                raise UIAError('secure_desktop')
            created = self._process_identity(pid)
            windows.append({'handle': handle, 'pid': pid, 'created': created})
            if len(windows) > 32:
                raise UIAError('tree_limit')
        return windows

    def guard(self, window, profile, foreground=False):
        self.desktop_guard()
        matches = self.windows(profile)
        if len(matches) > 1:
            raise UIAError('ambiguous_target')
        if window not in matches:
            raise UIAError('stale_target')
        if foreground and foreground_window() != window['handle']:
            raise UIAError('wrong_foreground')

    def controls(self, window, profile):
        self.guard(window, profile)
        from pywinauto import Desktop
        root = Desktop(backend='uia').window(handle=window['handle']).wrapper_object()
        pending = [(root, 0)]
        visited = 0
        controls = []
        self._controls = {}
        while pending:
            item, depth = pending.pop()
            visited += 1
            if visited > 256 or depth > 12:
                raise UIAError('tree_limit')
            element = item.element_info
            # Do not read names, values or descendants of password elements.
            if element._element.CurrentIsPassword:
                continue
            if element.process_id != window['pid']:
                raise UIAError('unsupported')  # Hosted/cross-process trees require a later adapter.
            identity = element.automation_id
            if identity in profile.automation_ids and element.control_type == 'CheckBox':
                runtime_id = list(element.runtime_id or ())
                if not runtime_id:
                    raise UIAError('unsupported')
                try:
                    state = int(item.iface_toggle.CurrentToggleState)
                except Exception:
                    state = None
                control = {'automation_id': identity, 'name': str(element.name)[:200],
                           'role': 'CheckBox', 'runtime_id': runtime_id,
                           'enabled': bool(item.is_enabled()), 'visible': bool(item.is_visible()), 'state': state}
                controls.append(control)
                self._controls[tuple(runtime_id)] = item
            children = item.children()
            if len(children) + len(pending) + visited > 256:
                raise UIAError('tree_limit')
            pending.extend((child, depth + 1) for child in reversed(children))
        return controls

    def toggle(self, window, profile, control, token):
        current = [c for c in self.controls(window, profile) if c['runtime_id'] == control['runtime_id']]
        if current != [control]:
            raise UIAError('stale_target')
        wrapper = self._controls[tuple(control['runtime_id'])]
        pattern = wrapper.iface_toggle  # Resolve pattern BEFORE the final security check.
        token.raise_if_cancelled()
        self.guard(window, profile, foreground=True)
        token.raise_if_cancelled()
        try:
            pattern.Toggle()  # No click(), key injection, foreground forcing or retry.
        except Exception as error:
            raise UIAError('action_unknown') from error
