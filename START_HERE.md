# ASHER — web interface update

This update replaces the main native Home interface with a local HTML/CSS/JavaScript
interface inside the desktop app. It keeps the existing controller, voice runtime,
shared microphone mode, original anime artwork and Three.js orb. It is a tested
development release, not a production certification.

## Existing project at D:\VOICE AI (recommended)

1. Close ASHER.
2. Extract the ZIP somewhere separate, such as Downloads. Open its `ASHER` folder.
3. Double-click **INSTALL_UPDATE.cmd**. It updates `D:\VOICE AI` and creates a dated backup.
4. Open **D:\VOICE AI**.
5. If your chat model is not already configured, double-click **SETUP_BRAIN.cmd** once. Choose an installed local chat model. The script
   tests a real response before saving the model name. Restart ASHER after changing it.
6. Double-click **START_ASHER_SHARED.cmd** whenever you want to use ASHER.
7. Click **Start voice** and let speech preparation finish, then say **Hey Asher**.
   After the wake phrase, try **Open calculator**, **What time is it**,
   **Search YouTube for machine learning**, or **Turn the volume down**.

The first speech-model load (or initial download if uncached) still takes time.
It now runs in the background when the window opens. Stop/Start listening reuses
that model instead of allocating a fresh one. No measured Windows latency promise is made.

## If SETUP_BRAIN says Ollama is missing

Install Ollama from <https://ollama.com/download/windows>, then open it from Start.
Run SETUP_BRAIN.cmd again. If there are no installed models, run this in VS Code's terminal:

```powershell
ollama pull qwen2.5:3b
```

Then run SETUP_BRAIN.cmd again. This optional model download is approximately **1.9 GB**,
separate from this ZIP. Existing compatible chat models can be selected instead.
The setup does not download or replace models automatically.
Official references: [Windows setup](https://docs.ollama.com/windows),
[model size and details](https://ollama.com/library/qwen2.5:3b).

## Using VS Code

After extraction, open the extracted ASHER folder. In Terminal → New Terminal:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_update.ps1 -Target "D:\VOICE AI"
cd "D:\VOICE AI"
.\SETUP_BRAIN.cmd
.\START_ASHER_SHARED.cmd
```

The execution-policy option applies only to that installer process. Your existing
`.venv`, `.env`, app mappings, AppData state, and raw recordings are preserved.
If your original project has a different path, change `-Target` accordingly.

For a fresh extracted installation without an existing project environment:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_release.ps1
.\SETUP_BRAIN.cmd
.\START_ASHER_SHARED.cmd
```

Fresh setup requires Python 3.12 installed. Prefer your existing working GPU environment.

## What shared mode means

Anyone the microphone hears can converse and request supported app opening/closing,
public web searches, volume changes, and local-clock queries. This mode explicitly
skips VoiceGuard and does not identify anyone as the owner. Sensitive computer input,
screenshots and workstation locking still use local confirmation/device verification.
Owner-private memory and financial/account-security actions are not granted to anonymous speakers.

The launcher uses `--live`: supported actions really run. **Emergency Stop** remains active.
For enrolled-speaker authentication instead, close ASHER and run **START_ASHER_SECURE.cmd**.
Neither launcher changes your saved VoiceGuard model or its threshold.

## Appearance and orb

Home now opens to the web interface. Type and press **Enter** to send; use
**Shift+Enter** for a new line and **Ctrl+L** to focus the message box.
**Start voice** and **Emergency stop** call the same existing controller as the
native controls. Suggestions prefill a message; they do not execute it.

Click **Companion** in the sidebar for the existing **Orb / Male / Female** selector.
Click **Back to chat** to return. Settings, memory, approvals, diagnostics and activity
open their existing native management views; click **Home** to return to the web chat.
The advanced management pages have not been rebuilt in HTML in this update.

The frontend is bundled locally with its font and runs through QtWebEngine. No Node,
npm, browser server, internet font or separate frontend startup is needed.
If QtWebEngine cannot load, ASHER automatically retains the native fallback UI.
To choose that fallback explicitly in a PowerShell terminal:

```powershell
$env:ASHER_WEB_UI="0"
.\START_ASHER_SHARED.cmd
```

Remove that environment override or set it to `1` for the web interface.


The original male/female anime PNG artwork is restored, including its existing
animation. The blocky procedural figures are no longer the default. The orb appears
when a voice interaction becomes active and returns to the Home view after standby.
Esc leaves orb fullscreen; stopping listening returns to the normal workspace.

The supplied anime artwork is image-based, not a rigged 3D model. Real anime VRMs
were absent from the uploaded project. The optional VRM loader remains; instructions
are in `asher/ui/home_companion/models/README.md`. No replacement anime model is claimed.

## If something fails

- **Conversation model not connected:** run SETUP_BRAIN.cmd and read its specific error.
- **Speech preparation fails:** open VS Code at D:\VOICE AI and run
  `.\.venv\Scripts\python.exe check_asher.py --ollama`.
- **No audio:** select the correct microphone in Settings and check Windows microphone access.
- **App not found:** verify its mapping in `data/apps.json` or installation/Start Menu registration.
- **Sensitive action remains pending:** open Confirmation and approve using device credentials.
- **Need a precise diagnosis:** Diagnostics shows the selected conversation model, last planner error,
  speaker-access mode, and runtime timing measurements. Share that output.

## Current limits

This does not execute arbitrary shell instructions or claim every Windows action is supported.
Live Windows SAPI/microphone/GPU behavior must be verified on your laptop. The neural wake
model is still an unqualified baseline; transcript fallback remains. Real-time interruption
while ASHER is talking, a rigged anime asset pair, and validated WakeNet V2 are still unfinished.
The attached code tests use mocks/dry runs for Windows actions; they do not certify real hardware.
