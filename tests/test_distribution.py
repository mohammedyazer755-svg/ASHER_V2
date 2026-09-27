"""Clean-user-profile and portable distribution lifecycle regressions."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from asher.memory.store import MemoryStore
from asher.paths import RuntimePaths, application_catalog_path
from asher.preferences.store import PreferenceStore
from asher.security.users import UserStore
from asher.storage import Database


ROOT = Path(__file__).resolve().parents[1]


class DistributionLifecycleTests(unittest.TestCase):
    def test_fresh_install_initializes_roaming_appdata_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            roaming = Path(temporary) / "Roaming"
            local = Path(temporary) / "Local"
            with patch.dict(os.environ, {"APPDATA": str(roaming), "LOCALAPPDATA": str(local),
                                         "ASHER_RUNTIME_DIR": ""}):
                runtime = RuntimePaths.discover().ensure()
            self.assertEqual(runtime.root, (roaming / "ASHER").resolve())
            for directory in (runtime.root, runtime.recordings, runtime.models,
                              runtime.evaluations, runtime.screenshots):
                self.assertTrue(directory.is_dir())
            catalog = application_catalog_path(runtime.root)
            self.assertTrue(catalog.is_file())
            self.assertIn('"calculator"', catalog.read_text(encoding="utf-8"))

    def test_existing_localappdata_profile_is_kept_for_upgrade_compatibility(self):
        with tempfile.TemporaryDirectory() as temporary:
            roaming = Path(temporary) / "Roaming"
            local = Path(temporary) / "Local"
            old_profile = local / "Asher"
            old_profile.mkdir(parents=True)
            (old_profile / "asher.db").write_bytes(b"existing user profile")
            with patch.dict(os.environ, {"APPDATA": str(roaming), "LOCALAPPDATA": str(local),
                                         "ASHER_RUNTIME_DIR": ""}):
                runtime = RuntimePaths.discover()
            self.assertEqual(runtime.root, old_profile.resolve())
            self.assertFalse((roaming / "ASHER").exists())

    def test_memory_and_settings_survive_a_simulated_version_upgrade(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime = RuntimePaths(Path(temporary), Path(temporary) / "asher.db",
                                   Path(temporary) / "audit.jsonl", Path(temporary) / "recordings",
                                   Path(temporary) / "models", Path(temporary) / "evaluations",
                                   Path(temporary) / "screenshots").ensure()
            first_db = Database(runtime.database)
            owner = UserStore(first_db).ensure_owner("Distribution Test")
            memory = MemoryStore(first_db).put(
                owner, owner_id=owner.user_id, memory_type="project_goal",
                key="release target", value="portable Windows build", source="explicit text",
                confidence=1.0, confirmed=True,
            )
            first_preferences = PreferenceStore(first_db)
            first_preferences.set_ui_preference("sidebar_collapsed", True)
            first_preferences.configure(enabled=True)

            # A new process/version reconnects to the same persistent profile.
            upgraded_db = Database(RuntimePaths.discover(runtime.root).database)
            upgraded_owner = UserStore(upgraded_db).ensure_owner("Distribution Test")
            self.assertEqual(MemoryStore(upgraded_db).get(upgraded_owner, memory.memory_id).value,
                             "portable Windows build")
            self.assertTrue(PreferenceStore(upgraded_db).ui_preference("sidebar_collapsed"))
            self.assertTrue(PreferenceStore(upgraded_db).enabled)

    def test_clean_uninstall_removes_program_files_without_deleting_user_profile(self):
        # The portable/Inno install owns only its installation directory.
        # Registry and process lifecycle remain empty because the installer
        # declares no custom registry writes, run-at-login tasks, services, or
        # child-process launch hooks.
        with tempfile.TemporaryDirectory() as temporary:
            install = Path(temporary) / "Programs" / "ASHER"
            profile = Path(temporary) / "AppData" / "ASHER"
            install.mkdir(parents=True)
            profile.mkdir(parents=True)
            (install / "ASHER.exe").write_bytes(b"fixture executable")
            (profile / "asher.db").write_bytes(b"persistent user data")
            installer = (ROOT / "scripts" / "installer.iss").read_text(encoding="utf-8")
            self.assertNotRegex(installer, r"(?im)^\s*\[Registry\]")
            self.assertNotRegex(installer, r"(?im)^\s*\[Run\]")
            self.assertNotRegex(installer, r"(?im)^\s*\[UninstallRun\]")
            # Simulate Inno's recursive removal of {app}; appdata is deliberately
            # outside that tree and survives so reinstalling does not erase data.
            for path in sorted(install.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            install.rmdir()
            self.assertFalse(install.exists())
            self.assertEqual((profile / "asher.db").read_bytes(), b"persistent user data")


if __name__ == "__main__":
    unittest.main()
