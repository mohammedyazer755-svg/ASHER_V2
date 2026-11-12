# P14 companion boundary and threat model

This is a **status-only development slice**, disabled by default. It does not install a network listener, discover devices, ship a LAN daemon or provide a working phone connection. P13's current independent re-review accepts its code with risks; installer, long-run and physical performance gates still prevent production rollout. The owner has an iPhone, not an owned Android test device. No iOS client was created.

## Owner controls and lifecycle

The native Settings → Advanced → Phone companion preview opens local owner controls. Enable, Pair, Revoke and Disable require exact local confirmation and fresh strong device proof. The backend reuses the controller's PolicyEngine, ConfirmationStore, session/identity resolution and Windows Hello authenticator; no phone-supplied proof or owner override exists. Default dry run changes no setting and creates no pairing material. Run live only when explicitly choosing these local operations.

The preview does **not** start networking. Its invitation/code is displayed locally, never put in chat, WebChannel, clipboard, logs, tool results or job evidence. Use only trusted, reviewed host adapters for any future out-of-band exchange. Do not paste pairing material into an agent chat.

Each invitation is random, 60 seconds and single attempt/use. Its 16-character random code has at least 80 bits of entropy. The PC creates an ephemeral P-256 key; Android's non-exportable identity key derives the v2 channel key with ECDH/HKDF. A successful encrypted request proves possession of that key; there is no reusable bearer token. The invitation id also identifies this short-lived channel. At most four pending invitations/eight live channels are retained.

An adversarial fixture reproduced key substitution in the old v1 proof: its code proof did not bind the mobile public key. v2 includes the exact mobile public DER bytes in the length-prefixed proof hash and changes the protocol/commitment/proof/HKDF domain versions. v1 is rejected, with no compatibility downgrade. Existing pairings must be replaced. Python mock imports remain available but `code_proof` now takes the public key argument. This is a focused security correction to an undeployed scaffold, not a claim of live cross-language interoperability.

Device records store only owner id, public-key hash, status scope, expiry and revocation. Channel keys, private keys and code are RAM-only on PC. Channels expire after 300 seconds and are bound to the approving local owner session. A lock, unavailable monitor, revoked/expired session, emergency stop, revocation or disable denies subsequent requests. Unlock never restores old authority. Restart discards keys and counters and requires fresh owner-approved pairing; persisted metadata alone cannot authenticate a phone. Python cannot guarantee physical memory zeroization when references are dropped.

Disable persists the off flag and revokes devices. Phone-side Forget closes/deletes local keys and metadata; PC revocation requires the desktop control or expiry. Android keeps one channel/counter instance within a pairing and refuses persisted-peer reconnect after app restart. The existing Keystore ECDH purpose is API 31+, so pairing is explicitly unsupported on older Android even though the surrounding scaffold can launch on earlier API levels.

## Data flow

```mermaid
flowchart LR
  Owner[Local owner] --> UI[Native controls]
  UI --> Policy[Existing policy + exact confirmation + device proof]
  Policy --> Pair[Ephemeral pairing service]
  Pair --> Meta[(Existing SQLite: public device metadata)]
  Pair -. local display / trusted out of band .-> Android[Android Keystore identity]
  Android -. request + ECDH proof .-> Pair
```

```mermaid
flowchart LR
  Phone[ReadOnlyStatusClient] -->|AEAD frame over verified TLS 1.3| TLS[serve_one adapter]
  TLS --> Guard[Scope + key + sequence + expiry + revocation + owner session]
  Guard --> Read[Existing controller.list_jobs]
  Read --> Project[Fixed status projection: state + max 20 owner job summaries]
  Project -->|Encrypted command_result| Phone
  Phone --> Callback[Authenticated status callback]
  Phone -. no route .-> Tools[Tool actions / approval / unlock]
```

These arrows describe the implemented contract and fixture, **not a deployed Android/LAN transport**. Only the tests bind a loopback listener. The Android `StatusTransport` interface has no socket implementation. `onStatus` is an authenticated callback for a future local display/notification; Android OS/background notifications are not implemented or enabled.

## Permission and data matrix

| Input | Result |
| --- | --- |
| Current local owner + exact operation + valid device proof | Configure, invite, revoke or disable subject to existing policy; dry run does not mutate |
| Guest, missing/unregistered monitor, stale owner, proof denied or lock during proof | Denied |
| Paired live key with `status.read` | Current state and up to 20 canonical owner job id/status/dry-run summaries; no goal, transcript, tool arguments, filenames, memory, project content or credentials |
| Any remote unlock/approve/send/file change/shell/scope grant | Unsupported and denied; no call to `handle_text`, registry execution or approval |
| Replay, altered AEAD tag, wrong key/session/version, malformed/duplicate fields, unknown JSON command | Rejected; failed channel is discarded |
| Disable/revoke/expiry/restart | Old channel unavailable; no automatic retry, polling or resubmission |

The schema changes from 6 to 7 only add companion metadata/settings tables and migration bookkeeping. Existing memory/preferences/jobs remain in place. Back up before running a newer schema; rollback uses the pre-upgrade backup and previous binary as documented in `docs/RELEASE_AND_RECOVERY.md`.

## Threats and limits

Trust: local Windows owner/device proof and uncompromised OS, approved Android Keystore, reviewed host adapter and cryptographic libraries. Untrusted: network frames, deep links, pairing responses, claimed capabilities/biometrics, phone text and model output. Phone pairing never creates a desktop owner session or upgrades role/capabilities.

TLS is required by the one-request adapter; plain sockets/TLS downgrade fail closed. Prefix/JSON limits are 16 KiB and packet reads have a three-second absolute deadline. The loopback fixture uses an explicitly trusted, ephemeral test certificate and actual TLS/AEAD. A future client must validate the PC certificate/identity; never use cleartext, a trust-all manager or disable hostname checks. LAN certificate provisioning/pinning and protected persistent PC TLS identity are not implemented. The test key is a disposable fixture, not an exported owner credential.

An attacker can consume a leaked invitation attempt or cause a disconnect; availability is not guaranteed. Same-user malware, rooted/compromised phones and administrators are outside the application boundary. A response already dispatched before lock/revocation cannot be recalled. Android compilation, Keystore behavior, biometric UI, OS notifications, certificate pinning, emulator and physical-network behavior remain unverified. No broad rollout or production security certification follows from fixture tests.

## Repeatable checks and platform gate

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_companion_service tests.test_companion_tls tests.test_android_protocol tests.test_security_hardening tests.test_distribution -v
.\run_tests.ps1
```

When an owned Android 12+ device/emulator and Android SDK/JDK/Gradle are available, run from `android/`:

```text
gradle :app:testDebugUnitTest
gradle :app:assembleDebug
adb devices
```

Do not treat Python source-contract checks as Kotlin compilation. Before any phone rollout: provision/review a pinned TLS adapter and certificate storage; validate local pairing/code comparison, response completion and status callbacks; test replay, wrong peer, expiry, reboot, desktop lock, revoke, full disable and network loss with the owner present. Use no production profile or pairing credentials in tests. An iPhone cannot install this APK; an iOS client needs a separate approved design and implementation.

API references: [Android Keystore ECDH key purpose (API 31)](https://developer.android.com/reference/android/security/keystore/KeyProperties#PURPOSE_AGREE_KEY), [Python TLS contexts and version limits](https://docs.python.org/3.12/library/ssl.html#ssl.SSLContext.minimum_version).
