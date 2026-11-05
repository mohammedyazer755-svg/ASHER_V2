# P03 Independent Review — Verified Everyday Computer Operations

**Reviewer:** Antigravity  
**Audit Date:** 2026-11-05 (Asia/Calcutta)  
**Target:** P03 implementation on branch `feature/p03-verified-operations` (Worktree: `D:\VOICE AI-P03`)  
**Mode:** Independent read-only audit; verification of file boundaries, NTFS junctions, overwrite prevention, unsaved window state, focus verification, and test gates.

---

## 1. Executive Summary & Verdict

### **Verdict: PASS WITH RISKS**
*(P03 Tool Architecture, File Hardening & Verification Contracts: **ACCEPTED**; Physical Windows Hello File Approval & Calculator Focus: **PARTIAL / NOT FULLY VERIFIED LIVE**)*

The P03 implementation successfully establishes robust, independently verified Windows desktop and filesystem operations as required by `ASHER_PRD.md` §5.1, §5.3 (`REQ-OP-01` through `REQ-OP-04`), and §11:
1. **Filesystem Defense-in-Depth:**
   - Path resolution (`FileTools._resolve`) strictly validates root containment, rejects alternate data streams (`:`), Windows device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `COM¹-³`, `LPT1-9`, etc.), trailing dots/spaces, UNC/device namespaces (`\\`, `//`), hard-linked files (`st_nlink > 1`), and inspects every ancestor for reparse attributes (`0x400`) and symlinks.
   - Tested against actual NTFS junctions created via `cmd.exe /c mklink /J`: junctions are rejected with `PermissionError` and outside target sentinels remain untouched.
   - **Zero Overwrites:** `files.write_text` uses exclusive creation (`"x"` mode), `files.copy` uses exclusive binary creation (`"xb"` mode), and `files.move` uses non-overwriting rename. Existing files cannot be silently replaced.
2. **Window Targeting & Unsaved Document Safety:**
   - Window control (`app.focus`, `app.close`) requires a unique process image match (`_expected_images`), properly enumerating UWP child processes inside `ApplicationFrameHost.exe`.
   - `app.close` issues a graceful `WM_CLOSE` and waits up to 8 seconds for window disappearance. It **never force-terminates or kills processes**. If an unsaved document prompt ("Save changes?") keeps the window visible, `verify_closed` returns `EvidenceGrade.NOT_OBSERVED` and the outcome is truthfully graded as `DISPATCHED_UNVERIFIED` without data loss (`AC-02`).
3. **Core Audio & Windows Inspection:**
   - `system.audio_state` performs read-only inspection of master volume and mute state, independently verified against Core Audio endpoints (`AC-03`).
   - `app.windows` reads visible window handles without retaining window titles in evidence.
4. **Live Windows Evidence:**
   - Ran `scripts/p03_live_check.py` with real OS APIs: 9 out of 10 native operations were verified with confirmed evidence (`app.windows`, `system.audio_state`, `system.set_volume`, Calculator open/close, Notepad open/focus/close).
   - Calculator focus was truthfully reported as `DISPATCHED_UNVERIFIED` due to Windows OS foreground activation restrictions, demonstrating that unverified actions are never falsely marked confirmed.
5. **Full Test Suite Clean:**
   - `run_tests.ps1` completed with **492 of 492 unit and integration tests passing in 51.98s (exit code 0)** plus 16/16 offline voice smoke tests.

The "WITH RISKS" qualification is required because live biometric file mutation under Windows Hello timed out (exceeded 90s confirmation TTL during user prompt), Calculator foreground focus was unobserved live, and the inherited P01/P02 physical acoustic and process shutdown gates remain open.

---

## 2. Checkpoint & Worktree Verification

| Attribute | Expected | Observed | Status |
| :--- | :--- | :--- | :---: |
| Branch | `feature/p03-verified-operations` | `feature/p03-verified-operations` | **PASS** |
| Baseline Commit | `0d2bd68` | `0d2bd68030f339fdc197e69c57847fdc8ff8c992` | **PASS** |
| Worktree Location | `D:\VOICE AI-P03` | `D:\VOICE AI-P03` (linked git worktree) | **PASS** |
| Owner Work Preservation | `ASHER_PRD.md` preserved intact | `ASHER_PRD.md` present, unmodified | **PASS** |
| Git Diff Hygiene | `git diff --check` exits 0 | Clean diff, no trailing whitespace or CRLF warnings | **PASS** |
| Scope Discipline | No unapproved refactors | Changes restricted to file tools, window tools, system audio reads, deterministic routes, tests, and dependencies | **PASS** |

### Modified Files Audit:
- **Filesystem Tools:** `asher/tools/files.py` (exclusive creation, junction/reparse attribute checks, copy/move/mkdir handlers and verifiers, 64 MiB transfer limit, cross-volume move protection)
- **Window Management:** `asher/tools/windows.py` (`process_image`, `child_process_ids` for UWP, `focus_window`, graceful `WM_CLOSE`, `_one_window` resolution, `verify_focus`, `verify_closed`)
- **System Tools:** `asher/tools/system.py` (`system.audio_state` read and verification)
- **Computer Tools:** `asher/tools/computer.py` (`computer.ocr` policy elevated to `SENSITIVE` with `_resolve` path checks; click/keypress return `dispatched_unverified`)
- **Catalog & Planner:** `asher/tools/catalog.py` (passes allowed roots to `ComputerTools`), `asher/brain/deterministic.py` (routes for focus, windows, and audio state)
- **Dependencies:** `requirements-optional.txt` (pinned `winrt-Windows.Foundation==3.2.1` for WinRT async projection)
- **Tests & Scripts:** `tests/test_verified_operations.py` (27 deterministic & NTFS junction tests), `scripts/p03_live_check.py` (real OS live runner), `docs/RELEASE_NOTES.md`, `docs/roadmap/handoffs/P03.md`

---

## 3. Primary Focus Verification

### 3.1 Path Traversal, Reparse Points & NTFS Junctions
- **Traversal & Windows Namespaces:** Tested 11 adversarial path patterns against `FileTools._resolve`:
  - `../escape.txt` (rejected: outside configured allow-list)
  - `file.txt:stream` (rejected: alternate data stream `:`)
  - `trailing.` and `trailing ` (rejected: NTFS trailing character normalization)
  - `CON.txt`, `NUL`, `COM1.txt`, `COM¹.txt` (rejected: reserved Windows device names)
  - `\\?\C:\Windows` and `\\server\share` (rejected: device/network namespaces)
- **Live NTFS Junction Test:** Executed `cmd.exe /c mklink /J` to an external directory. `_resolve` detected `FILE_ATTRIBUTE_REPARSE_POINT` (`0x400`) on lstat and raised `PermissionError`. The target file outside the root was completely untouched.
- **Verification:** **PASSED.**

### 3.2 Overwrite Protection & Exclusive Creation
- **`files.write_text`:** Uses `open(path, "x")`. If the file exists, it returns `overwrite_refused` immediately without modifying the file.
- **`files.copy`:** Uses `open(destination, "xb")`. Fails if destination exists; bounds transfer size to 64 MiB; checks cancellation between 64 KiB chunks.
- **`files.move`:** Checks same-volume device ID (`st_dev`). On Windows, invokes `source.rename(destination)` which fails atomically if destination exists; on POSIX, uses link+unlink. Cross-volume moves are refused with `cross_volume_move_refused`.
- **Verification:** **PASSED.** Verified in both unit tests and independent script execution.

### 3.3 Unsaved Documents & Graceful Window Close
- **No Force Kill:** `app.close` uses `PostMessageW(handle, WM_CLOSE, 0, 0)` only.
- **Unsaved Document Test:** If an app window remains open after 8 seconds (e.g. Notepad holding unsaved text), `close_app` reports that the window remains due to a pending owner decision or save dialog.
- **Outcome Truthfulness:** `verify_closed` checks if the handle is absent from `visible_windows()`. Since the handle remains visible, it returns `EvidenceGrade.NOT_OBSERVED` and `ActionOutcome.DISPATCHED_UNVERIFIED`.
- **Verification:** **PASSED.**

### 3.4 Focus Targeting & Windows UIA Constraints
- **Process & UWP Child Matching:** `_one_window` matches the window against the application's executable image name. For UWP apps hosted in `ApplicationFrameHost.exe` (such as Calculator), it inspects `EnumChildWindows` to find the true child process PID (`CalculatorApp.exe`).
- **Foreground Verification:** `app.focus` uses `SetForegroundWindow` and checks `GetForegroundWindow() == handle`.
- **Live Behavior:** In `logs/p03/live-7e3ebe2253/live-report.json`, Notepad focus was confirmed. Calculator focus was rejected by Windows foreground lock policies and was truthfully audited as `dispatched_unverified` with `grade: not_observed`.
- **Verification:** **PASSED.**

### 3.5 Permissions & Biometric Authentication Boundaries
- **Policy Scoping:**
  - `files.*` (write, delete, mkdir, copy, move) and `computer.ocr` are assigned `RiskLevel.SENSITIVE`.
  - When invoked, they require `AuthMethod.DEVICE_CREDENTIAL` (Windows Hello).
  - Attempting to approve file mutations with `AuthMethod.VOICE` raises `PermissionError` and halts execution.
- **Verification:** **PASSED.** Verified in `test_mutations_wait_for_device_auth_and_voice_cannot_approve`.

---

## 4. Test Suite Execution & Independent Negative Paths

### 4.1 Regression & Integration Suites
Executed `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` in `D:\VOICE AI-P03`:
- **Syntax / Import Checks:** `compileall` passed without warnings or errors.
- **Unittest Discovery Suite:** **492 tests run in 51.980s — ALL 492 PASSED (0 failures, 0 errors, exit 0)**.
- **Deterministic Voice Accuracy Smoke:** All 16 offline contact/command normalization cases passed.
- **Focused Suite:** 27/27 tests in [`tests/test_verified_operations.py`](file:///D:/VOICE%20AI-P03/tests/test_verified_operations.py) passed.

---

## 5. Detailed Findings & Action Items

### **Blocker:** None
### **High:** None

### **Medium Findings**

#### **Finding 1 — Live Windows Hello End-to-End File Mutation Incomplete**
- **File / Symbol:** `scripts/p03_live_check.py:43`, `docs/roadmap/handoffs/P03.md:133`
- **Observed Defect:** While the WinRT Windows Hello projection was repaired with `winrt-Windows.Foundation==3.2.1` and reported `AVAILABLE`, real biometric confirmation attempts in live testing timed out (waiting 152s and 218s against the 90s TTL). Consequently, live file operations (`files.mkdir`, `files.write_text`, `files.copy`, `files.move`) under real Windows Hello were paused and remain unverified on live hardware.
- **Remediation for Owner:** Run `python scripts/p03_live_check.py --run --with-files --files-only` and complete the biometric prompt within 90 seconds to record a live verified file pass.

#### **Finding 2 — OS Foreground Lock Restrictions for UWP Apps (Calculator Focus)**
- **File / Symbol:** `asher/tools/windows.py:293` (`focus_window`)
- **Observed Defect:** In live execution, `app.focus` for Calculator returned `accepted = True` from `SetForegroundWindow`, but `GetForegroundWindow()` did not match the handle because Windows restricted foreground activation. The tool truthfully returned `DISPATCHED_UNVERIFIED`.
- **Remediation for Implementer:** In Phase P04 (UI Automation), attach thread input or inspect UIA focus states to handle Windows 11 foreground lock timeouts gracefully.

#### **Finding 3 — UI Process Lifetime after Alt+F4 Close (Inherited from P01/P02)**
- **File / Symbol:** `asher/ui/app.py:47`, `asher/ui/window.py:closeEvent`
- **Observed Defect:** Closing the desktop window via `Alt+F4` leaves background Python runtime threads unjoined.
- **Remediation for Implementer:** Add clean `QThreadPool.globalInstance().waitForDone(100)` and `QApplication.closeAllWindows()` on window close.

### **Low Findings**

#### **Finding 4 — Non-Atomic Cross-Process Directory Race Window**
- **File / Symbol:** `asher/tools/files.py:80` (`_resolve`)
- **Observed Defect:** `_resolve` inspects path components and parent attributes before `open()`. A concurrent process on a shared multi-user filesystem could theoretically swap parent directories after validation (TOCTOU).
- **Mitigation:** Asher mitigates this at open time by using exclusive `"x"` / `"xb"` flags and restricting operations to single device roots. Callers should avoid using writable multi-user shared folders as allowed roots.

#### **Finding 5 — Bounded Copy/Move File Size Limit (64 MiB)**
- **File / Symbol:** `asher/tools/files.py:246`
- **Observed Defect:** File copy and move reject files larger than 64 MiB and refuse cross-volume operations.
- **Expected Behavior:** Safe and intentional for P03 everyday operations; prevents out-of-memory or unbounded disk thrashing.

---

## 6. Recommendations for Next Phase (P04)

1. **Merge P03 to Baseline:** The branch `feature/p03-verified-operations` provides an exceptionally secure foundation for Windows desktop control and file safety.
2. **Proceed to Phase P04 (Semantic Windows UI Automation):**
   - Leverage the UWP child process matching and verified handle targeting established in P03 to build the UI Automation (UIA) tree inspection and control adapters.
   - Address the foreground lock limitations observed during Calculator focus using UIA element patterns.
