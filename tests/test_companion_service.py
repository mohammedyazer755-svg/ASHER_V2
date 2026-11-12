"""Desktop companion boundary fixtures; never establish a real phone pairing."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.security.strong_auth import StrongAuthResult
from asher.companion.protocol import VERSION, HKDF_INFO, b64e, b64d, code_proof, invitation_digest, PcSecureChannel
try:
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False


@unittest.skipUnless(CRYPTO_AVAILABLE, 'Optional cryptography package unavailable')
class CompanionServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.auth = Mock()
        self.auth.verify.return_value = StrongAuthResult(True, 'fixture', 'fixture')
        self.c = CompanionController(replace(AsherConfig.load(self.temp.name), dry_run=False), strong_authenticator=self.auth)
        from types import SimpleNamespace
        from threading import Event
        # Native registration is a separate manual boundary; this is a fixture.
        self.c._desktop_monitor = SimpleNamespace(registered=True,stopping=Event(),close=lambda:None)
        self.s = self.c.create_owner_session()
        self.service = self.c.phone_companion

    def pair(self, *, complete=True):
        self.service.configure(self.s, enabled=True, confirmed=True)
        invitation = self.service.invite(self.s, confirmed=True)
        private = ec.generate_private_key(ec.SECP256R1())
        public = private.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        request = {'v':VERSION, 'pairing_id':invitation.payload['pairing_id'], 'nonce':invitation.payload['nonce'],
            'mobile_public_key':b64e(public), 'code_proof':b64e(code_proof(invitation.payload['pairing_id'], b64d(invitation.payload['nonce']), invitation.code, public)),
            'invitation_digest':b64e(invitation_digest(invitation.payload))}
        if not complete: return invitation, request, None, None
        response = self.service.complete_pairing(request)
        peer = serialization.load_der_public_key(b64d(invitation.payload['pc_public_key']))
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b64d(invitation.payload['nonce']), info=HKDF_INFO).derive(private.exchange(ec.ECDH(), peer))
        return invitation, request, response, PcSecureChannel(key, invitation.payload['pairing_id'])

    def test_disabled_and_unconfirmed_or_denied_owner_admin(self):
        self.assertFalse(self.service.enabled)
        with self.assertRaises(PermissionError): self.service.configure(self.s, enabled=True)
        with self.assertRaises(PermissionError): self.service.configure(self.c.create_guest_session(), enabled=True, confirmed=True)
        self.auth.verify.return_value = StrongAuthResult(False, 'fixture', 'denied')
        with self.assertRaises(PermissionError): self.service.configure(self.s, enabled=True, confirmed=True)
        self.assertFalse(self.service.enabled)

    def test_unavailable_native_monitor_cannot_authorize_pairing(self):
        self.c._desktop_monitor = None
        with self.assertRaises(PermissionError): self.service.configure(self.s,enabled=True,confirmed=True)
        self.assertFalse(self.service.enabled)
        self.auth.verify.assert_not_called()

    def test_pair_status_replay_and_no_sensitive_payloads(self):
        invitation, request, response, phone = self.pair()
        packet = phone.encrypt('command', '{"command":"read_status"}')
        with self.assertRaises(PermissionError): self.service.complete_pairing(request)
        reply = self.service.exchange(invitation.payload['pairing_id'], packet)
        status = json.loads(phone.decrypt(reply))
        self.assertEqual(status['scope'], 'status.read')
        self.assertNotIn('text', status)
        self.assertNotIn('owner_id', status)
        with self.assertRaises((ValueError, PermissionError)): self.service.exchange(invitation.payload['pairing_id'], packet)
        audit = self.c.config.runtime.audit_log.read_text()
        self.assertNotIn(invitation.code, audit)
        self.assertNotIn(request['code_proof'], audit)

    def test_pairing_proof_cannot_be_reused_with_substituted_mobile_key(self):
        _, request, _, _ = self.pair(complete=False)
        attacker = ec.generate_private_key(ec.SECP256R1())
        request['mobile_public_key'] = b64e(attacker.public_key().public_bytes(
            serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo))
        with self.assertRaises((ValueError,PermissionError)):
            self.service.complete_pairing(request)
        _, downgrade, _, _ = self.pair(complete=False)
        downgrade['v'] = 1
        with self.assertRaises((ValueError,PermissionError)):
            self.service.complete_pairing(downgrade)

    def test_remote_control_and_scope_expansion_never_dispatch(self):
        for command in ('unlock', 'approve', 'send_message', 'files.delete', 'execute_shell'):
            with self.subTest(command=command):
                invitation, _, _, phone = self.pair()
                with self.assertRaises(PermissionError):
                    self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command', json.dumps({'command':command})))
        invitation, _, _, phone = self.pair()
        with self.assertRaises(ValueError):
            self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command', '{"command":"read_status","scope":"owner"}'))

    def test_lock_revoke_disable_and_restart_invalidate_channel(self):
        invitation, _, _, phone = self.pair()
        self.c.desktop_session_changed(True, 'session_locked')
        with self.assertRaises(PermissionError): self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command','{"command":"read_status"}'))
        self.c.desktop_session_changed(False, 'session_unlocked')
        self.s = self.c.create_owner_session()
        invitation, request, response, phone = self.pair()
        self.service.revoke(self.s, invitation.payload['pairing_id'], confirmed=True)
        with self.assertRaises(PermissionError): self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command','{"command":"read_status"}'))
        invitation, _, _, phone = self.pair()
        self.service.configure(self.s, enabled=False, confirmed=True)
        self.assertFalse(self.service.enabled)
        with self.assertRaises(PermissionError): self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command','{"command":"read_status"}'))
        from asher.companion.service import CompanionService
        reopened = CompanionService(self.c)
        self.assertFalse(reopened.enabled)
        with self.assertRaises(PermissionError): reopened.exchange(invitation.payload['pairing_id'], {})

    def test_expiry_and_lock_during_authentication(self):
        invitation, _, _, phone = self.pair()
        self.service.clock = lambda: invitation.payload['expires_at'] + 1000
        with self.assertRaises(PermissionError): self.service.exchange(invitation.payload['pairing_id'], phone.encrypt('command','{"command":"read_status"}'))
        def locked(_):
            self.c.desktop_session_changed(True, 'session_locked')
            self.c.desktop_session_changed(False, 'session_unlocked')
            return StrongAuthResult(True, 'fixture', 'fixture')
        self.auth.verify.side_effect = locked
        with self.assertRaises(PermissionError): self.service.configure(self.s, enabled=True, confirmed=True)

    def test_restart_expired_invitation_and_wrong_key_fail_closed(self):
        from asher.companion.service import CompanionService
        invitation, request, response, phone = self.pair()
        reopened = CompanionService(self.c)
        self.assertTrue(reopened.enabled)
        with self.assertRaises(PermissionError): reopened.exchange(invitation.payload['pairing_id'], {})
        bad = PcSecureChannel(b'F'*32,invitation.payload['pairing_id'])
        with self.assertRaises(Exception): self.service.exchange(invitation.payload['pairing_id'],bad.encrypt('command','{"command":"read_status"}'))
        self.service.clock = lambda: invitation.payload['expires_at'] + 1
        with self.assertRaises(PermissionError): self.service.complete_pairing(request)

    def test_dry_run_and_metadata_are_non_secret(self):
        from asher.companion.service import CompanionService
        dry = CompanionController(AsherConfig.load(Path(self.temp.name)/'dry'),strong_authenticator=self.auth)
        dry._desktop_monitor = self.c._desktop_monitor
        session = dry.create_owner_session()
        service = CompanionService(dry)
        self.assertFalse(service.configure(session,enabled=True,confirmed=True))
        self.assertFalse(service.enabled)
        invitation, _, _, _ = self.pair()
        with self.c.database.connect() as db:
            rows = [dict(row) for row in db.execute('SELECT * FROM companion_devices')]
        self.assertNotIn(invitation.code,str(rows))
        self.assertEqual(rows[0]['scope'],'status.read')


class CompanionMigrationTests(unittest.TestCase):
    def test_version_six_profile_preserved_and_companion_defaults_disabled(self):
        from asher.storage import Database, SCHEMA_VERSION
        from asher.preferences.store import PreferenceStore
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'asher.db'
            db = Database(path)
            PreferenceStore(db).set_ui_preference('sidebar_collapsed',True)
            with db.transaction() as c:
                c.execute('DROP TABLE companion_settings')
                c.execute('DROP TABLE companion_devices')
                c.execute("UPDATE schema_meta SET value='6' WHERE key='schema_version'")
            reopened = Database(path)
            self.assertTrue(PreferenceStore(reopened).ui_preference('sidebar_collapsed'))
            with reopened.connect() as c:
                self.assertEqual(c.execute('SELECT enabled FROM companion_settings').fetchone()[0],0)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM companion_devices').fetchone()[0],0)
                self.assertEqual(int(c.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]),SCHEMA_VERSION)


if __name__ == '__main__': unittest.main()
