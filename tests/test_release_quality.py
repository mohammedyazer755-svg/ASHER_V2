"""Release-script and benchmark evidence checks without live provider calls."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import benchmark_flagship as benchmark

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which('powershell.exe') or shutil.which('pwsh')


class ReleaseEvidenceTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt is optional')
    def test_closed_accessibility_policy_releases_child_filters_and_rings(self):
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout
        from asher.ui.accessibility import AccessibilityPolicy
        app = QApplication.instance() or QApplication([])
        root = QWidget(); button = QPushButton('Release focus'); QVBoxLayout(root).addWidget(button)
        policy = AccessibilityPolicy(root)
        try:
            root.show(); root.activateWindow(); button.setFocus(); app.processEvents()
            self.assertTrue(button.property('asherAccessible'))
            self.assertTrue(policy._rings)
            policy.detach()
            self.assertFalse(button.property('asherAccessible'))
            self.assertEqual(policy._rings, {})
        finally:
            policy.detach(); root.close(); root.deleteLater(); app.processEvents()

    def test_all_declared_dependencies_are_exactly_pinned(self):
        for filename in ('requirements-core.txt', 'requirements-optional.txt'):
            for line in (ROOT / filename).read_text().splitlines():
                if line.strip() and not line.startswith('#'):
                    self.assertRegex(line, r'^[A-Za-z0-9_.-]+==[0-9][^;\s]*(?:;.*)?$')

    def test_web_chat_shutdown_keeps_profile_alive_until_page_destruction(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from asher.ui import web_chat_widget
        if not web_chat_widget.WEBENGINE_AVAILABLE:
            self.skipTest('QtWebEngine is optional')
        host = SimpleNamespace(_closed=False, connected=True, _ready_timer=Mock(),
            channel=Mock(), bridge=Mock(), page=Mock(), view=Mock(), profile=Mock())
        web_chat_widget.WebChatHost.shutdown(host)
        host._ready_timer.stop.assert_called_once()
        host.page.setWebChannel.assert_called_once_with(None)
        host.profile.setParent.assert_called_once_with(web_chat_widget.QApplication.instance())
        host.page.destroyed.connect.assert_called_once_with(host.profile.deleteLater)
        host.profile.deleteLater.assert_not_called()
        host.page.deleteLater.assert_called_once()
        host.view.deleteLater.assert_called_once()
        web_chat_widget.WebChatHost.shutdown(host)
        host.page.deleteLater.assert_called_once()

    def test_readme_metrics_match_recorded_provider_counters(self):
        report = json.loads((ROOT / 'docs/benchmarks/local_phase5.json').read_text())
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        whisper = report['whisper']['warm_transcription_ms']
        ollama = report['ollama']['warm_generation_tokens_per_second']
        self.assertEqual(whisper['median'], statistics.median(whisper['samples']))
        self.assertEqual(ollama['median'], statistics.median(ollama['samples']))
        self.assertIn(f"{whisper['median']:.1f} ms median", readme)
        self.assertIn(f"{ollama['median']:.2f} tokens/sec median", readme)
        for count, duration, rate in zip(report['ollama']['eval_count'], report['ollama']['eval_duration_ns'], ollama['samples']):
            self.assertAlmostEqual(count / (duration / 1e9), rate, places=3)
        self.assertIn('.\\run_tests.ps1', readme)
        self.assertNotRegex(readme, r'img.shields.io/badge/Tests')
        self.assertNotIn('encrypted SQLite', readme)

    def test_benchmark_does_not_import_models_on_import(self):
        source = (ROOT / 'benchmark_flagship.py').read_text()
        self.assertNotIn('\nfrom faster_whisper', source)
        self.assertNotIn('\nfrom comtypes', source)

    def test_ollama_benchmark_calculates_generation_rate_from_nanoseconds(self):
        response = {'done': True, 'message': {'content': 'Public fixture'},
                    'eval_count': 80, 'eval_duration': 2_000_000_000, 'load_duration': 123}
        with patch.object(benchmark, 'local_json', side_effect=[
            {'models': [{'name': 'qwen3.5:9b', 'digest': 'fixture'}]}, response, response, response, response, {'version': 'fixture'},
        ]):
            report = benchmark.ollama_benchmark('qwen3.5:9b', 3, 10)
        self.assertEqual(report['warm_generation_tokens_per_second']['samples'], [40., 40., 40.])
        self.assertNotIn('Public fixture', json.dumps(report))

    def test_benchmark_rejects_empty_or_incomplete_generation(self):
        for payload in ({'done': False, 'message': {'content': 'partial'}}, {'done': True, 'message': {'content': ''}}):
            with patch.object(benchmark, 'local_json', side_effect=[
                {'models': [{'name': 'qwen3.5:9b', 'digest': 'fixture'}]}, payload, payload,
            ]):
                with self.assertRaises(RuntimeError):
                    benchmark.ollama_benchmark('qwen3.5:9b', 1, 10)


@unittest.skipUnless(POWERSHELL, 'PowerShell is needed for release script checks')
class PowerShellReleaseTests(unittest.TestCase):
    def ps(self, script, *, input_text=None):
        return subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-Command', script],
                              input=input_text, text=True, capture_output=True, timeout=30, cwd=ROOT)

    def test_release_scripts_parse(self):
        for filename in ('install.ps1', 'run_asher.ps1', 'run_tests.ps1', 'scripts/build_windows_release.ps1'):
            script = "$parseTokens=$null; $parseErrors=$null; [System.Management.Automation.Language.Parser]::ParseFile('" + filename + "',[ref]$parseTokens,[ref]$parseErrors) | Out-Null; if($parseErrors.Count) { $parseErrors | ForEach-Object Message; exit 1 }"
            result = self.ps(script)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_installer_cpu_fallback_check_is_read_only(self):
        script = r"""
function Get-CimInstance { param($ClassName)
 if ($ClassName -eq 'Win32_OperatingSystem') { return [pscustomobject]@{BuildNumber=22631;ProductType=1} }
 return [pscustomobject]@{TotalPhysicalMemory=16GB}
}
function Get-Command { param($Name,$ErrorAction)
 if ($Name -eq 'nvidia-smi') { return $null }
 if ($Name -eq 'ollama') { return [pscustomobject]@{Source='never-execute-ollama'} }
 return Microsoft.PowerShell.Core\Get-Command $Name -ErrorAction $ErrorAction
}
function Invoke-RestMethod { return [pscustomobject]@{models=@([pscustomobject]@{name='qwen3.5:9b'})} }
& .\install.ps1 -CheckOnly
"""
        result = self.ps(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('NVIDIA GPU unavailable', result.stdout)
        self.assertIn('no packages or models were installed', result.stdout)

    def test_installer_rejects_non_windows_11(self):
        result = self.ps("function Get-CimInstance { return [pscustomobject]@{BuildNumber=19045;ProductType=1} }; try { & .\\install.ps1 -CheckOnly; exit 1 } catch { if($_ -match 'requires Windows 11') { exit 0 }; exit 2 }")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_optional_ollama_does_not_block_safe_install_check(self):
        script = r"""
function Get-CimInstance { param($ClassName)
 if ($ClassName -eq 'Win32_OperatingSystem') { return [pscustomobject]@{BuildNumber=22631;ProductType=1} }
 return [pscustomobject]@{TotalPhysicalMemory=16GB}
}
function Get-Command { param($Name,$ErrorAction)
 if ($Name -in @('nvidia-smi','ollama')) { return $null }
 return Microsoft.PowerShell.Core\Get-Command $Name -ErrorAction $ErrorAction
}
& .\install.ps1 -CheckOnly
"""
        result = self.ps(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Deterministic text fallback remains available', result.stdout)
        self.assertIn('no packages or models were installed', result.stdout)

    def test_headless_launcher_forces_dry_run_and_returns_success(self):
        if not (ROOT / '.venv/Scripts/python.exe').exists():
            self.skipTest('Windows project environment is required')
        with tempfile.TemporaryDirectory(prefix='asher-launcher-') as directory:
            environment = {**os.environ, 'ASHER_DRY_RUN': 'false', 'OPENAI_API_KEY': '', 'ASHER_OLLAMA_URL': 'http://127.0.0.1:11434'}
            result = subprocess.run([POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                str(ROOT / 'run_asher.ps1'), '-Mode', 'headless', '-RuntimeDir', directory],
                input='exit\n', text=True, capture_output=True, timeout=30, cwd=ROOT, env=environment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('mode=headless live=False', result.stdout)
        self.assertIn('dry-run=True', result.stdout)
        self.assertIn('Exited code=0', result.stdout)
