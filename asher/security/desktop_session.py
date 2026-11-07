"""Windows session notifications on an owned hidden window; no desktop control.

WTS registration is restricted to this process session. Unknown desktop state
fails closed. Unlock is an observation, never an authentication assertion.
"""
from __future__ import annotations
import os
import threading
from uuid import uuid4


def interactive_desktop_available():
    if os.name != 'nt':
        return False
    import ctypes as C
    from ctypes import wintypes as W
    u = C.WinDLL('user32', use_last_error=True)
    w = C.WinDLL('wtsapi32', use_last_error=True)
    w.WTSQuerySessionInformationW.argtypes = [W.HANDLE, W.DWORD, C.c_int, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    w.WTSQuerySessionInformationW.restype = W.BOOL
    w.WTSFreeMemory.argtypes = [C.c_void_p]
    buffer, size = C.c_void_p(), W.DWORD()
    # WTSConnectState (8), WTS_CURRENT_SESSION, WTSActive (0).
    if not w.WTSQuerySessionInformationW(None, 0xffffffff, 8, C.byref(buffer), C.byref(size)):
        return False
    try:
        if size.value < C.sizeof(C.c_int) or C.cast(buffer, C.POINTER(C.c_int))[0] != 0:
            return False
    finally:
        w.WTSFreeMemory(buffer)
    u.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    u.OpenInputDesktop.restype = W.HANDLE
    u.GetUserObjectInformationW.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    u.GetUserObjectInformationW.restype = W.BOOL
    u.CloseDesktop.argtypes = [W.HANDLE]
    desktop = u.OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS only
    if not desktop:
        return False
    try:
        name, needed = C.create_unicode_buffer(256), W.DWORD()
        return bool(u.GetUserObjectInformationW(desktop, 2, name, C.sizeof(name), C.byref(needed)) and name.value == 'Default')
    finally:
        u.CloseDesktop(desktop)


class WindowsSessionMonitor:
    def __init__(self, callback, *, probe=interactive_desktop_available):
        self.callback, self.probe = callback, probe
        self.ready = threading.Event()
        self.stopping = threading.Event()
        self.thread = None
        self.hwnd = None
        self.error = ''
        self.registered = False

    def notify(self, event):
        """Pure event adapter also exercised by deterministic simulator tests."""
        if event in (2, 4, 6, 7):
            self.callback(True, 'session_locked' if event == 7 else 'session_disconnected')
        elif event in (1, 3, 5, 8, 15):
            try:
                available = self.probe()
            except Exception:
                available = False
            self.callback(not available, 'session_unlocked' if available else 'desktop_unavailable')

    def start(self):
        if self.thread is not None:
            return self.registered
        self.callback(True, 'monitor_started')
        if os.name != 'nt':
            self.error = 'Windows session notifications unsupported'
            self.ready.set()
            return False
        self.thread = threading.Thread(target=self._run, name='asher-session-monitor', daemon=True)
        self.thread.start()
        if not self.ready.wait(3):
            self.error = 'Session monitor startup timed out'
            self.close()
        return self.registered and not self.stopping.is_set()

    def close(self):
        self.stopping.set()
        self.callback(True, 'monitor_stopped')
        if self.hwnd and os.name == 'nt':
            import ctypes as C
            from ctypes import wintypes as W
            u = C.WinDLL('user32', use_last_error=True)
            u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
            u.PostMessageW(self.hwnd, 0x10, 0, 0)  # WM_CLOSE, our hidden window only
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(2)

    def _run(self):
        import ctypes as C
        from ctypes import wintypes as W
        u, k, w = (C.WinDLL(name, use_last_error=True) for name in ('user32', 'kernel32', 'wtsapi32'))
        proc_type = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
        class WindowClass(C.Structure):
            _fields_ = [('style', W.UINT), ('proc', proc_type), ('class_extra', C.c_int),
                ('window_extra', C.c_int), ('instance', W.HINSTANCE), ('icon', W.HICON),
                ('cursor', W.HANDLE), ('background', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]
        u.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        u.DefWindowProcW.restype = C.c_ssize_t
        u.RegisterClassW.argtypes = [C.POINTER(WindowClass)]
        u.RegisterClassW.restype = W.ATOM
        u.UnregisterClassW.argtypes = [W.LPCWSTR, W.HINSTANCE]
        u.CreateWindowExW.argtypes = [W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,C.c_void_p]
        u.CreateWindowExW.restype = W.HWND
        u.DestroyWindow.argtypes = [W.HWND]
        u.GetMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
        u.GetMessageW.restype = W.BOOL
        u.TranslateMessage.argtypes = [C.POINTER(W.MSG)]
        u.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
        u.DispatchMessageW.restype = C.c_ssize_t
        k.GetModuleHandleW.argtypes = [W.LPCWSTR]
        k.GetModuleHandleW.restype = W.HMODULE
        w.WTSRegisterSessionNotification.argtypes = [W.HWND, W.DWORD]
        w.WTSRegisterSessionNotification.restype = W.BOOL
        w.WTSUnRegisterSessionNotification.argtypes = [W.HWND]
        @proc_type
        def procedure(hwnd, message, wp, lp):
            if message == 0x2b1 and not self.stopping.is_set():
                try:
                    self.notify(int(wp))
                except Exception:
                    self.error = 'Session event callback failed'
                    self.callback(True, 'desktop_unavailable')
                return 0
            if message == 0x10:
                u.PostQuitMessage(0)
                return 0
            return u.DefWindowProcW(hwnd, message, wp, lp)
        instance, name = k.GetModuleHandleW(None), 'AsherSession_' + uuid4().hex
        wc = WindowClass(0, procedure, 0, 0, instance, None, None, None, None, name)
        atom = 0
        try:
            atom = u.RegisterClassW(C.byref(wc))
            if not atom: raise OSError('Window class unavailable')
            self.hwnd = u.CreateWindowExW(0, name, '', 0, 0, 0, 0, 0, None, None, instance, None)
            if not self.hwnd or not w.WTSRegisterSessionNotification(self.hwnd, 0):
                raise OSError('WTS registration unavailable')
            self.registered = True
            if self.stopping.is_set(): return
            self.notify(15)
            self.ready.set()
            message = W.MSG()
            while not self.stopping.is_set():
                value = u.GetMessageW(C.byref(message), None, 0, 0)
                if value == 0: break
                if value == -1: raise OSError('Session message loop failed')
                u.TranslateMessage(C.byref(message))
                u.DispatchMessageW(C.byref(message))
        except Exception as error:
            self.error = 'Session monitoring failed: ' + type(error).__name__
        finally:
            self.callback(True, 'monitor_stopped')
            if self.hwnd:
                if self.registered: w.WTSUnRegisterSessionNotification(self.hwnd)
                u.DestroyWindow(self.hwnd)
                self.hwnd = None
            self.registered = False
            if atom: u.UnregisterClassW(name, instance)
            self.ready.set()
