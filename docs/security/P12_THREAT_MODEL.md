# P12 security boundaries and permission matrix

Reviewed on Windows, 2026-11-07. This is a scoped hardening increment, not a claim that arbitrary desktop automation is sandboxed.

## Trust and threats

The local owner and Windows authentication are trusted. Webpages, retrieved documents, README/code comments, voice transcripts and coding-agent/model replies are data, not authorization. Session IDs, tool arguments and evidence supplied by callers must not substitute for stored identity, exact one-use confirmation, or registered postcondition observers. The threat model includes stale sessions, lock during authentication, queued actions after cancellation, instructions to upload credentials, out-of-root paths, redirects and replay after uncertain dispatch.

Malware already executing as the Windows user, administrators, compromised dependencies and malicious kernel components are outside this application boundary. Credential Manager protects storage; it does not isolate credentials from all other programs running as the same user. Content filtering is conservative defense in depth, not a complete semantic prompt-injection detector.

## Permission matrix

| Surface | Required authority and restrictions | Lock behavior |
| --- | --- | --- |
| Local conversation | Active canonical session; guest conversation does not grant tools | Revoke sessions and cancel requests |
| Harmless local tools | Current actor, capability and authenticated method through existing PolicyEngine | Deny new dispatch; cancel registered operations |
| Private files/memory and consequential actions | Existing role/capability, exact arguments, one-use confirmation; device proof at existing sensitive risk threshold; allowed roots | Cancel confirmations and jobs; no automatic resume |
| Explicit web/browser actions | Existing public-web policy, configured domain/redirect/download restrictions; owner login/MFA/CAPTCHA handoff | Cancel worker tokens; close owned context on worker thread |
| Cloud reasoning | Explicit configured/approved reasoning mode; bounded redacted context; credentials alone do not approve cloud | Cancel request; already transmitted data cannot be recalled |
| Remote/untrusted caller | No new remote trust or override; guest/trusted capability limits remain enforced | Old session invalid even after unlock |
| Project coding agents | Approved ProjectProfile roots/paths/test commands, existing strong-auth policy, diff verification and durable submission reconciliation | Cancel; uncertain external submissions are not blindly replayed |
| Background work while locked | No explicit background-work grant implemented in this slice | All work stopped conservatively |

## Implemented enforcement and evidence

- `CompanionController._resolve_session` and `PolicyEngine.session_validator` bind tool execution to the existing authoritative identity/session store. `ToolRegistry._invoke` rechecks immediately before handler dispatch.
- `WindowsSessionMonitor` owns a hidden notification window and registers WTS notifications only for the current session. Registration/probe failure, disconnect, logoff and lock fail closed. Unlock probes the active connection/default input desktop and never authenticates the owner.
- Lock cancels registry operations, agent/request work and approvals, clears ephemeral context and stops UI voice/TTS. Desktop generation binds fresh UI device proof to one uninterrupted session boundary. The standard `main()` starts monitoring before creating interactive sessions and closes it on exit.
- `PlaywrightWorker` carries cancellation into its queue, checks after locator readiness and before effect dispatch/save, and closes its owned context on cancellation. It never controls Windows Hello/UAC or unlocks Windows.
- `AuditLog.append` redacts identifiers as well as details; content-bearing targets remain hashed. New lifecycle events contain fixed reasons, no titles, recordings or credentials.
- `WindowsCredentialStore` offers explicit local setup/delete under `ASHER/provider/`. `ASHER_CREDENTIAL_STORE=windows` opts provider key lookup into this store. Existing environment configuration remains supported; no existing key is copied or migrated. Test runner clears the opt-in flag. This is not a model-visible tool and never changes reasoning approval.

## Reused protections, not reimplemented

`tests/test_verified_operations.py` covers outside roots, actual NTFS junctions and reparse attributes. `tests/test_playwright_browser.py` covers domain policy and checkpoint replay. `tests/test_reasoning_routing.py` covers offline-only, unauthorized tool schemas, suspicious prompts and redirect/proxy handling. `tests/test_project_supervisor.py`, `test_coding_adapters.py` and `test_durable_jobs.py` cover command/path restrictions, secrets and uncertain submission replay. These tests complement the new lock/auth/audit fixtures; they do not establish universal injection resistance.

## Limits and owner checks

Cancellation is cooperative. A native/browser call already dispatched can finish before its bounded timeout; lock cannot undo an external effect. Windows UIA foreground/secure-desktop checks remain necessary. Filesystem validation is not a kernel sandbox against a hostile concurrent same-user process replacing paths. Embedded callers that construct a controller directly must start/close the session monitor; unit fixtures intentionally do not register native monitors.

Real WTS lock/unlock and a cancellable synthetic operation were exercised with the owner present. This does not establish physical microphone/TTS interruption latency, every third-party app's behavior, or a live external-send rollback guarantee. Existing P11 UI changes were not included: their independent review was FAIL and their staged owner work was preserved. No background grants, OS unlock, authentication bypass, new cloud service or dependency upgrade was added.

## Native API references

- [WTS notification registration](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/nf-wtsapi32-wtsregistersessionnotification)
- [Session event codes](https://learn.microsoft.com/en-us/windows/win32/termserv/wm-wtssession-change)
- [Input desktop observation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-openinputdesktop)
- [Windows credential writes](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew)
