"""System/media/screenshot tools with dry-run and evidence-first results."""

from __future__ import annotations

import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from asher.core.cancellation import CancelledError
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.tools.windows import CoreAudioState, WindowsCoreAudioEndpoint
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult


class SystemTools:
    def __init__(self, screenshot_dir: str | Path, *, retention_count: int = 20, audio_endpoint_factory=None) -> None:
        self.screenshot_dir = Path(screenshot_dir)
        if retention_count < 1:
            raise ValueError("Screenshot retention_count must be positive")
        self.retention_count = retention_count
        self.audio_endpoint_factory = audio_endpoint_factory

    def _audio_endpoint(self):
        return (self.audio_endpoint_factory or WindowsCoreAudioEndpoint)()

    def definitions(self) -> tuple[ToolDefinition, ...]:
        empty = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
        audio_verification = {
            "verifier": self.verify_audio,
            "expected_postcondition": "The requested master volume or mute state is observed.",
            "verification_method": "windows.core_audio.read",
        }
        return (
            ToolDefinition(
                name='system.resources', description='Observe current CPU load, RAM availability and system-drive free space.',
                input_schema=empty, policy=ToolPolicy('public_system', RiskLevel.HARMLESS_LOCAL), timeout_seconds=5,
                handler=self.resources, preview=lambda args:('local resource counters','Read CPU, RAM and free space',{}),
                verifier=self.verify_resources, idempotent=True,
                expected_postcondition='Local resource counters were read from the operating system.',
                verification_method='windows.resources.read',
            ),
            ToolDefinition(
                name="system.audio_state", description="Read Windows master output volume and mute without changing them.",
                input_schema=empty, policy=ToolPolicy("media", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=self.audio_state, preview=lambda args: ("Windows master volume", "Read output volume and mute", {}),
                verifier=self.verify_audio_state, idempotent=True,
                expected_postcondition="Master volume and mute state were independently read.",
                verification_method="windows.core_audio.read",
            ),
            ToolDefinition(
                name="system.local_time", description="Read the local system date, time and timezone.",
                input_schema=empty, policy=ToolPolicy("public_clock", RiskLevel.CONVERSATION),
                timeout_seconds=2, handler=self.local_time, idempotent=True,
                preview=lambda args: ("system clock", "Read local date and time", {}),
                verifier=self.verify_local_time,
                expected_postcondition='Reported time agrees with a fresh local clock observation.',
                verification_method='system.clock.readback',
            ),
            ToolDefinition(
                name="system.volume_up", description="Increase Windows master volume.", input_schema=empty,
                policy=ToolPolicy("media", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=lambda args, ctx: self._adjust_volume(ctx, 0.10),
                preview=lambda args: ("Windows master volume", "Increase master volume", {}),
                **audio_verification,
            ),
            ToolDefinition(
                name="system.volume_down", description="Decrease Windows master volume.", input_schema=empty,
                policy=ToolPolicy("media", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=lambda args, ctx: self._adjust_volume(ctx, -0.10),
                preview=lambda args: ("Windows master volume", "Decrease master volume", {}),
                **audio_verification,
            ),
            ToolDefinition(
                name='system.set_mute', description='Set Windows master mute on or off without toggling an already-correct state.',
                input_schema={'type':'object','properties':{'muted':{'type':'boolean'}},'required':['muted'],'additionalProperties':False},
                policy=ToolPolicy('media',RiskLevel.HARMLESS_LOCAL),timeout_seconds=10,
                handler=lambda args,ctx:self._set_mute(ctx,args['muted']),idempotent=True,
                preview=lambda args:('Windows master volume','Mute output' if args['muted'] else 'Unmute output',dict(args)),
                **audio_verification,
            ),
            ToolDefinition(
                name="system.toggle_mute", description="Toggle Windows master mute.", input_schema=empty,
                policy=ToolPolicy("media", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=lambda args, ctx: self._toggle_mute(ctx),
                preview=lambda args: ("Windows master volume", "Toggle master mute", {}),
                **audio_verification,
            ),
            ToolDefinition(
                name="system.set_volume", description="Set Windows master output volume to an exact percentage from 0 to 100.",
                input_schema={"type": "object", "properties": {"percent": {"type": "integer", "minimum": 0, "maximum": 100}}, "required": ["percent"], "additionalProperties": False},
                policy=ToolPolicy("media", RiskLevel.HARMLESS_LOCAL), timeout_seconds=10,
                handler=lambda args, ctx: self._set_volume(ctx, args["percent"] / 100.0),
                preview=lambda args: ("Windows master volume", f"Set master volume to {args['percent']}%", dict(args)),
                **audio_verification,
            ),
            ToolDefinition(
                name="system.screenshot", description="Capture a screenshot and verify the image file.", input_schema=empty,
                # A screenshot can contain passwords, private messages, or
                # health/financial data.  Treat capture as sensitive even
                # though it remains local and is never sent automatically.
                policy=ToolPolicy("screenshot", RiskLevel.SENSITIVE), timeout_seconds=20,
                handler=self.screenshot,
                preview=lambda args: ("current screen", "Capture a local screenshot", {}),
            ),
            ToolDefinition(
                name="system.lock", description="Request a Windows lock after explicit confirmation.", input_schema=empty,
                policy=ToolPolicy("security", RiskLevel.SENSITIVE), timeout_seconds=10,
                handler=self.lock,
                preview=lambda args: ("Windows workstation", "Lock the workstation and require sign-in to resume", {}),
            ),
        )

    def verify_audio(self, arguments: dict[str, Any], context: ToolContext, result: ToolResult) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        before = next(item.data for item in result.evidence if item.kind == "core_audio_endpoint")
        with self._audio_endpoint() as endpoint:
            observed = endpoint.read()
        name = context.metadata["tool_name"]
        if name == 'system.set_mute':
            matches = observed.muted == arguments['muted']
        elif name == "system.toggle_mute":
            matches = observed.muted == (not before["before_muted"])
        else:
            target = (arguments["percent"] / 100.0 if name == "system.set_volume" else
                      max(0.0, min(1.0, before["before_volume"] + (0.10 if name == "system.volume_up" else -0.10))))
            matches = abs(observed.volume - target) <= 0.015
        return VerificationResult(
            EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
            "The requested master volume or mute state is observed.", "windows.core_audio.read",
            (Evidence("core_audio_reobserved", "Default render endpoint independently read after dispatch",
                      {"volume": observed.volume, "muted": observed.muted, "matches": matches},
                      source="windows.core_audio.read"),),
            "Requested audio state observed." if matches else "The audio endpoint does not match the requested state.",
        )

    def audio_state(self, arguments, context):
        context.cancellation.raise_if_cancelled()
        try:
            with self._audio_endpoint() as endpoint:
                observed = endpoint.read()
            return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                                     f"Master output volume is {round(observed.volume * 100)}%; mute is {'on' if observed.muted else 'off'}.",
                                     (Evidence('audio_state', 'Default output endpoint inspected',
                                               {'volume': observed.volume, 'muted': observed.muted}),), dry_run=context.dry_run)
        except Exception as error:
            return _failure(context, 'core_audio_failed', f'Output state unavailable: {type(error).__name__}')

    def verify_audio_state(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        before = result.evidence[0].data
        with self._audio_endpoint() as endpoint:
            observed = endpoint.read()
        stable = abs(observed.volume - before['volume']) <= .015 and observed.muted == before['muted']
        return VerificationResult(EvidenceGrade.CONFIRMED if stable else EvidenceGrade.PARTIAL,
                                  'Master volume and mute state were independently read.', 'windows.core_audio.read',
                                  (Evidence('audio_state_reobserved', 'Output endpoint independently read again',
                                            {'volume': observed.volume, 'muted': observed.muted}, source='windows.core_audio.read'),))

    @staticmethod
    def _resource_snapshot(cancellation):
        if os.name != 'nt':
            raise OSError('Windows resource counters are unavailable')
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD),
                        ('total', ctypes.c_ulonglong), ('available', ctypes.c_ulonglong),
                        ('total_pagefile', ctypes.c_ulonglong), ('available_pagefile', ctypes.c_ulonglong),
                        ('total_virtual', ctypes.c_ulonglong), ('available_virtual', ctypes.c_ulonglong),
                        ('extended_virtual', ctypes.c_ulonglong)]

        def cpu_times():
            idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                raise OSError('CPU counters unavailable')
            return tuple((value.dwHighDateTime << 32) | value.dwLowDateTime for value in (idle, kernel, user))

        cancellation.raise_if_cancelled()
        before = cpu_times()
        cancellation.wait(0.15)
        cancellation.raise_if_cancelled()
        after = cpu_times()
        idle, kernel, user = (end - start for start, end in zip(before, after))
        total = kernel + user
        memory = MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)) or total <= 0:
            raise OSError('Resource counters unavailable')
        disk = shutil.disk_usage(Path(os.environ.get('SystemRoot', r'C:\Windows')).anchor)
        return {'cpu_percent':round(max(0, min(100, (total-idle)*100/total)), 1),
                'ram_percent':int(memory.load), 'ram_available_gib':round(memory.available/2**30, 2),
                'ram_total_gib':round(memory.total/2**30, 2), 'system_drive_free_gib':round(disk.free/2**30, 2)}

    def resources(self, arguments, context):
        try:
            data = self._resource_snapshot(context.cancellation)
        except OSError:
            return _failure(context, 'resources_unavailable', 'Windows resource counters are unavailable.')
        message = (f'CPU {data["cpu_percent"]}% during this sample. RAM {data["ram_percent"]}% used, '
                   f'{data["ram_available_gib"]} GiB available. System drive has {data["system_drive_free_gib"]} GiB free.')
        if data['cpu_percent'] >= 85 or data['ram_percent'] >= 90 or data['system_drive_free_gib'] < 5:
            message += ' This sample shows resource pressure. Close unneeded applications and recheck.'
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'], message,
            (Evidence('resource_snapshot', 'Local OS counters sampled', data),), dry_run=context.dry_run)

    def verify_resources(self, arguments, context, result):
        data = self._resource_snapshot(context.cancellation)
        return VerificationResult(EvidenceGrade.CONFIRMED,
            'Local resource counters were read from the operating system.', 'windows.resources.read',
            (Evidence('resource_readback', 'Local OS counters independently sampled again', data,
                      source='windows.resources.read'),))

    def local_time(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        context.cancellation.raise_if_cancelled()
        now = datetime.now().astimezone()
        return successful_result(
            context.metadata["call_id"], context.metadata["tool_name"],
            now.strftime("It is %I:%M %p on %A, %d %B %Y (%Z)."),
            (Evidence("system_clock", "Read from this computer", {"iso8601": now.isoformat()}),),
            dry_run=context.dry_run,
        )

    def verify_local_time(self, arguments: dict[str, Any], context: ToolContext, result: ToolResult) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        postcondition = 'Reported time agrees with a fresh local clock observation.'
        method = 'system.clock.readback'
        try:
            timestamp = next(item.data['iso8601'] for item in result.evidence if item.kind == 'system_clock')
            observed = datetime.fromisoformat(timestamp)
            now = datetime.now().astimezone()
            if observed.tzinfo is not None and abs((now - observed).total_seconds()) <= 2:
                evidence = Evidence('clock_readback', 'Fresh local clock agrees with the reported timestamp',
                                    {'iso8601': now.isoformat()}, source=method)
                return VerificationResult(EvidenceGrade.CONFIRMED, postcondition, method, (evidence,))
        except (StopIteration, KeyError, TypeError, ValueError):
            pass
        return VerificationResult(EvidenceGrade.NOT_OBSERVED, postcondition, method)

    @staticmethod
    def _audio_evidence(before: CoreAudioState, after: CoreAudioState) -> tuple[Evidence, ...]:
        return (Evidence("core_audio_endpoint", "Windows default render endpoint state read before and after the command", {
            "before_volume": before.volume, "after_volume": after.volume,
            "before_muted": before.muted, "after_muted": after.muted,
        }),)

    def _set_volume(self, context: ToolContext, target: float) -> ToolResult:
        return self._volume_command(context, max(0.0, min(1.0, float(target))))

    def _adjust_volume(self, context: ToolContext, change: float) -> ToolResult:
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                "Dry run verified: master volume would change by 10 percentage points.",
                (Evidence("dry_run", "Core Audio endpoint was not changed", {"change": change}),), dry_run=True,
            )
        try:
            with self._audio_endpoint() as endpoint:
                context.cancellation.raise_if_cancelled()
                before = endpoint.read()
                target = max(0.0, min(1.0, before.volume + change))
                endpoint.set_volume(target)
                context.cancellation.raise_if_cancelled()
                after = endpoint.read()
        except Exception as error:
            return _failure(context, "core_audio_failed", f"Could not adjust Windows master volume: {type(error).__name__}")
        if abs(after.volume - target) > 0.015:
            return _failure(context, "volume_unverified", "Windows did not report the requested master volume after adjustment.")
        old_percent = round(before.volume * 100)
        new_percent = round(after.volume * 100)
        return successful_result(context.metadata["call_id"], context.metadata["tool_name"],
                                 f"Volume adjusted: {old_percent}% → {new_percent}%",
                                 self._audio_evidence(before, after))

    def _volume_command(self, context: ToolContext, target: float) -> ToolResult:
        if context.dry_run:
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"],
                                     f"Dry run verified: master volume would be set to {round(target * 100)}%.",
                                     (Evidence("dry_run", "Core Audio endpoint was not changed", {"target_volume": target}),), dry_run=True)
        try:
            with self._audio_endpoint() as endpoint:
                context.cancellation.raise_if_cancelled()
                before = endpoint.read()
                endpoint.set_volume(target)
                context.cancellation.raise_if_cancelled()
                after = endpoint.read()
        except Exception as error:
            return _failure(context, "core_audio_failed", f"Could not adjust Windows master volume: {type(error).__name__}")
        if abs(after.volume - target) > 0.015:
            return _failure(context, "volume_unverified", "Windows did not report the requested master volume after adjustment.")
        return successful_result(context.metadata["call_id"], context.metadata["tool_name"],
                                 f"Volume adjusted: {round(before.volume * 100)}% → {round(after.volume * 100)}%",
                                 self._audio_evidence(before, after))

    def _toggle_mute(self, context: ToolContext) -> ToolResult:
        if context.dry_run:
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"],
                                     "Dry run verified: system mute would be toggled.",
                                     (Evidence("dry_run", "Core Audio endpoint was not changed", {}),), dry_run=True)
        try:
            with self._audio_endpoint() as endpoint:
                context.cancellation.raise_if_cancelled()
                before = endpoint.read()
                endpoint.set_muted(not before.muted)
                context.cancellation.raise_if_cancelled()
                after = endpoint.read()
        except Exception as error:
            return _failure(context, "core_audio_failed", f"Could not toggle system audio mute: {type(error).__name__}")
        if after.muted == before.muted:
            return _failure(context, "mute_unverified", "Windows did not report a changed system mute state.")
        message = "System audio muted" if after.muted else "System audio unmuted"
        return successful_result(context.metadata["call_id"], context.metadata["tool_name"], message,
                                 self._audio_evidence(before, after))

    def _set_mute(self, context: ToolContext, target: bool) -> ToolResult:
        if context.dry_run:
            return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
                'Dry run: system audio would be '+('muted.' if target else 'unmuted.'),
                (Evidence('dry_run','Core Audio endpoint was not changed',{'muted':target}),),dry_run=True)
        try:
            with self._audio_endpoint() as endpoint:
                context.cancellation.raise_if_cancelled()
                before = endpoint.read()
                context.cancellation.raise_if_cancelled()
                if before.muted != target:
                    endpoint.set_muted(target)
                context.cancellation.raise_if_cancelled()
                after = endpoint.read()
        except CancelledError:
            raise
        except Exception as error:
            return _failure(context,'core_audio_failed',f'Could not set system mute: {type(error).__name__}')
        if after.muted != target:
            return _failure(context,'mute_unverified','Windows did not report the requested mute state.')
        return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
            'System audio muted' if target else 'System audio unmuted',self._audio_evidence(before,after))

    def screenshot(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                "Dry run verified screenshot capture.",
                (Evidence("dry_run", "No screenshot was written", {}),), dry_run=True,
            )
        try:
            import pyautogui

            self.screenshot_dir.mkdir(parents=True, exist_ok=True)
            path = self.screenshot_dir / f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png"
            image = pyautogui.screenshot()
            context.cancellation.raise_if_cancelled()
            image.save(path)
            if not path.is_file() or path.stat().st_size <= 0:
                return _failure(context, "unverified_file", "Screenshot capture did not produce a readable file.")
            width, height = image.size
            self._prune_screenshots()
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                f"Screenshot saved to {path.name}.",
                (Evidence("screenshot_file", "Screenshot file exists and has dimensions", {"path": str(path), "width": width, "height": height}),),
            )
        except Exception as error:
            return _failure(context, "capture_failed", f"Screenshot failed safely: {type(error).__name__}")

    def _prune_screenshots(self) -> None:
        """Keep a bounded local history so screen contents do not accumulate."""

        files = sorted(
            (item for item in self.screenshot_dir.glob("screenshot_*.png") if item.is_file()),
            key=lambda item: item.stat().st_mtime_ns,
            reverse=True,
        )
        for stale in files[self.retention_count :]:
            try:
                stale.unlink()
            except OSError:
                continue

    def lock(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                "Dry run verified workstation lock request.",
                (Evidence("dry_run", "The workstation was not locked", {}),), dry_run=True,
            )
        if os.name != "nt":
            return _failure(context, "unsupported_platform", "Workstation locking is available only on Windows.")
        try:
            import ctypes

            context.cancellation.raise_if_cancelled()
            if not ctypes.windll.user32.LockWorkStation():
                return _failure(context, "lock_rejected", "Windows rejected the lock request.")
            return successful_result(
                context.metadata["call_id"], context.metadata["tool_name"],
                "Windows accepted the workstation lock request.",
                (Evidence("lock_api_accepted", "LockWorkStation returned success", {}),),
            )
        except Exception as error:
            return _failure(context, "lock_failed", f"Could not lock Windows: {type(error).__name__}")


def _failure(context: ToolContext, code: str, message: str) -> ToolResult:
    now = datetime.now(UTC)
    return ToolResult(
        call_id=context.metadata["call_id"], tool_name=context.metadata["tool_name"],
        success=False, status="failed", message=message, error_code=code,
        started_at=now, completed_at=now,
    )
