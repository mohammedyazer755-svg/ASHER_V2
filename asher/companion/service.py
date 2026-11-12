"""Opt-in owner-approved status service. No listener, commands or remote sessions.

Transport adapters may call ``exchange`` only after establishing verified TLS.
The loopback TLS fixture exercises that contract; no LAN daemon ships here.
Pairing material and channel keys live in RAM only and are never returned via
tool results, history or the job journal. Restart requires fresh owner pairing.
"""
from dataclasses import dataclass, field
import hashlib
import json
import secrets
import threading
import time

from asher.companion.protocol import VERSION, make_invitation, complete_request, PcSecureChannel, b64d
from asher.security.policy import ToolPolicy
from asher.types import AuthMethod, RiskLevel, Role


def strict_json(raw):
    if not isinstance(raw, str) or not 0 < len(raw.encode('utf-8')) <= 16384:
        raise ValueError('Invalid message size')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON constant')))
    if not isinstance(value, dict): raise ValueError('JSON object required')
    return value


@dataclass
class _Connection:
    owner_session: object
    key_hash: str
    expires: float
    channel: PcSecureChannel = field(repr=False)


class CompanionService:
    def __init__(self, controller, *, clock=time.time):
        self.controller, self.database, self.clock = controller, controller.database, clock
        self._lock = threading.RLock()
        self._pending, self._channels = {}, {}

    @property
    def enabled(self):
        with self.database.connect() as db:
            return bool(db.execute('SELECT enabled FROM companion_settings WHERE singleton=1').fetchone()[0])

    def _owner(self, session):
        monitor = self.controller._desktop_monitor
        if monitor is None or not monitor.registered or monitor.stopping.is_set():
            raise PermissionError('Windows session monitoring unavailable')
        active = self.controller._resolve_session(session)
        if active is None or active.actor.role is not Role.OWNER or active.actor.user_id != self.controller.owner.user_id:
            raise PermissionError('Current local owner required')
        if self.controller.emergency_stopped:
            raise PermissionError('Emergency stop active')
        return active

    def _authorize(self, session, operation, arguments, confirmed):
        """Local administration only; reuse policy and exact one-use approvals."""
        self._owner(session)
        if not confirmed: raise PermissionError('Review and explicitly confirm the exact local operation')
        policy = ToolPolicy('security', RiskLevel.FINANCIAL_OR_SECURITY)
        decision = self.controller.registry.policy.evaluate(policy, session)
        if decision.kind.value != 'require_strong_auth':
            raise PermissionError('Local strong-auth checkpoint required')
        store = self.controller.registry.confirmations
        binding = dict(tool_name='companion.' + operation, target='read-only phone companion',
                       effect=operation, preview=arguments, risk=policy.risk, arguments=arguments)
        pending = store.create(session, **binding)
        try:
            proof = self.controller.strong_authenticator.verify(
                'ASHER phone companion: ' + operation + ' ' + json.dumps(arguments, sort_keys=True))
            if not proof.verified: raise PermissionError('Device proof unavailable or denied')
            self._owner(session)  # Lock/session/identity may change during Hello.
            approved = store.approve(pending.confirmation_id, session, AuthMethod.DEVICE_CREDENTIAL)
            approved = store.consume(approved, session, **binding)
            if not self.controller.registry.policy.evaluate(policy, session, approved).allowed:
                raise PermissionError('Policy denied companion administration')
        finally:
            store.reject(pending.confirmation_id, session)

    def configure(self, session, *, enabled, confirmed=False):
        if type(enabled) is not bool: raise ValueError('Explicit boolean required')
        self._authorize(session, 'enable' if enabled else 'disable', {'scope':'status.read'}, confirmed)
        if self.controller.config.dry_run: return False
        with self._lock, self.controller._desktop_lock:
            self._owner(session)
            with self.database.transaction() as db:
                db.execute('UPDATE companion_settings SET enabled=? WHERE singleton=1', (int(enabled),))
                if not enabled: db.execute('UPDATE companion_devices SET revoked=1')
            self.close()  # Never restore an older live channel after toggling.
        self.controller.audit.append('companion_setting', outcome='enabled' if enabled else 'disabled')
        return True

    def invite(self, session, *, confirmed=False):
        self._authorize(session, 'pair', {'scope':'status.read','invitation_seconds':60,'channel_seconds':300}, confirmed)
        if self.controller.config.dry_run: raise PermissionError('Dry run creates no pairing material')
        with self._lock, self.controller._desktop_lock:
            self._owner(session)
            if not self.enabled: raise PermissionError('Companion disabled')
            self._prune()
            if len(self._pending) >= 4 or len(self._channels) >= 8:
                raise PermissionError('Companion resource budget reached')
            invitation = make_invitation(pairing_id=secrets.token_hex(16),
                code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(16)),
                expires_at=int(self.clock()) + 60)
            self._pending[invitation.payload['pairing_id']] = (invitation, session)
            return invitation  # Trusted local display only. Never log/serialize via agent tools.

    def _prune(self):
        now = self.clock()
        self._pending = {k:v for k,v in self._pending.items() if v[0].payload['expires_at'] > now}
        for device in tuple(self._channels):
            if self._channels[device].expires <= now:
                self._drop(device)

    def _drop(self, device):
        channel = self._channels.pop(device, None)
        if channel: channel.channel.key = b''  # Drop references; Python cannot guarantee memory zeroization.

    def complete_pairing(self, request):
        request = strict_json(json.dumps(request, allow_nan=False))
        with self._lock, self.controller._desktop_lock:
            self._prune()
            pending = self._pending.pop(request.get('pairing_id'), None)
            if not self.enabled or pending is None: raise PermissionError('Invitation missing or consumed')
            invitation, session = pending
            self._owner(session)
            if len(self._channels) >= 8: raise PermissionError('Companion resource budget reached')
            response, key = complete_request(invitation, request)
            fingerprint = hashlib.sha256(b64d(request['mobile_public_key'])).hexdigest()
            device = invitation.payload['pairing_id']
            expires = self.clock() + 300
            with self.database.transaction() as db:
                db.execute('DELETE FROM companion_devices WHERE expires<=?', (self.clock(),))
                db.execute('INSERT INTO companion_devices(device_id,owner_id,public_key_hash,scope,expires,revoked) VALUES(?,?,?,?,?,0)',
                           (device, session.actor.user_id, fingerprint, 'status.read', expires))
            self._channels[device] = _Connection(session, fingerprint, expires, PcSecureChannel(key, device))
            self.controller.audit.append('companion_paired', outcome='status_only')
            # Existing invitation id is the channel session id. No secret bearer
            # credential is returned; the peer must prove its ECDH key via AEAD.
            return response

    def revoke(self, session, device, *, confirmed=False):
        if not isinstance(device, str) or len(device) != 32: raise ValueError('Invalid device id')
        self._authorize(session, 'revoke', {'device_id':device,'scope':'status.read'}, confirmed)
        if self.controller.config.dry_run: return False
        with self._lock, self.controller._desktop_lock:
            self._owner(session)
            with self.database.transaction() as db:
                db.execute('UPDATE companion_devices SET revoked=1 WHERE device_id=? AND owner_id=?', (device, session.actor.user_id))
            self._pending.pop(device, None)
            self._drop(device)
        self.controller.audit.append('companion_revoked', outcome='revoked')
        return True

    def devices(self, session):
        self._owner(session)
        with self.database.connect() as db:
            return tuple(dict(row) for row in db.execute(
                'SELECT device_id,scope,expires,revoked FROM companion_devices WHERE owner_id=? ORDER BY expires DESC LIMIT 100',
                (session.actor.user_id,)))

    def exchange(self, device, frame):
        # This internal API accepts no SessionContext, grants, approval proof,
        # tool name, arbitrary arguments or command executor from the phone.
        frame = strict_json(json.dumps(frame, allow_nan=False))
        with self._lock, self.controller._desktop_lock:
            self._prune()
            connection = self._channels.get(device)
            if not self.enabled or connection is None: raise PermissionError('Companion channel unavailable')
            try:
                self._owner(connection.owner_session)
                with self.database.connect() as db:
                    row = db.execute('SELECT * FROM companion_devices WHERE device_id=?', (device,)).fetchone()
                if (row is None or row['revoked'] or row['expires'] <= self.clock() or row['scope'] != 'status.read'
                        or row['owner_id'] != connection.owner_session.actor.user_id or row['public_key_hash'] != connection.key_hash):
                    raise PermissionError('Device credential expired, revoked or changed')
                payload = strict_json(connection.channel.decrypt(frame))
                if frame['t'] != 'command' or set(payload) != {'command'}:
                    raise ValueError('Only the status request schema is supported')
                if payload['command'] != 'read_status': raise PermissionError('Remote controls are unsupported')
                jobs = self.controller.list_jobs(connection.owner_session)[:20]
                # No goal, text, tool arguments, paths, project names or IDs from
                # the UI message layer. These are persisted canonical outcomes.
                status = {'v':VERSION,'scope':'status.read','state':self.controller.loop.states.current.value,
                          'jobs':[{'id':job['job_id'],'status':job['status'],'dry_run':bool(job['dry_run'])} for job in jobs]}
                return connection.channel.encrypt('command_result', json.dumps(status, separators=(',',':')))
            except Exception:
                self._drop(device)
                raise

    def close(self):
        with self._lock:
            self._pending.clear()
            for device in tuple(self._channels): self._drop(device)
