# P04 Independent Review — Semantic Windows UI Automation

**Reviewer:** Antigravity  
**Audit Date:** 2026-11-05 (Asia/Calcutta)  
**Target:** P04 implementation on branch `feature/p04-semantic-uia` (Worktree: `D:\VOICE AI-P04`)  
**Mode:** Independent read-only audit; verification of UIA process isolation, control targeting, elevation leakage, desktop boundaries, and test gates.

---

## 1. Executive Summary & Verdict

### **Verdict: PASS WITH RISKS**
*(P04 UIA Architecture, Process/Worker Isolation & Security Guards: **ACCEPTED**; Physical OS DPI Scaling & Live Biometric Integration: **OPEN / NOT RUN ON WINDOWS**)*

The P04 implementation successfully satisfies the core requirements for safe, deterministic Windows UI Automation specified in `ASHER_PRD.md` §5.3 (`REQ-OP-03`), §11 (P04), and acceptance scenario `AC-06`:
1. **Architectural Isolation & COM Thread Affinity:**
   - Spawns an isolated helper process (`asher.tools.uia_worker`) per UIA request with a strict 6.0s timeout and 15.0s registry budget.
   - If COM calls hang or a target window stalls, `WorkerClient` forcefully terminates only the owned worker helper (`process.kill()`), leaving the target application and Asher's main process unharmed.
   - This prevents COM MTA/STA threading model conflicts from contaminating Asher's Qt event loop and thread pools.
2. **Elevation, Desktop & Security Hardening:**
   - `NativeUIA.desktop_guard` verifies through `OpenInputDesktop` and `GetUserObjectInformationW` that the target and caller belong to the interactive `Default` desktop. Attempts to interact with secure desktops (UAC prompts, lock screens, `consent.exe`, `credentialuibroker.exe`) raise `UIAError('secure_desktop')`.
   - `NativeUIA._process_identity` inspects process tokens for `TokenElevation`, `TokenUIAccess`, and `TokenIntegrityLevel`. Elevated targets (>Medium integrity `0x2000`) and cross-session processes are rejected with `elevated_target` / `inaccessible_target`.
   - Asher verifies its own process integrity (`self._process_identity(os.getpid())`), failing closed if Asher itself is accidentally launched as administrator.
   - Tree traversal explicitly prunes password subtrees (`CurrentIsPassword`), preventing secret extraction from UIA trees.
3. **Targeting Precision & Zero Coordinate Guessing:**
   - Targets are constrained to an owner-configured JSON profile (`UIAProfile`) specifying absolute executable path, exact window title, and an allowlist of 1–32 `automation_ids`.
   - Window resolution checks `HWND`, `PID`, and `GetProcessTimes` creation timestamps (`created`), rejecting PID reuse or window replacement (`stale_target`).
   - Control mutation uses `pattern.Toggle()` directly. Zero mouse clicks, zero screen coordinates, and zero keyboard text injection are used. Schema validation rejects any injected coordinates.
4. **Native Verification & Truthful Outcomes:**
   - `uia.set_checked` returns `dispatched_unverified`; outcome is upgraded to `VERIFIED` only after a second independent worker observes the requested state on the exact same runtime ID and process.
   - A disposable native WPF application demo (`scripts/p04_uia_demo.ps1`) verified checkbox state toggling (0→1 and 1→0) across window movement and layout rescaling, with automatic refusal of duplicate or disabled controls.
5. **Full Regression Suite Clean:**
   - `run_tests.ps1` completed with **523 of 523 unit and integration tests passing in 54.341s (exit code 0)** plus 16/16 offline voice smoke tests.

The "WITH RISKS" qualification is required because live Windows OS display scaling changes (100%, 150%, 200%) and multi-monitor transitions remain unrun on hardware, the UIA implementation is strictly scoped to CheckBox Toggle (buttons and text inputs raise unsupported), and previous phase gates (physical voice acoustic trials, Hello file mutation) remain open.

---

## 2. Checkpoint & Worktree Verification

| Attribute | Expected | Observed | Status |
| :--- | :--- | :--- | :---: |
| Branch | `feature/p04-semantic-uia` | `feature/p04-semantic-uia` | **PASS** |
| Baseline Commit | `0d2bd68` | `0d2bd68030f339fdc197e69c57847fdc8ff8c992` | **PASS** |
| Worktree Location | `D:\VOICE AI-P04` | `D:\VOICE AI-P04` (linked git worktree) | **PASS** |
| Owner Work Preservation | `ASHER_PRD.md` preserved intact | `ASHER_PRD.md` present, unmodified | **PASS** |
| Git Diff Hygiene | `git diff --check` exits 0 | Clean diff, no trailing whitespace or CRLF warnings | **PASS** |
| Scope Discipline | No unapproved refactors | Changes restricted to UIA engine, native backend, worker process, catalog registration, tests, and demo script | **PASS** |

### Modified Files Audit:
- **UIA Core & Protocol:** `asher/tools/uia.py` (`UIAProfile`, `load_profiles`, `UIAEngine`, `WorkerClient`, `UIATools`)
- **Native Windows Backend:** `asher/tools/uia_native.py` (`NativeUIA`, desktop guard, process token elevation check, password subtree pruning, tree limits, `pattern.Toggle()`)
- **Worker Subprocess:** `asher/tools/uia_worker.py` (isolated JSON worker entry point)
- **Catalog Registration:** `asher/tools/catalog.py` (registers `UIATools` with protected profile configuration path)
- **Tests & Scripts:** `tests/test_semantic_uia.py` (31 deterministic tests), `scripts/p04_uia_demo.ps1` (WPF demo app), `scripts/p04_live_check.py` (native backend runner), `docs/UIA_P04.md`, `docs/roadmap/handoffs/P04.md`, `docs/RELEASE_NOTES.md`

---

## 3. Primary Focus Verification

### 3.1 Wrong-Window Execution
- **Strict Title & Process Image:** Window matching requires exact match of `profile.title` and normalized absolute executable path (`os.path.realpath`).
- **Ambiguity Gate:** If more than one window matches the profile, `len(windows) != 1` raises `UIAError('ambiguous_target')`.
- **PID Lifetime Binding:** `NativeUIA._process_identity` records process creation time (`created = (dwHighDateTime << 32) | dwLowDateTime`). If the target process exits and another process reuses the PID, `stale_target` is raised.
- **Verification:** **PASSED.** Verified in `test_ambiguous_windows_rejected` and `test_pid_reuse_or_window_replacement_is_unverified`.

### 3.2 Elevation Leakage & Desktop Isolation
- **Process Token Integrity:** `_process_identity` queries `TokenElevation` (class 20), `TokenUIAccess` (class 26), and `TokenIntegrityLevel` (class 25). If elevated, UIAccess is true, or integrity level > `0x2000`, execution raises `elevated_target`.
- **Session Isolation:** `ProcessIdToSessionId` ensures target process is in the same session as Asher.
- **Asher Self-Check:** `windows()` executes `self._process_identity(os.getpid())`, ensuring Asher fails closed if Asher itself is running with elevated privileges.
- **Desktop Guard:** `desktop_guard` verifies `OpenInputDesktop` is named `'default'`. In our testing, running within an isolated agent desktop (`exebox-...`) correctly raised `secure_desktop`.
- **Password Exclusion:** Elements with `element._element.CurrentIsPassword == True` have their entire subtree pruned before names or values can be inspected.
- **Verification:** **PASSED.** Verified in `test_secure_desktop_and_elevation_are_blocked` and `test_native_tree_prunes_password_subtree_before_reading_name`.

### 3.3 Unbounded Waits & Worker Timeouts
- **Worker Deadline:** `WorkerClient` enforces `self.timeout = 6.0` seconds. In the event of a hung COM call in the target, `process.kill()` terminates only the helper worker.
- **Readiness Wait:** `UIAEngine` waits up to 1.0 second (`ready_seconds = 1.0`) for controls to report `enabled` and `visible`, polling cancellation every 50 ms.
- **Tree Caps:** Node traversal is capped at 256 nodes and 12 levels; exceeding this raises `tree_limit`.
- **Verification:** **PASSED.** Verified in `test_worker_timeout_kills_only_owned_helper` and `test_ready_wait_reobserves_disabled_control_before_dispatch`.

### 3.4 Coordinate Guesses & Fallback Policy
- **Semantic Toggle Only:** `NativeUIA.toggle` calls `item.iface_toggle.Toggle()`.
- **Zero Coordinates:** No mouse move, click, or coordinate guessing exists.
- **Schema Strictness:** Supplying screen coordinates (`x`, `y`) fails JSON schema validation with `invalid_arguments`.
- **No Coordinate Fallback:** UIA tools do not call `pyautogui` or fallback to blind clicks.
- **Verification:** **PASSED.** Verified in `test_no_coordinate_or_keyboard_fallback_schema`.

### 3.5 False Positives & Independent Verification
- **Separation of Dispatch & Outcome:** `run('toggle')` returns status `'dispatched_unverified'`.
- **Independent Verification:** The registered verifier spawns an independent worker with request `'observe'`, checking that the exact same runtime ID matches the expected checked state.
- **Acknowledgement without State Change:** If the dispatch succeeds but the state does not change, the verifier grades the result as `PARTIAL` (`DISPATCHED_UNVERIFIED`).
- **Verification:** **PASSED.** Verified in `test_dispatch_ack_without_state_change_remains_unverified`.

### 3.6 COM Thread Affinity
- **Subprocess Isolation:** UI Automation calls run entirely in `asher.tools.uia_worker` subprocesses.
- **No COM Contamination:** No pywinauto or comtypes modules are imported into the main Asher process or GUI threads, completely eliminating COM STA/MTA apartment threading issues.
- **Verification:** **PASSED.**

---

## 4. Test Suite Execution & Negative Paths

### 4.1 Regression & Integration Suites
Executed `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_tests.ps1` in `D:\VOICE AI-P04`:
- **Syntax / Import Checks:** `compileall` passed without warnings.
- **Unittest Discovery Suite:** **523 tests run in 54.341s — ALL 523 PASSED (0 failures, 0 errors, exit 0)**.
- **Deterministic Voice Accuracy Smoke:** All 16 offline contact/command normalization cases passed.
- **Focused Suite:** 31/31 tests in [`tests/test_semantic_uia.py`](file:///D:/VOICE%20AI-P04/tests/test_semantic_uia.py) passed.

### 4.2 Independent Negative Path Verification
Independent negative and blocked path tests were conducted directly against `D:\VOICE AI-P04`:
1. *Unpermitted Target Profile:* Attempting to target an unconfigured application returned `target_not_permitted`.
2. *Unpermitted Automation ID:* Calling a control ID outside the profile's allowed list returned `target_not_permitted`.
3. *Invalid Selector:* Omitting both `automation_id` and `name` returned `invalid_selector`.
4. *Secure Desktop Rejection:* When input desktop is not `default`, `desktop_guard` raised `secure_desktop`.

---

## 5. Detailed Findings & Action Items

### **Blocker:** None
### **High:** None

### **Medium Findings**

#### **Finding 1 — Physical OS Display Scaling (DPI) Hardware Tests Unrun**
- **File / Symbol:** `docs/UIA_P04.md:111`, `ASHER_PRD.md` §11 (P04)
- **Observed Defect:** `AC-06` requires UIA control interaction across altered window placement / DPI. The native demo executed a WPF layout scale transform (`1.5x`), but real Windows OS display scaling changes (100%, 150%, 200% via Windows Settings) and multi-monitor DPI transitions were not run on physical hardware.
- **Remediation for Owner:** Follow the instructions in `docs/UIA_P04.md` to set Windows display scaling to 150% and 200% and run `python scripts/p04_live_check.py --run` to record live physical DPI passes.

#### **Finding 2 — Narrow Control Support (CheckBox Toggle Only)**
- **File / Symbol:** `asher/tools/uia.py:109`
- **Observed Defect:** The P04 UIA adapter strictly supports `CheckBox` elements with the `Toggle` pattern (`item.iface_toggle`). Other common controls (`Button` / `InvokePattern`, `TextBox` / `ValuePattern`, `ComboBox`, `RadioButton`, `DataGrid`) are not implemented and raise `unsupported`.
- **Expected Behavior:** Scoped intentionally for P04 to establish safe architectural boundaries; broader control patterns are scheduled for subsequent iterations.

#### **Finding 3 — UI Process Lifetime after Alt+F4 Close (Inherited from P01–P03)**
- **File / Symbol:** `asher/ui/app.py:47`, `asher/ui/window.py:closeEvent`
- **Observed Defect:** Closing the desktop window via `Alt+F4` leaves background Python runtime threads unjoined.
- **Remediation for Implementer:** Add clean `QThreadPool.globalInstance().waitForDone(100)` and `QApplication.closeAllWindows()` on window close.

### **Low Findings**

#### **Finding 4 — Non-Atomic Foreground Dispatch**
- **File / Symbol:** `asher/tools/uia_native.py:168` (`toggle`)
- **Observed Defect:** While `NativeUIA.toggle` checks `foreground_window() == window['handle']` immediately before invoking `pattern.Toggle()`, the check and COM call are not an atomic OS transaction. If another window steals focus during that microsecond window, the toggle may execute in the background.
- **Mitigation:** The postcondition observer will detect the discrepancy and grade the outcome as `PARTIAL` rather than `CONFIRMED`.

#### **Finding 5 — Packaged Frozen Worker Not Implemented**
- **File / Symbol:** `asher/tools/uia.py:133`
- **Observed Defect:** `WorkerClient` raises `UIAError('unsupported')` if `sys.frozen` is True. In a packaged installer build, a dedicated frozen entry point will be required for the worker subprocess.

---

## 6. Recommendations for Next Phase (P05)

1. **Merge P04 to Baseline:** Branch `feature/p04-semantic-uia` establishes an exemplary security architecture for UI Automation with complete process and COM isolation.
2. **Proceed to Phase P05 (Playwright Browser Workflows, Login/CAPTCHA Handoff):**
   - Implement isolated browser automation workflows under Playwright.
   - Maintain the strict separation of intent dispatch from independent outcome verification established across P01–P04.
