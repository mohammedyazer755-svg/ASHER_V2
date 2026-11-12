"""Release gates exercise real files/SQLite; no owner profiles or audio."""
import json
from pathlib import Path
import tempfile
import unittest


class ArtifactGateTests(unittest.TestCase):
    def test_packaged_public_silero_model_passes_but_other_onnx_fails(self):
        from asher.release import artifact_manifest
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            silero = root / '_internal/faster_whisper/assets/silero_vad_v6.onnx'
            silero.parent.mkdir(parents=True)
            silero.write_bytes(b'public-model-fixture')
            self.assertEqual(artifact_manifest(root)['files'][0]['path'], silero.relative_to(root).as_posix())
            unapproved = root / '_internal/unapproved.onnx'
            unapproved.write_bytes(b'unapproved-model-fixture')
            with self.assertRaises(ValueError): artifact_manifest(root)

    def test_private_files_and_reparse_sources_are_rejected(self):
        from asher.release import artifact_manifest
        for name in ('voice_contacts.json', '.env', 'asher.db', 'recordings/test.wav', 'models/owner.onnx'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'synthetic-private-fixture')
                with self.assertRaises(ValueError): artifact_manifest(root)

    def test_public_bundle_hashes_and_secret_detection(self):
        from asher.release import artifact_manifest
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'ASHER.exe').write_bytes(b'public-fixture')
            result = artifact_manifest(root)
            self.assertEqual(result['files'][0]['path'], 'ASHER.exe')
            self.assertEqual(len(result['files'][0]['sha256']), 64)
            (root / 'settings.json').write_text(json.dumps({'api_key': 'sk-' + 'syntheticfixture' * 3}))
            with self.assertRaises(ValueError): artifact_manifest(root)


class ProfileBackupTests(unittest.TestCase):
    def test_sqlite_wal_upgrade_backup_and_new_profile_restore(self):
        from scripts.profile_backup import backup, restore
        from asher.storage import Database
        from asher.preferences.store import PreferenceStore
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'old-profile'
            source.mkdir()
            db = Database(source / 'asher.db')
            PreferenceStore(db).set_ui_preference('sidebar_collapsed', True)
            (source / 'apps.json').write_text('{"fixture":"public"}')
            # Keep a live WAL connection; backup must use SQLite, not file copy.
            with db.connect() as connection:
                connection.execute("UPDATE schema_meta SET value='5' WHERE key='schema_version'")
                connection.commit()
                backup(source, root / 'backup')
            Database(source / 'asher.db')  # migrate an actual disposable old-schema DB
            self.assertTrue(PreferenceStore(Database(source / 'asher.db')).ui_preference('sidebar_collapsed'))
            restore(root / 'backup', root / 'restored')
            self.assertTrue(PreferenceStore(Database(root / 'restored/asher.db')).ui_preference('sidebar_collapsed'))
            self.assertEqual((root / 'restored/apps.json').read_bytes(), (source / 'apps.json').read_bytes())
            with self.assertRaises(FileExistsError): restore(root / 'backup', source)
            (root / 'backup/apps.json').write_text('tampered')
            with self.assertRaises(ValueError): restore(root / 'backup', root / 'denied')
            self.assertFalse((root / 'denied').exists())


class SmokeEvidenceTests(unittest.TestCase):
    def test_absent_or_stopped_monitor_cannot_report_success(self):
        from asher.release import smoke_report
        from asher.agent.controller import CompanionController
        from asher.config import AsherConfig
        from types import SimpleNamespace
        from threading import Event
        with tempfile.TemporaryDirectory() as directory:
            c = CompanionController(AsherConfig.load(Path(directory) / 'profile'))
            stopped = Event()
            stopped.set()
            for index, monitor in enumerate((None, SimpleNamespace(registered=True, stopping=stopped))):
                c._desktop_monitor = monitor
                output = Path(directory) / f'report-{index}.json'
                self.assertEqual(smoke_report(c, output), 1)
                report = json.loads(output.read_text())
                self.assertFalse(report['session_monitor'])
                self.assertFalse(report['passed'])


class UIConcurrencyTests(unittest.TestCase):
    def test_status_poll_and_worker_state_publish_do_not_deadlock(self):
        from asher.agent.controller import CompanionController
        from asher.config import AsherConfig
        from asher.core.state import AssistantState
        from asher.ui.companion_adapter import CompanionDesktopController
        import threading
        with tempfile.TemporaryDirectory() as directory:
            controller = CompanionController(AsherConfig.load(directory))
            adapter = CompanionDesktopController(controller)
            loop_held, snapshot_started = threading.Event(), threading.Event()
            state = adapter._state
            errors = []
            def snapshot():
                snapshot_started.set()
                return state()
            adapter._state = snapshot
            def publish():
                try:
                    with controller.loop._lock:
                        loop_held.set()
                        if not snapshot_started.wait(1): raise TimeoutError('No status poll')
                        controller.loop.states.transition(AssistantState.THINKING, 'Fixture worker update')
                except Exception as error:
                    errors.append(type(error).__name__)
            def poll():
                try: adapter.status()
                except Exception as error: errors.append(type(error).__name__)
            worker = threading.Thread(target=publish, daemon=True)
            ui = threading.Thread(target=poll, daemon=True)
            worker.start()
            self.assertTrue(loop_held.wait(1))
            ui.start()
            worker.join(1)
            ui.join(1)
            self.assertFalse(worker.is_alive() or ui.is_alive(), 'Status poll and state publication deadlocked')
            self.assertEqual(errors, [])
            adapter.close()


if __name__ == '__main__': unittest.main()
