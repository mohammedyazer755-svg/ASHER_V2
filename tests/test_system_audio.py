from __future__ import annotations

import unittest
from types import SimpleNamespace

from asher.core.cancellation import CancellationToken
from asher.tools.system import SystemTools
from asher.tools.registry import ToolContext


class _Endpoint:
    def __init__(self, volume=0.35, muted=False, *, ignore_writes=False):
        self.volume, self.muted, self.ignore_writes = volume, muted, ignore_writes
    def __enter__(self): return self
    def __exit__(self, *_args): return None
    def read(self): return SimpleNamespace(volume=self.volume, muted=self.muted)
    def set_volume(self, value):
        if not self.ignore_writes: self.volume = value
    def set_muted(self, value):
        if not self.ignore_writes: self.muted = value


class SystemAudioTests(unittest.TestCase):
    def context(self, name, *, dry_run=False):
        return ToolContext(None, CancellationToken(), dry_run, {"call_id": "call-1", "tool_name": name})

    def test_volume_change_reports_verified_before_and_after_percentages(self):
        endpoint = _Endpoint()
        tools = SystemTools(".", audio_endpoint_factory=lambda: endpoint)
        result = tools._adjust_volume(self.context("system.volume_up"), 0.10)
        self.assertTrue(result.success)
        self.assertEqual(result.message, "Volume adjusted: 35% → 45%")
        self.assertEqual(result.evidence[0].data["before_volume"], 0.35)
        self.assertAlmostEqual(result.evidence[0].data["after_volume"], 0.45)
        self.assertFalse(result.evidence[0].data["before_muted"])

    def test_volume_and_mute_do_not_claim_success_without_observed_change(self):
        endpoint = _Endpoint(ignore_writes=True)
        tools = SystemTools(".", audio_endpoint_factory=lambda: endpoint)
        changed = tools._set_volume(self.context("system.set_volume"), 0.30)
        muted = tools._toggle_mute(self.context("system.toggle_mute"))
        self.assertFalse(changed.success)
        self.assertEqual(changed.error_code, "volume_unverified")
        self.assertFalse(muted.success)
        self.assertEqual(muted.error_code, "mute_unverified")

    def test_dry_run_does_not_open_the_audio_endpoint(self):
        tools = SystemTools(".", audio_endpoint_factory=lambda: self.fail("dry-run must not access Core Audio"))
        result = tools._set_volume(self.context("system.set_volume", dry_run=True), 0.30)
        self.assertTrue(result.success)
        self.assertTrue(result.dry_run)


if __name__ == "__main__":
    unittest.main()
