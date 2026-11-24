"""Verified Windows application discovery/open/close tools.

No configuration string is passed to a shell. Manual applications must be an
argument list whose first item is an executable path/name.
"""

from __future__ import annotations

from asher.core.requests import cancel_owned_process, run_request_process

import ctypes
import difflib
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult


@dataclass(frozen=True)
class CoreAudioState:
    volume: float
    muted: bool


class WindowsCoreAudioEndpoint:
    """IAudioEndpointVolume binding for the Windows default audio endpoint."""

    _CLSID_MMDEVICE_ENUMERATOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
    _IID_MMDEVICE_ENUMERATOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
    _IID_AUDIO_ENDPOINT_VOLUME = "5CDF2C82-841E-4546-9722-0CF74078229A"

    class _Guid(ctypes.Structure):
        _fields_ = [("data1", ctypes.c_uint32), ("data2", ctypes.c_uint16), ("data3", ctypes.c_uint16), ("data4", ctypes.c_ubyte * 8)]

        @classmethod
        def parse(cls, value: str):
            import uuid
            raw = uuid.UUID(value).bytes_le
            return cls.from_buffer_copy(raw)

    def __init__(self, *, capture: bool = False) -> None:
        self._data_flow = 1 if capture else 0
        self._initialized = False
        self._enumerator = ctypes.c_void_p()
        self._device = ctypes.c_void_p()
        self._endpoint = ctypes.c_void_p()

    def __enter__(self):
        if os.name != "nt":
            raise OSError("Windows Core Audio is available only on Windows")
        ole32 = ctypes.windll.ole32
        result = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
        if result < 0 and result != -2147417850:  # RPC_E_CHANGED_MODE: caller already chose a valid apartment
            raise OSError(result, "Could not initialize Windows Core Audio")
        self._initialized = result in (0, 1)
        try:
            clsid = self._Guid.parse(self._CLSID_MMDEVICE_ENUMERATOR)
            iid = self._Guid.parse(self._IID_MMDEVICE_ENUMERATOR)
            self._check(ole32.CoCreateInstance(ctypes.byref(clsid), None, 0x17, ctypes.byref(iid), ctypes.byref(self._enumerator)))
            self._invoke(self._enumerator, 4, ctypes.c_long, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)), self._data_flow, 1, ctypes.byref(self._device))
            endpoint_iid = self._Guid.parse(self._IID_AUDIO_ENDPOINT_VOLUME)
            self._invoke(self._device, 3, ctypes.c_long, (ctypes.POINTER(self._Guid), ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), ctypes.byref(endpoint_iid), 0x17, None, ctypes.byref(self._endpoint))
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_args):
        for item in (self._endpoint, self._device, self._enumerator):
            if item:
                try:
                    self._invoke(item, 2, ctypes.c_ulong, ())
                except Exception:
                    pass
        if self._initialized:
            ctypes.windll.ole32.CoUninitialize()

    @staticmethod
    def _check(result: int) -> None:
        if result < 0:
            raise OSError(result, "Windows Core Audio endpoint call failed")

    @staticmethod
    def _invoke(interface, index: int, result_type, argument_types, *arguments):
        table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        callback = ctypes.WINFUNCTYPE(result_type, ctypes.c_void_p, *argument_types)(table[index])
        result = callback(interface, *arguments)
        if result_type is ctypes.c_long:
            WindowsCoreAudioEndpoint._check(result)
        return result

    def read(self) -> CoreAudioState:
        volume = ctypes.c_float()
        muted = ctypes.c_int()
        self._invoke(self._endpoint, 9, ctypes.c_long, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(volume))
        self._invoke(self._endpoint, 15, ctypes.c_long, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(muted))
        return CoreAudioState(max(0.0, min(1.0, float(volume.value))), bool(muted.value))

    def set_volume(self, value: float) -> None:
        self._invoke(self._endpoint, 7, ctypes.c_long, (ctypes.c_float, ctypes.c_void_p), ctypes.c_float(value), None)

    def set_muted(self, value: bool) -> None:
        self._invoke(self._endpoint, 14, ctypes.c_long, (ctypes.c_int, ctypes.c_void_p), int(bool(value)), None)


@dataclass(frozen=True)
class AppEntry:
    name: str
    kind: str
    command: tuple[str, ...]


@dataclass(frozen=True)
class AppResolution:
    entry: AppEntry | None
    alternatives: tuple[str, ...] = ()

    @property
    def ambiguous(self) -> bool:
        return self.entry is None and len(self.alternatives) > 1


ALIASES = {
    "browser": "google chrome",
    "calc": "calculator",
    "chrome": "google chrome",
    "code": "visual studio code",
    "vs code": "visual studio code",
    "vscode": "visual studio code",
}


def _normalise(value: str) -> str:
    return " ".join("".join(character.casefold() if character.isalnum() else " " for character in value).split())


class AppCatalog:
    def __init__(self, manual_file: str | Path | None = None) -> None:
        self.manual_file = Path(manual_file) if manual_file else None
        self._entries: tuple[AppEntry, ...] | None = None

    def refresh(self) -> tuple[AppEntry, ...]:
        entries = self._load_start_apps() + self._load_manual()
        unique: dict[str, AppEntry] = {}
        for entry in entries:
            unique.setdefault(_normalise(entry.name), entry)
        self._entries = tuple(sorted(unique.values(), key=lambda item: item.name.casefold()))
        return self._entries

    def entries(self) -> tuple[AppEntry, ...]:
        return self._entries if self._entries is not None else self.refresh()

    def _load_start_apps(self) -> list[AppEntry]:
        if os.name != "nt":
            return []
        fixed_script = "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
        try:
            result = run_request_process(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", fixed_script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
            )
            data = json.loads(result.stdout) if result.returncode == 0 and result.stdout.strip() else []
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
            return []
        if isinstance(data, dict):
            data = [data]
        return [
            AppEntry(str(item["Name"]).strip(), "start_app", (str(item["AppID"]).strip(),))
            for item in data
            if isinstance(item, dict) and item.get("Name") and item.get("AppID")
        ]

    def _load_manual(self) -> list[AppEntry]:
        if not self.manual_file or not self.manual_file.is_file():
            return []
        try:
            data = json.loads(self.manual_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        entries: list[AppEntry] = []
        if not isinstance(data, dict):
            return entries
        for name, command in data.items():
            if not isinstance(command, list) or not command or not all(isinstance(item, str) for item in command):
                continue
            expanded = tuple(os.path.expandvars(item) for item in command)
            entries.append(AppEntry(str(name).strip(), "command", expanded))
        return entries

    def resolve(self, query: str, *, threshold: float = 0.68, ambiguity_margin: float = 0.08) -> AppResolution:
        normalized = _normalise(query)
        normalized = ALIASES.get(normalized, normalized)
        if not normalized:
            return AppResolution(None)
        scores: list[tuple[float, AppEntry]] = []
        for entry in self.entries():
            candidate = _normalise(entry.name)
            if candidate == normalized:
                return AppResolution(entry)
            score = difflib.SequenceMatcher(None, normalized, candidate).ratio()
            if normalized in candidate or candidate in normalized:
                score = max(score, 0.90 - abs(len(normalized) - len(candidate)) * 0.005)
            scores.append((score, entry))
        scores.sort(key=lambda item: item[0], reverse=True)
        if not scores or scores[0][0] < threshold:
            return AppResolution(None)
        if len(scores) > 1 and scores[0][0] - scores[1][0] < ambiguity_margin:
            return AppResolution(None, (scores[0][1].name, scores[1][1].name))
        return AppResolution(scores[0][1])


def visible_windows() -> list[tuple[int, str]]:
    if os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    windows: list[tuple[int, str]] = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @callback_type
    def callback(handle: int, _: int) -> bool:
        if not user32.IsWindowVisible(handle):
            return True
        length = user32.GetWindowTextLengthW(handle)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(handle, buffer, length + 1)
        if buffer.value.strip():
            windows.append((int(handle), buffer.value.strip()))
        return True

    user32.EnumWindows(callback, 0)
    return windows


def window_process_id(handle: int) -> int:
    if os.name != 'nt':
        return 0
    pid = ctypes.c_ulong()
    function = ctypes.windll.user32.GetWindowThreadProcessId
    function.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
    function.restype = ctypes.c_ulong
    function(ctypes.c_void_p(handle), ctypes.byref(pid))
    return pid.value


def process_image(pid: int) -> str | None:
    if os.name != 'nt' or not pid:
        return None
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, pid)  # Query-limited access only.
    if not handle:
        return None
    try:
        value, size = ctypes.create_unicode_buffer(32768), ctypes.c_ulong(32768)
        query = kernel.QueryFullProcessImageNameW
        query.argtypes = (ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong))
        query.restype = ctypes.c_bool
        return value.value if query(handle, 0, value, ctypes.byref(size)) else None
    finally:
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel.CloseHandle(handle)


def foreground_window() -> int:
    if os.name != 'nt':
        return 0
    function = ctypes.windll.user32.GetForegroundWindow
    function.restype = ctypes.c_void_p
    return function() or 0


def process_package_family(pid: int) -> str | None:
    """Read a packaged process identity without inspecting its UI or content."""
    if os.name != 'nt' or not pid:
        return None
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        function = kernel.GetPackageFamilyName
        function.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p)
        function.restype = ctypes.c_long
        size = ctypes.c_uint32()
        if function(handle, ctypes.byref(size), None) != 122 or not 0 < size.value <= 1024:
            return None
        value = ctypes.create_unicode_buffer(size.value)
        return value.value if function(handle, ctypes.byref(size), value) == 0 else None
    finally:
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel.CloseHandle(handle)


def child_process_ids(handle: int) -> tuple[int, ...]:
    """Inspect UWP frame children without reading controls or sending input."""
    if os.name != 'nt':
        return ()
    found = set()
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_ssize_t)
    @callback_type
    def callback(child, parameter):
        pid = window_process_id(child)
        if pid:
            found.add(pid)
        return len(found) < 256
    function = ctypes.windll.user32.EnumChildWindows
    function.argtypes = (ctypes.c_void_p, callback_type, ctypes.c_ssize_t)
    function(ctypes.c_void_p(handle), callback, 0)
    return tuple(found)


def focus_window(handle: int) -> bool:
    if os.name != 'nt':
        return False
    user = ctypes.windll.user32
    user.IsWindow.argtypes = (ctypes.c_void_p,)
    if not user.IsWindow(ctypes.c_void_p(handle)):
        return False
    user.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
    user.ShowWindow(ctypes.c_void_p(handle), 9)  # Restore; no focus-stealing bypass.
    user.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
    return bool(user.SetForegroundWindow(ctypes.c_void_p(handle)))


def request_window_close(handle: int) -> bool:
    if os.name != 'nt':
        return False
    function = ctypes.windll.user32.PostMessageW
    function.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    return bool(function(ctypes.c_void_p(handle), 0x0010, 0, 0))


class WindowsAppTools:
    def __init__(self, catalog: AppCatalog, *, project_roots=()) -> None:
        self.catalog = catalog
        self.project_roots = tuple(Path(root).resolve() for root in project_roots)

    def definitions(self) -> tuple[ToolDefinition, ...]:
        base_schema = {
            "type": "object",
            "properties": {"app_name": {"type": "string", "minLength": 1, "maxLength": 120}},
            "required": ["app_name"],
            "additionalProperties": False,
        }
        window_schema = {**base_schema, 'properties': {**base_schema['properties'],
                         'window_handle': {'type': 'integer', 'minimum': 1}}}
        return (
            ToolDefinition(
                name='app.open_project', description='Open an allowed project folder in Antigravity or VS Code and observe its project-named editor window.',
                input_schema={'type':'object','properties':{
                    'app_name':{'type':'string','enum':['Antigravity','Visual Studio Code']},
                    'project':{'type':'string','minLength':1,'maxLength':1024},
                    'verify_only':{'type':'boolean'}},
                    'required':['app_name','project'],'additionalProperties':False},
                policy=ToolPolicy('open_app', RiskLevel.HARMLESS_LOCAL), timeout_seconds=15,
                handler=self.open_project, verifier=self.verify_project,
                preview=lambda args:(args['project'], f"Open project in {args['app_name']}", dict(args)),
                expected_postcondition='A process-matched editor window displays the requested project folder name.',
                verification_method='win32.editor_project_window',
            ),
            ToolDefinition(
                name="app.open",
                description="Open one installed Windows application and observe a matching window.",
                input_schema=base_schema,
                policy=ToolPolicy("open_app", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=20,
                handler=self.open_app,
                preview=lambda args: (args["app_name"], f"Open {args['app_name']}", dict(args)),
                verifier=self.verify_open,
                expected_postcondition="A matching application window is present after launch.",
                verification_method="win32.visible_windows",
            ),
            ToolDefinition(
                name="app.close",
                description="Gracefully request that matching Windows application windows close, then verify disappearance.",
                input_schema=window_schema,
                policy=ToolPolicy("close_app", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=15,
                handler=self.close_app,
                preview=lambda args: (args["app_name"], f"Close visible {args['app_name']} windows gracefully", dict(args)),
                verifier=self.verify_closed, expected_postcondition="The targeted window is absent after a graceful close request.",
                verification_method="win32.visible_windows",
            ),
            ToolDefinition(
                name="app.focus", description="Focus exactly one catalog-matched application window and read the foreground handle.",
                input_schema=window_schema, policy=ToolPolicy("open_app", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=self.focus_app, preview=lambda args: (args["app_name"], f"Focus {args['app_name']}", dict(args)),
                verifier=self.verify_focus, expected_postcondition="The selected application window is foreground.",
                verification_method="win32.foreground_window",
            ),
            ToolDefinition(
                name="app.windows", description="Enumerate visible window handles on this desktop without controlling them.",
                input_schema={"type":"object","properties":{},"required":[],"additionalProperties":False},
                policy=ToolPolicy("open_app", RiskLevel.HARMLESS_LOCAL), timeout_seconds=5, idempotent=True,
                handler=self.list_windows, preview=lambda args: ("visible windows", "Inspect visible window handles", {}),
                verifier=self.verify_windows, expected_postcondition="The reported window handles were independently reobserved.",
                verification_method="win32.visible_windows",
            ),
            ToolDefinition(
                name="app.discover",
                description="Refresh the local installed-application catalog.",
                input_schema={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
                policy=ToolPolicy("open_app", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=20,
                handler=self.discover,
                preview=lambda args: ("installed applications", "Read the Windows application catalog", {}),
                idempotent=True,
            ),
        )

    def _project_path(self, query):
        normalized = _normalise(query)
        if normalized in {'this', 'this project', 'current project', 'asher', 'asher project'} and self.project_roots:
            path = self.project_roots[0]
        else:
            candidate = Path(query).expanduser()
            matches = {root for root in self.project_roots
                       if _normalise(root.name).replace(' ', '') == normalized.replace(' ', '')}
            if not candidate.is_absolute():
                matches.update((root / candidate).resolve() for root in self.project_roots if (root / candidate).is_dir())
            if len(matches) > 1:
                raise ValueError('That project name is ambiguous. Give its exact folder path.')
            path = next(iter(matches)) if matches else candidate
            if not path.is_absolute():
                raise ValueError('Use an exact project folder path or a configured project name.')
            path = path.resolve()
        if not path.is_dir() or not any(path.is_relative_to(root) for root in self.project_roots):
            raise ValueError('The project folder is outside the configured project roots or does not exist.')
        if any(part.casefold() == '.git' or part.casefold().startswith('.venv') for part in path.parts):
            raise ValueError('Git metadata and Python environments cannot be opened as project targets.')
        return path

    @staticmethod
    def _editor_executable(app_name):
        relative = {'Antigravity':('Antigravity','Antigravity.exe'),
                    'Visual Studio Code':('Microsoft VS Code','Code.exe')}
        parts = relative.get(app_name)
        if parts is None:
            raise ValueError('This editor is unsupported for project opening.')
        executable = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / parts[0] / parts[1]
        if not executable.is_file():
            raise ValueError('The supported editor executable is unavailable.')
        return executable

    @staticmethod
    def _project_windows(app_name, project, executable):
        matches = []
        for handle, title in visible_windows():
            parts = re.split(r'\s+[\-\u2013\u2014]\s+', title)
            if _normalise(project.name) not in {_normalise(part) for part in parts}:
                continue
            pid = window_process_id(handle)
            image = process_image(pid) if pid else None
            if image and Path(image).resolve() == executable.resolve():
                matches.append((handle, pid))
        return matches

    def open_project(self, arguments, context):
        try:
            project = self._project_path(arguments['project'])
            executable = self._editor_executable(arguments['app_name'])
        except (OSError, ValueError) as error:
            return _tool_failure(context, 'project_unavailable', str(error))
        context.cancellation.raise_if_cancelled()
        if context.dry_run:
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                f'Dry run would open {project.name} in {arguments["app_name"]}.',
                (Evidence('dry_run_project', 'Project path and editor were resolved', {'project':str(project)}),), dry_run=True)
        matches = self._project_windows(arguments['app_name'], project, executable)
        if len(matches) > 1:
            return _tool_failure(context,'ambiguous_project_window',
                'More than one matching editor window is visible. Select the intended project window; nothing was launched.')
        if arguments.get('verify_only'):
            if not matches:
                return _tool_failure(context,'project_not_observed',
                    f'The requested {project.name} project window is still unverified in {arguments["app_name"]}. '
                    'Nothing was launched. Select the project in the editor, then ask me to check the project again.')
            return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
                f'Observed the requested project-named {arguments["app_name"]} window for {project.name}; nothing was launched.',
                (Evidence('project_check','Read-only project-window observation',{'project':str(project)}),))
        if not matches:
            environment = os.environ.copy()
            environment.pop('ELECTRON_RUN_AS_NODE', None)
            if arguments['app_name'] == 'Antigravity' and not (executable.parent / 'resources' / 'app' / 'product.json').is_file():
                subprocess.Popen([str(executable)], shell=False, env=environment)
                return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                    f'Antigravity opened. This installed app requires its project picker. Choose New Project, Add Folder, '
                    f'select {project}, then Create. Project selection is awaiting your action.',
                    (Evidence('project_handoff', 'Installed Antigravity project CLI is unsupported',
                              {'project':str(project), 'requires_owner_project_picker':True}),))
            subprocess.Popen([str(executable), '--new-window', str(project)], shell=False, env=environment)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                context.cancellation.raise_if_cancelled()
                matches = self._project_windows(arguments['app_name'], project, executable)
                if matches:
                    break
                time.sleep(.1)
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
            f'Project open requested for {project.name} in {arguments["app_name"]}.',
            (Evidence('project_dispatch', 'Requested project folder', {'project':str(project),
                'window_handles':[handle for handle, _ in matches]}),))

    def verify_project(self, arguments, context, result):
        method = 'win32.editor_project_window'
        condition = 'A process-matched editor window displays the requested project folder name.'
        context.cancellation.raise_if_cancelled()
        try:
            project = self._project_path(arguments['project'])
            executable = self._editor_executable(arguments['app_name'])
            matches = self._project_windows(arguments['app_name'], project, executable)
        except (OSError, ValueError):
            matches = []
        if len(matches) == 1:
            handle, pid = matches[0]
            return VerificationResult(EvidenceGrade.CONFIRMED, condition, method,
                (Evidence('project_window', 'Requested project-named editor window reobserved',
                    {'window_handle':handle, 'process_id':pid}, source=method),))
        return VerificationResult(EvidenceGrade.NOT_OBSERVED, condition, method,
            summary='Editor dispatch was sent. A unique requested project window has not been observed.')

    def discover(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        context.cancellation.raise_if_cancelled()
        entries = self.catalog.refresh()
        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Found {len(entries)} installed applications.",
            (Evidence("catalog_count", "Application catalog refreshed", {"count": len(entries)}),),
            dry_run=context.dry_run,
        )

    def open_app(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        query = arguments["app_name"].strip()
        resolution = self.catalog.resolve(query)
        if resolution.ambiguous:
            return _tool_failure(context, "ambiguous_target", f"Did you mean {' or '.join(resolution.alternatives)}?")
        if resolution.entry is None:
            return _tool_failure(context, "not_found", f"I could not find {query} in the installed application catalog.",
                                 evidence=(Evidence("missing_application", "The requested app name was absent from the local catalog", {"query": query}),))
        entry = resolution.entry
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                f"Dry run verified the request to open {entry.name}.",
                (Evidence("dry_run", "No application was launched", {"resolved_app": entry.name}),),
                dry_run=True,
            )
        context.cancellation.raise_if_cancelled()
        before = {handle for handle, _ in visible_windows()}
        try:
            if entry.kind == "start_app":
                process = subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{entry.command[0]}"])
            else:
                executable = entry.command[0]
                if ("\\" in executable or "/" in executable) and not Path(executable).is_file():
                    return _tool_failure(context, "executable_missing", f"The configured executable for {entry.name} does not exist.")
                process = subprocess.Popen(list(entry.command), shell=False)
        except OSError as error:
            return _tool_failure(context, "launch_failed", f"Could not launch {entry.name}: {type(error).__name__}")

        unlink = cancel_owned_process(process, context.cancellation)
        try:
            deadline = time.monotonic() + 8
            observed: tuple[int, str] | None = None
            target = _normalise(entry.name)
            while time.monotonic() < deadline:
                context.cancellation.raise_if_cancelled()
                for handle, title in visible_windows():
                    if ((target in _normalise(title) or _normalise(title) in target)
                            and self._matching_process(entry, handle)):
                        observed = (handle, title)
                        break
                if observed:
                    break
                time.sleep(0.2)
            if not observed:
                return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                                         f"{entry.name} was launched but no matching window was observed.",
                                         (Evidence('launch_dispatched', 'Process launch returned; application readiness was not observed'),))
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                f"{entry.name} is open." if observed[0] in before else f"Opened {entry.name}.",
                (Evidence("window_observed", "Process-matched application window observed", {"window_handle": observed[0], "window_title": observed[1], "process_id": self._matching_process(entry, observed[0]) or None}),),
            )
        finally:
            unlink()

    def verify_open(self, arguments: dict[str, Any], context: ToolContext, result: ToolResult) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        postcondition = "A matching application window is present after launch."
        method = "win32.visible_windows"
        launched = next((item for item in result.evidence if item.kind == "window_observed"), None)
        resolution = self.catalog.resolve(arguments["app_name"])
        if launched is None or resolution.entry is None:
            return VerificationResult(EvidenceGrade.NOT_OBSERVED, postcondition, method)
        target = _normalise(resolution.entry.name)
        for handle, title in visible_windows():
            pid = self._matching_process(resolution.entry, handle)
            if (handle == launched.data.get("window_handle") and target in _normalise(title)
                    and pid):
                return VerificationResult(
                    EvidenceGrade.CONFIRMED, postcondition, method,
                    (Evidence("window_reobserved", "Matching window remains present after launch",
                              {"window_handle": handle, "process_id": pid},
                              source=method),),
                    "The matching window was independently observed after dispatch.",
                )
        return VerificationResult(EvidenceGrade.NOT_OBSERVED, postcondition, method,
                                  summary="The matching window was not present at verification.")

    @staticmethod
    def _expected_images(entry):
        if entry.kind == 'start_app':
            identifier = entry.command[0].casefold()
            if identifier == 'chrome':
                return {'chrome.exe'}
            if identifier.startswith('microsoft.windowscalculator_'):
                return {'calc.exe', 'calculator.exe', 'calculatorapp.exe'}
            if identifier.startswith('microsoft.windowsnotepad_'):
                return {'notepad.exe'}
            return set()
        expected = Path(entry.command[0]).name.casefold()
        return {'calc.exe', 'calculator.exe', 'calculatorapp.exe'} if expected == 'calc.exe' else {expected}

    def _one_window(self, query, expected_handle=None):
        resolution = self.catalog.resolve(query)
        if resolution.entry is None or resolution.ambiguous:
            return None, 'A unique installed application must be selected.'
        entry = resolution.entry
        matches = []
        for handle, title in visible_windows():
            if expected_handle is not None and handle != expected_handle:
                continue
            if _normalise(entry.name) not in _normalise(title):
                continue
            if self._matching_process(entry, handle):
                matches.append((handle, title))
        if len(matches) != 1:
            return None, 'No unique process-matched window was found; no window was controlled.'
        return matches[0], ''

    def _matching_process(self, entry, handle):
        allowed = self._expected_images(entry)
        pid = window_process_id(handle)
        image = process_image(pid) if pid else None
        if entry.kind == 'start_app' and '!' in entry.command[0]:
            expected_family = entry.command[0].split('!', 1)[0].casefold()
            observed_family = process_package_family(pid)
            if observed_family and observed_family.casefold() == expected_family:
                return pid
        if image and Path(image).name.casefold() in allowed:
            return pid
        if image and Path(image).name.casefold() == 'applicationframehost.exe':
            for child_pid in child_process_ids(handle):
                child_image = process_image(child_pid)
                if child_image and Path(child_image).name.casefold() in allowed:
                    return child_pid
        return 0

    def list_windows(self, arguments, context):
        context.cancellation.raise_if_cancelled()
        handles = tuple(handle for handle, _title in visible_windows())
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                                 f'Observed {len(handles)} visible windows.',
                                 (Evidence('window_inventory', 'Visible handles inspected; titles are not retained', {'handles': handles}),),
                                 dry_run=context.dry_run)

    def verify_windows(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        before = set(result.evidence[0].data['handles'])
        after = {handle for handle, _ in visible_windows()}
        matches = before.issubset(after)
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.PARTIAL,
                                  'The reported window handles were independently reobserved.', 'win32.visible_windows',
                                  (Evidence('window_inventory_observed', 'Window handles re-enumerated', {'stable': matches}, source='win32.visible_windows'),))

    def focus_app(self, arguments, context):
        if context.dry_run:
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'], 'Would focus a uniquely identified application window.',
                                     (Evidence('dry_run', 'No window was focused'),), dry_run=True)
        selected, error = self._one_window(arguments['app_name'], arguments.get('window_handle'))
        if selected is None:
            return _tool_failure(context, 'ambiguous_or_unverified_window', error)
        context.cancellation.raise_if_cancelled()
        accepted = focus_window(selected[0])
        if not accepted:
            return _tool_failure(context, 'focus_refused', 'Windows refused the foreground request; no bypass was attempted.')
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'], 'Foreground request dispatched.',
                                 (Evidence('focus_dispatched', 'SetForegroundWindow accepted', {'handle': selected[0]}),))

    def verify_focus(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        handle = result.evidence[0].data['handle']
        selected, _ = self._one_window(arguments['app_name'], arguments.get('window_handle'))
        matches = selected is not None and selected[0] == handle and foreground_window() == handle
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.NOT_OBSERVED,
                                  'The selected application window is foreground.', 'win32.foreground_window',
                                  (Evidence('foreground_observed', 'Foreground handle read back', {'matches': matches}, source='win32.foreground_window'),))

    def verify_closed(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        handles = set(result.evidence[0].data['handles'])
        absent = not handles.intersection(handle for handle, _ in visible_windows())
        return VerificationResult(EvidenceGrade.CONFIRMED if absent else EvidenceGrade.NOT_OBSERVED,
                                  'The targeted window is absent after a graceful close request.', 'win32.visible_windows',
                                  (Evidence('close_observed', 'Target handle inspected after WM_CLOSE', {'absent': absent}, source='win32.visible_windows'),))

    def close_app(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        query = arguments["app_name"].strip()
        resolution = self.catalog.resolve(query)
        if resolution.ambiguous:
            return _tool_failure(context, "ambiguous_target", f"Did you mean {' or '.join(resolution.alternatives)}?")
        resolved_name = resolution.entry.name if resolution.entry else query
        normalized = _normalise(resolved_name)
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                f"Dry run verified the request to close {resolved_name}.",
                (Evidence("dry_run", "No window was closed", {"resolved_app": resolved_name}),),
                dry_run=True,
            )
        selected, error = self._one_window(query, arguments.get('window_handle'))
        if selected is None:
            return _tool_failure(context, "ambiguous_or_unverified_window", error)
        context.cancellation.raise_if_cancelled()
        if not request_window_close(selected[0]):
            return _tool_failure(context, "close_request_failed", "Windows rejected the graceful close request.")
        handles = {selected[0]}
        deadline = time.monotonic() + 8
        remaining = handles
        while time.monotonic() < deadline:
            context.cancellation.raise_if_cancelled()
            remaining = handles & {handle for handle, _ in visible_windows()}
            if not remaining:
                break
            time.sleep(0.2)
        return successful_result(
            context.metadata["call_id"], context.metadata["tool_name"],
            ("Close was dispatched; the window remains. A save dialog or owner decision may be pending. No process was terminated."
             if remaining else f"The targeted {resolved_name} window disappeared after graceful close."),
            (Evidence("close_dispatched", "WM_CLOSE sent to the uniquely process-matched target", {"handles": tuple(handles)}),),
        )


def _tool_failure(context: ToolContext, code: str, message: str, *, evidence: tuple[Evidence, ...] = ()) -> ToolResult:
    now = time.time()
    from datetime import UTC, datetime

    timestamp = datetime.fromtimestamp(now, UTC)
    return ToolResult(
        call_id=context.metadata["call_id"],
        tool_name=context.metadata["tool_name"],
        success=False,
        status="failed",
        message=message,
        error_code=code,
        evidence=evidence,
        started_at=timestamp,
        completed_at=timestamp,
    )
