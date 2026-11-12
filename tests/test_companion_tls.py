"""Actual TLS loopback fixture, not an emulator or LAN deployment."""
from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import unittest
from unittest.mock import Mock

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
from asher.companion.transport import serve_one, read_packet, write_packet
from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.security.strong_auth import StrongAuthResult
from asher.companion.protocol import VERSION, HKDF_INFO, b64e, b64d, code_proof, invitation_digest, PcSecureChannel
import json
from dataclasses import replace


@unittest.skipUnless(CRYPTO_AVAILABLE, 'Optional cryptography package unavailable')
class TLSFixtureTests(unittest.TestCase):
    def test_tls13_loopback_and_plaintext_rejection(self):
        service = Mock()
        with socket.socket() as raw, self.assertRaises(PermissionError): serve_one(raw, service)
        service.exchange.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            auth = Mock()
            auth.verify.return_value = StrongAuthResult(True,'fixture','fixture')
            controller = CompanionController(replace(AsherConfig.load(root/'profile'),dry_run=False), strong_authenticator=auth)
            from types import SimpleNamespace
            controller._desktop_monitor = SimpleNamespace(registered=True,stopping=threading.Event(),close=lambda:None)
            self.addCleanup(controller.close)
            service = controller.phone_companion
            owner = controller.create_owner_session()
            service.configure(owner,enabled=True,confirmed=True)
            invitation = service.invite(owner,confirmed=True)
            mobile = ec.generate_private_key(ec.SECP256R1())
            public = mobile.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
            request = {'v':VERSION,'pairing_id':invitation.payload['pairing_id'],'nonce':invitation.payload['nonce'],
                'mobile_public_key':b64e(public), 'code_proof':b64e(code_proof(invitation.payload['pairing_id'],b64d(invitation.payload['nonce']),invitation.code,public)),
                'invitation_digest':b64e(invitation_digest(invitation.payload))}
            service.complete_pairing(request)
            pc_key = serialization.load_der_public_key(b64d(invitation.payload['pc_public_key']))
            channel_key = HKDF(algorithm=hashes.SHA256(),length=32,salt=b64d(invitation.payload['nonce']),info=HKDF_INFO).derive(mobile.exchange(ec.ECDH(),pc_key))
            phone = PcSecureChannel(channel_key,invitation.payload['pairing_id'])
            key = ec.generate_private_key(ec.SECP256R1())
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')])
            now = datetime.now(timezone.utc)
            cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
                .not_valid_after(now+timedelta(minutes=10)).add_extension(x509.SubjectAlternativeName([
                    x509.DNSName('localhost'), x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False)
                .sign(key,hashes.SHA256()))
            (root/'cert.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            # Ephemeral TEST ONLY identity; temporary directory removed, never
            # logged, committed, copied from owner credentials or used on LAN.
            (root/'key.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server.minimum_version = ssl.TLSVersion.TLSv1_3
            server.load_cert_chain(root/'cert.pem', root/'key.pem')
            client = ssl.create_default_context(cafile=str(root/'cert.pem'))
            client.minimum_version = ssl.TLSVersion.TLSv1_3
            errors = []
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                listener.listen(1)
                listener.settimeout(5)
                def run():
                    try:
                        raw, _ = listener.accept()
                        with raw, server.wrap_socket(raw, server_side=True) as tls:
                            serve_one(tls, service)
                    except Exception as error: errors.append(type(error).__name__)
                thread = threading.Thread(target=run,daemon=True)
                thread.start()
                with socket.create_connection(listener.getsockname(),timeout=3) as raw, client.wrap_socket(raw,server_hostname='localhost') as tls:
                    self.assertEqual(tls.version(),'TLSv1.3')
                    write_packet(tls, phone.encrypt('command','{"command":"read_status"}'))
                    self.assertEqual(json.loads(phone.decrypt(read_packet(tls)))['scope'],'status.read')
                thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors,[])

    def test_parser_rejects_duplicate_keys_and_oversized_prefix(self):
        from asher.companion.service import strict_json
        with self.assertRaises(ValueError): strict_json('{"command":"read_status","command":"unlock"}')
        with self.assertRaises(ValueError): strict_json('{"v":NaN}')
        from io import BytesIO
        class Stream:
            def __init__(self,data): self.data=BytesIO(data)
            def recv(self,size): return self.data.read(size)
        with self.assertRaises(ValueError): read_packet(Stream(b'\x7f\xff\xff\xff'))
        with self.assertRaises(ValueError): read_packet(Stream(b'\x00\x00'))


if __name__ == '__main__': unittest.main()
