# Bounded semantic Windows UIA

P04 adds `uia.windows`, `uia.inspect` and `uia.set_checked` to the existing registry.
They require the existing `computer_control` capability and SENSITIVE/device-auth
policy. Nothing is enabled for arbitrary applications by default. No Windows
security settings or dependency versions are changed.

## Owner configuration

An owner-maintained JSON file defines exact, reviewed targets. Set
`ASHER_UIA_PROFILES` to its path before starting ASHER. The file is loaded once;
restart after a reviewed change. Invalid configuration fails closed for UIA.
The configured path is protected from ASHER file mutation tools. Keep this file
and target executables in owner-controlled locations; this is not a sandbox
against another local process that can edit those files.

Example shape (replace with a real, reviewed application; this is not an installed target):

```json
[
  {
    "key": "reviewed-settings",
    "executable": "C:\\OwnerApps\\Example\\Example.exe",
    "title": "Example - Local Preferences",
    "automation_ids": ["showStatus"]
  }
]
```

Exact title and full executable path are mandatory. No fuzzy title/executable
matching, title regular expressions, wildcard profiles or automatic permission
discovery. Inspection returns only configured CheckBox controls, their names,
automation IDs, runtime IDs, readiness and toggle states. Password subtrees,
text/edit values and unconfigured controls are excluded.

Typed tool arguments:

```json
{"target":"reviewed-settings"}
```

Use that with `uia.windows` or `uia.inspect`. For `uia.set_checked`:

```json
{"target":"reviewed-settings","automation_id":"showStatus","role":"CheckBox","checked":true}
```

An exact `name` can replace the automation ID selector, but the resolved control
must still have a configured automation ID. If both selectors are supplied, both
must match. Role is required. The original plan/controller supplies request IDs,
cancellation and exact one-time confirmation. These JSON examples grant no approval.
Complete any Windows Hello prompt yourself. After approval, bring the reviewed
target to the foreground; if it is not foreground at dispatch, ASHER refuses the
action. It does not force foreground or retry automatically.

## Contract and limitations

- Resolve one exact title/process window, reject missing/ambiguous targets, then
  resolve one permitted checkbox by automation ID/name/role.
- Wait up to one second for enabled/visible state, bounded by the worker deadline.
- Bind HWND, PID, process creation time and control runtime ID. Re-resolve the
  control, then recheck identity, foreground, desktop and privilege immediately
  before one UIA Toggle call. Already-satisfied state sends no toggle.
- A separate worker observes the same control state. Only that observation can
  produce VERIFIED. `observed_change` means the requested checkbox state changed;
  it does not establish an application/business effect beyond that state.
- Snapshot reads require two matching independent observations. Changed snapshots
  or unobserved effects are DISPATCHED_UNVERIFIED. A possible action timeout/COM
  failure is PAUSED with no automatic retry. Reconcile by inspection first.
- Each worker is limited to six seconds; registry operations to fifteen seconds.
  Cancellation is polled every 50 ms while waiting for the worker. Only owned UIA
  helpers may be killed; target applications are never terminated. A command
  already delivered to a target cannot be undone by killing the helper.
- Tree traversal is capped at 256 nodes and 12 levels. Huge/hung providers fail
  closed. No values, screenshots, credentials or broad desktop trees are stored.
- Non-default/inaccessible desktops, elevated/UIAccess processes, another session,
  and known credential/logon processes are refused. ASHER itself must also run
  unelevated. No UIAccess manifest or authentication workaround is introduced.
- Only same-process checkbox Toggle is supported. Buttons/Invoke, edit/Value,
  cross-process hosted trees, grids, tri-state checkboxes, general settings and
  arbitrary workflows are future reviewed slices.
- There is **no UIA coordinate or keyboard fallback**. Existing independently
  approved `computer.keypress`/`computer.click` tools remain separate P03 interfaces;
  they are not called by UIA and still cannot verify a dispatched effect.
- Foreground/identity checks and a COM action are not one atomic OS transaction.
  This design is not proof against a hostile provider or concurrent local UI
  replacement. Profiles must name trusted applications and limited controls.
- Missing optional dependencies, non-Windows and frozen packaged execution return
  unsupported. A dedicated packaged worker entry point is not implemented here.

## Repeatable native demo

```powershell
Set-Location -LiteralPath 'D:\VOICE AI-P04'
.\.venv\Scripts\python.exe -B scripts\p04_live_check.py --run
```

This explicit **native backend test** creates unique disposable WPF windows and
allows only the new process/title. It does not mint Windows Hello approvals, use
the production controller, modify local profiles or register a weaker tool.
The production registry/security path is exercised separately by deterministic
fixtures; this demo is not proof of real device authentication.

It observes checked/unchecked state across window movement and control renaming,
repeats at 1.5x WPF layout scale, and expects rejection for duplicate/disabled
controls. The window changes its own position. The harness records Win32 bounds
before/after; it never clicks screen coordinates. It closes only its owned window
through WM_CLOSE; the application also self-closes at 60 seconds. Reports are
local under `logs/p04/live-*/report.json`. No screenshots are retained.

For manual OS DPI coverage, set Windows display scaling yourself to each desired
supported value (100%, 150%, 200%), rerun the command, and retain separate reports.
The built-in 1.5x WPF transform is **not** an OS DPI test. Restore your preferred
setting afterwards. Multi-monitor/DPI transitions remain owner-run checks.

Do not try to inspect or automate a Windows Hello/UAC/lock-screen dialog. Live
secure-desktop and elevated-target denial tests require a separately supervised
test and were NOT RUN ON WINDOWS for this phase; deterministic refusals pass.

API references: [Microsoft UIA security boundaries](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-securityoverview)
and [pywinauto Toggle patterns](https://pywinauto.readthedocs.io/en/latest/code/pywinauto.controls.uia_controls.html).
The implementation uses the repository's installed pywinauto 0.6.9/comtypes 1.4.16.
