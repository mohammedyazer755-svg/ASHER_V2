# ASHER Android companion

## P14 status-only preview

The desktop backend now provides disabled-by-default owner pairing, a fixed `status.read` scope, durable device revocation metadata, single-use invitations, five-minute channels, replay rejection and exact local device-proof controls. The shared v2 primitives live in `asher/companion/protocol.py`; `pc_mock/protocol.py` retains the import path for tests. The proof now binds the mobile public key after a demonstrated v1 key-substitution weakness. v1 is rejected with no downgrade; pair again. `code_proof` requires the mobile public DER key as its fourth argument.

**No production network listener or Android socket adapter is installed.** `ReadOnlyStatusClient` is a typed facade for a future verified TLS transport; its status callback is not an Android OS notification implementation. Remote commands, Windows unlock and approvals have no desktop route. Native desktop controls are under Settings → Advanced → Phone companion preview; dry run does not enable or pair anything.

Secure Keystore ECDH pairing requires **Android 12 / API 31+** and fails explicitly on older devices. Phone process restart requires fresh owner pairing; a live pairing reuses its channel/counters rather than resetting sequence numbers on reconnect. Forget pairing deletes local keys/metadata; revoke or disable on the PC invalidates desktop access. Keys are never stored in the PC database.

Current owner device is **iOS**. Android SDK, JDK, Gradle and ADB were not detected on this host: APK, Kotlin unit execution, emulator and device/LAN checks are **NOT RUN**. No iOS app is supplied. See [P14 threat model/data flows and limits](../docs/security/P14_COMPANION.md) and [handoff](../docs/roadmap/handoffs/P14.md). The earlier scaffold description below is historical protocol/design context, not proof of a working transport or protected remote commands.

This directory is a standalone Android/Kotlin companion scaffold. It is
deliberately transport-agnostic: a future Wi-Fi, Bluetooth, or USB adapter can
implement the small `SecureChannel` interface without moving keys into the UI.

## Build

From this directory, with Android SDK (API 35), JDK 17, and Gradle 8.7+:

```text
gradle :app:testDebugUnitTest
gradle :app:assembleDebug
```

The current development machine does not have Java, Gradle, ADB, or an Android
SDK, so emulator, biometric, and APK verification remain explicitly
unperformed. The project files use standard Android Gradle Plugin conventions
and are ready to build once that toolchain is installed.

## Pairing protocol (version 2, not wire-compatible with v1)

1. The PC creates a short-lived invitation containing `pairing_id`, a P-256
   public key, a random nonce, an expiry, and a code commitment. It displays a
human-checkable code next to the QR/deep link (`asher://pair?...`). The
commitment covers the pairing id, key, nonce, expiry, and code.
2. The Android user scans/pastes the invitation and enters the code visible on
   the PC. Android recomputes the commitment and refuses a mismatch or expired
   invitation. This comparison is the out-of-band MITM check; accepting a QR
   without comparing the code is not safe.
3. Android creates a non-exportable P-256 identity key in `AndroidKeyStore` and
   sends a `pairing_request` containing its public key, invitation digest, and
   a code proof bound to that exact mobile public key. The private key never enters JSON, logs, preferences, or the
   transport.
4. The PC responds with its invitation key and a transcript MAC. Both sides
   derive `HKDF-SHA-256(ECDH, nonce, "asher/companion/channel/v2")` and retain
   only public peer metadata plus the Keystore alias on Android.
5. Each transport connection gets a fresh session id and a `SecureChannel`.
   Payloads are encrypted with `AES-256-GCM`; the canonical frame header is
   authenticated as AAD. A four-byte big-endian length prefix frames JSON.
   Sequence numbers start at zero and must increase exactly by one. Replays,
   gaps, wrong sessions, oversized frames, bad tags, and unsupported versions
   are rejected without advancing the receive counter.

Wire keys are intentionally short and stable:

| Object | Keys |
| --- | --- |
| Invitation | `v`, `pairing_id`, `pc_public_key`, `nonce`, `code_commitment`, `expires_at` |
| Request | `v`, `pairing_id`, `mobile_public_key`, `nonce`, `invitation_digest`, `code_proof` |
| Response | `v`, `pairing_id`, `pc_public_key`, `nonce`, `transcript_mac` |
| Frame | `v`, `t`, `sid`, `seq`, `iv`, `ct` |

The canonical AAD/header ordering is:

```json
{"seq":0,"sid":"session","t":"command","v":2}
```

Implementations must use URL-safe, unpadded Base64 for all binary fields and
UTF-8 JSON. Unknown message types and protocol versions fail closed.

## Authorization model

Pairing is local, code-confirmed and authorized by the PC owner. Only the fixed
`read_status` request is accepted by the PC. Conversation, private memory,
unlocking, approvals and consequential commands have no PC route. Legacy
Android biometric/capability scaffolding is not a desktop grant and is not
enabled by the P14 read-only facade. Android runtime permissions (Bluetooth, notifications,
and calling) are separate from these capability grants and are requested only
when the user opts into the relevant feature.

`EncryptedSharedPreferences` stores pairing metadata and capability grants;
private key material remains in `AndroidKeyStore`. `network_security_config.xml`
disables cleartext traffic and trusts system certificates only. Revoke pairing
deletes the Keystore key and encrypted metadata.

## Host transport contract

The app does not open a socket implicitly. A host adapter should:

- establish a TLS 1.3 transport with certificate/public-key pinning where the PC
  endpoint supports it;
- feed exactly one `FrameCodec` length-prefixed frame at a time to
  `SecureChannel.decrypt`;
- create a new channel/session after reconnect (never reset sequence numbers on
  a live channel);
- stop forwarding commands when `PermissionPolicy` returns a denial; and
- erase channel state on logout, revoke, or authentication failure.

The protocol layer is intentionally usable with a PC mock for deterministic
tests without granting the Android app network or device-control side effects.
