# Use ASHER

The working project is **`D:\VOICE AI`**, branch **`main`**.

Double-click **`START_ASHER.cmd`**. This opens the live command center and starts microphone listening automatically. Say **“Hey Asher, open Calculator.”** The microphone button pauses or resumes listening. You can also type into the box below the orb and press Enter.

Try:

* `what time is it`
* `open Calculator`
* `Explain recursion in one sentence.`
* `search Google for Python documentation`

**Stop immediately:** Ctrl+Shift+Space or the square Stop button. Esc leaves fullscreen; a second Esc returns to the workspace. The keyboard/workspace button opens the normal conversation pages. Settings includes microphone/device diagnostics and the native low-resource view.

The local launcher uses the existing **shared microphone** mode: it does not identify a speaker and does not grant owner identity. Public application/media/browser capabilities use the existing shared-mode policy. Private data, sensitive changes and Windows verification still require the existing owner approval paths. Speaker biometrics are not required to try ordinary public commands.

The lighter installed `qwen2.5:3b` is selected because the 9B model timed out under the current workload. `qwen3.5:9b` remains installed; change `ASHER_OLLAMA_MODEL` in your ignored `.env` to select it. Speech recognition runs on CPU/int8 to leave GPU room for the orb and Qwen. Local speech output uses Windows SAPI.

For Gemini or Groq online reasoning, follow [ONLINE_SETUP.md](ONLINE_SETUP.md), then double-click **`START_ASHER_ONLINE.cmd`**. Online mode requires your own provider key.

If ASHER captures silence, check Windows Sound settings for the Microphone Array. During the 2026-11-14 repair, Windows reported the microphone muted with input volume at 24%. It was unmuted and raised to 70%. Device diagnostics now show the Windows input mute and volume state.

For WhatsApp, say `Hey Asher, send hello to CONTACT NAME`, using a configured contact. Shared-microphone requests for private tools first show the heard request in the local approval panel. Review it there. Sending then requires the exact recipient-and-message preview to be approved. Live sending is enabled in this machine's private `.env`. An actual message still needs an owner-selected recipient and body for the live acceptance test.

`Open this project in Visual Studio Code` uses a project-specific action and window verification. The installed standalone Antigravity app requires its project picker. If ASHER cannot observe the selected project, it reports the remaining manual step. In Antigravity, choose New Project, Add Folder, select `D:\VOICE AI`, then Create.

Old phase folders were moved into `.git/asher-recovery/worktrees/` so D: contains one visible project folder. Their uncommitted work and local files remain recoverable. The original root's uncommitted files were saved to Git stash with message `asher-consolidation-owner-work-20261113`; its exact ID is in `.git/asher-recovery/20261113/root-stash.txt`. Do not apply that old stash over the current working files unless deliberately recovering a particular file.

No environment was wiped. The existing `.venv`, private `.env`, profile database, model installations, memory, credentials and old branch history were preserved. Historical audits describe their recorded commits; they are not launch instructions for this recovered version.
