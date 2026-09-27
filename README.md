<div align="center">

# 🌌 ASHER V2
### **Autonomous Speech and Human Engagement Resource**
*A local-first, voice-driven AI companion and deterministic desktop agent for Windows 11.*

[![Python 3.12](https://img.shields.io/badge/Python-3.12%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078D4.svg?style=for-the-badge&logo=windows11&logoColor=white)](https://microsoft.com/windows)
[![UI](https://img.shields.io/badge/UI-PySide6%20%7C%20Three.js%20WebGL-00D2FF.svg?style=for-the-badge&logo=three.js&logoColor=white)](https://threejs.org/)
[![Local AI](https://img.shields.io/badge/Local%20LLM-Ollama%20%7C%20Qwen%203.5-FF6B6B.svg?style=for-the-badge)](https://ollama.ai/)
[![Voice](https://img.shields.io/badge/STT-Faster--Whisper-00E5FF.svg?style=for-the-badge)](https://github.com/SYSTRAN/faster-whisper)
[![Tests](https://img.shields.io/badge/Tests-333%2F333%20Passed%20(100%25)-00C853.svg?style=for-the-badge)](run_tests.ps1)

<br/>

<p align="center">
  <img src="docs/assets/asher-demo-preview.gif" width="95%" alt="ASHER Live Voice & Companion Demo">
</p>

<p align="center">
  ▶ <b><a href="https://github.com/mohammedyazer755-svg/ASHER_V2/raw/main/docs/assets/asher-demo.mp4">Watch Full Quality Demo Video (MP4)</a></b>
</p>

---

</div>

## 📌 Executive Summary

**ASHER** is an evolving, local-first desktop AI companion for Windows 11 that seamlessly bridges natural spoken conversation, user-controlled persistent memory, and deterministic, permission-controlled computer actions. 

Rather than acting merely as a conversational text chatbot or an unconstrained shell executor, ASHER operates as a dependable personal computer assistant. It gives you the convenience of talking to your computer naturally while keeping every sensitive operation explicit, auditable, and firmly within your control.

> **Key Philosophy:** Useful before theatrical &bull; Local by default &bull; Bounded execution &bull; Explicit authority &bull; Transparent outcomes.

---

## 📸 Visual Showcase & UI Modes

<div align="center">
<table>
  <tr>
    <td width="50%" align="center">
      <b>🌌 Cinematic WebGL 3D Companion Orb</b><br/>
      <sub>Real-time Three.js audio reactivity, bloom shaders, and gesture responsiveness</sub><br/><br/>
      <img src="docs/assets/asher-companion.png" width="100%" alt="Companion Orb Mode"/>
    </td>
    <td width="50%" align="center">
      <b>🖥️ Modern Glassmorphism Workspace</b><br/>
      <sub>Full-featured control center with real-time stats, tool diagnostics & session health</sub><br/><br/>
      <img src="docs/assets/web-home.png" width="100%" alt="Workspace View"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>💬 Web Chat Interaction Surface</b><br/>
      <sub>Integrated local chat canvas with Geist typography, tool output previews, and history</sub><br/><br/>
      <img src="docs/assets/clean-chat.png" width="100%" alt="Clean Chat Surface"/>
    </td>
    <td width="50%" align="center">
      <b>🎨 Studio Character Presentations</b><br/>
      <sub>Dual male/female anime aesthetic options alongside the electric-blue orb renderer</sub><br/><br/>
      <img src="docs/assets/studio-anime.png" width="100%" alt="Studio Anime Mode"/>
    </td>
  </tr>
</table>
</div>

---

## ⚡ Key Highlights & Core Capabilities

### 🎙️ 1. Complete Local Voice Pipeline
- **Wake Word Detection:** High-speed `"Hey Asher"` detection with word-boundary validation and turn isolation.
- **Voice-Activity Detection (VAD):** Ambient noise gating and dynamic speech capture without clipping.
- **Local Speech-to-Text:** Sub-second on-device transcription via **Faster-Whisper** (supports CUDA GPU acceleration and CPU fallback).
- **Natural Text-to-Speech:** Low-latency local speech synthesis with customizable voice profiles.

### 🧠 2. Hybrid Brain & Structured Planning
- **Deterministic Fast-Path:** Instant zero-latency execution for common desktop commands (clock, apps, volume, searches, memory).
- **Local LLM Engine:** Pluggable local LLM orchestration via **Ollama (Qwen 3.5)** for complex reasoning and natural conversation.
- **Session-Scoped Follow-up Resolution:** Remembers prior queries across turns within the same session (e.g., *"Search YOLO pose estimation"* followed by *"Search that on YouTube"* resolves the query accurately).

### 🛡️ 3. Deterministic Safety & Zero Unsafe Shell
- **No Arbitrary Shell Execution:** ASHER never exposes raw CMD/PowerShell or `shell=True` execution to the LLM.
- **Strictly Typed Tool Registry:** Every action passes schema validation, argument sanitation, and path traversal guards.
- **Risk-Based Authorization Matrix:**
  - `HARMLESS_LOCAL` (Volume, Clock, Navigation) &rarr; Authenticated session.
  - `SENSITIVE` (Files, Private Memory, External Apps) &rarr; Exact preview confirmation.
  - `FINANCIAL_OR_SECURITY` &rarr; Strict device-credential re-authentication (`AuthMethod.DEVICE_CREDENTIAL`).
- **Global Emergency Stop:** One-click instant kill switch in the UI or voice command (`"emergency stop"`) that latches a global cancellation token and aborts active plans immediately.

### 🔐 4. VoiceGuard Biometric Speaker Verification
- Pretrained **SpeechBrain ECAPA-TDNN** neural embedding extractor with custom-calibrated classifier heads.
- Consented multi-session enrollment dataset collection with disjoint validation splits.
- Identity-first thresholding that **fails closed to guest mode** on missing models or audio anomalies, ensuring private data is never compromised.

### 💾 5. Privacy-First Local Memory Engine
- Local encrypted SQLite database storing typed memories, source confidence, sensitivity tags, and retention limits.
- Automatic secret & credential filtering (passwords, PINs, API keys are rejected from memory).
- Natural voice & text memory commands:
  - `"remember that [key] is [value]"` &rarr; `memory.put`
  - `"what is my [topic]"` / `"recall [topic]"` &rarr; `memory.search`
  - `"delete memory [id]"` &rarr; `memory.delete`

---

## 🏗️ System Architecture

```
                                  ┌───────────────────────────┐
                                  │      Microphone Input     │
                                  └─────────────┬─────────────┘
                                                │
                                                ▼
                                  ┌───────────────────────────┐
                                  │  Energy Gating & VAD Turn │
                                  └─────────────┬─────────────┘
                                                │
                                                ▼
                                  ┌───────────────────────────┐
                                  │  Wake Detection (Hey Asher)│
                                  └─────────────┬─────────────┘
                                                │
                                                ▼
                                  ┌───────────────────────────┐
                                  │   Local Faster-Whisper    │
                                  └─────────────┬─────────────┘
                                                │
                                                ▼
                         ┌──────────────────────────────────────────────┐
                         │              VoiceGuard Engine               │
                         │ (SpeechBrain ECAPA-TDNN Speaker Verification)│
                         └──────────────────────┬───────────────────────┘
                                                │
                                                ▼
 ┌─────────────────────────────────────────────────────────────────────────────────────────────┐
 │                                     CompanionController                                     │
 │  ┌─────────────────────────┐   ┌──────────────────────────┐   ┌──────────────────────────┐  │
 │  │   Deterministic Brain   │   │   Local Ollama (Qwen)    │   │  Working & Long-term DB  │  │
 │  │    Fast Pattern Route   │   │     Structured Planner   │   │    SQLite Memory Store   │  │
 │  └────────────┬────────────┘   └─────────────┬────────────┘   └─────────────┬────────────┘  │
 └───────────────┼──────────────────────────────┼──────────────────────────────┼───────────────┘
                 │                              │                              │
                 ▼                              ▼                              ▼
 ┌─────────────────────────────────────────────────────────────────────────────────────────────┐
 │                                   Security Policy Engine                                    │
 │  - Zero Shell Rule        - Multi-Tier Authorization (Owner / Trusted / Guest)              │
 │  - Confirmation Previews  - Device Authentication Check (Risk: FINANCIAL_OR_SECURITY)       │
 └──────────────────────────────────────────────┬──────────────────────────────────────────────┘
                                                │ (Authorized Execution Only)
                                                ▼
 ┌─────────────────────────────────────────────────────────────────────────────────────────────┐
 │                                      Typed Tool Registry                                    │
 │  [apps.launch/close]  [browser.search/open]  [system.volume/screenshot]  [memory.crud]       │
 └──────────────────────────────────────────────┬──────────────────────────────────────────────┘
                                                │
                                                ▼
                                  ┌───────────────────────────┐
                                  │    Text-to-Speech (TTS)   │
                                  └─────────────┬─────────────┘
                                                │
                                                ▼
                         ┌──────────────────────────────────────────────┐
                         │           Cinematic UI Presentation          │
                         │   • Three.js WebGL Electric-Blue 3D Orb      │
                         │   • PySide6 Glassmorphic Desktop Workspace   │
                         │   • Real-Time WebChannel State & Metrics     │
                         └──────────────────────────────────────────────┘
```

---

## 🛠️ Tech Stack

| Domain | Technology | Description |
| :--- | :--- | :--- |
| **Core Architecture** | Python 3.12+ | Asynchronous event controller, typed dataclasses, state machines |
| **Desktop Application** | PySide6 (Qt for Python) | Native Windows 11 glassmorphism shell, frameless windowing |
| **3D / Visual Engine** | Three.js & WebGL | Custom shaders, particle systems, UnrealBloom post-processing |
| **Web Integration** | Qt WebEngine & QWebChannel | Secure, local-only bridge between Python runtime and WebGL canvas |
| **Speech Recognition** | Faster-Whisper (CTranslate2) | Sub-second local speech-to-text with CPU & GPU/CUDA support |
| **Local Reasoning / LLM**| Ollama + Qwen 3.5 | Local structured planning, intent parsing, and tool argument schema |
| **Voice Biometrics** | SpeechBrain ECAPA-TDNN | Neural acoustic feature extraction with calibrated SVM classifier |
| **Persistent Storage** | SQLite 3 | Local encrypted relational database for memories, sessions & audit logs |
| **Testing & CI** | Unittest & Pytest | Comprehensive 333-test automated regression & security suite |

---

## 🚀 Quick Start & Installation

### 1. Prerequisites
- **OS:** Windows 11 (or Windows 10 64-bit)
- **Python:** Python 3.11 or 3.12 (Python 3.12.3 recommended)
- **PowerShell:** Version 5.1 or newer
- **Ollama (Optional for Local LLM):** Download from [ollama.ai](https://ollama.ai) and pull `ollama pull qwen2.5:7b` (or `qwen2.5:3b`)

### 2. Clone & Setup

```powershell
# Clone the repository
git clone https://github.com/mohammedyazer755-svg/ASHER_V2.git
cd ASHER_V2

# Initialize virtual environment and install dependencies
Set-ExecutionPolicy -Scope Process Bypass
.\setup_asher.ps1
```

### 3. Launch ASHER

Choose your preferred launch mode:

#### 🌟 Option A: Shared Desktop Mode (Full UI + Voice) — *Recommended*
```cmd
START_ASHER_SHARED.cmd
```
*Or via PowerShell:*
```powershell
powershell -ExecutionPolicy Bypass -File .\run_asher.ps1 -Mode ui -Live
```

#### 🔒 Option B: Secure Mode (Owner Authentication)
```cmd
START_ASHER_SECURE.cmd
```

#### 🎙️ Option C: Terminal / Headless Voice Loop
```powershell
powershell -ExecutionPolicy Bypass -File .\run_asher.ps1 -Mode voice -Live
```

#### ⌨️ Option D: Interactive Text Prompt
```powershell
powershell -ExecutionPolicy Bypass -File .\run_asher.ps1 -Mode text -Live
```

---

## 🧪 Rigorous Verification & Test Coverage

ASHER is built with an extensive automated test suite enforcing strict contracts across security, biometric lifecycles, UI rendering bridges, and tool execution.

To execute the complete test suite:
```powershell
powershell -ExecutionPolicy Bypass -File .\run_tests.ps1
```

### 📊 Verification Metrics:
- **333 / 333 Unit, Contract & Integration Tests Passed** (100% pass rate in ~35s)
- **16 / 16 Offline Voice Accuracy & Phonetic Smoke Tests Passed**
- **Zero Python compilation/import warnings** across all modules.

```
Ran 333 tests in 35.549s
OK
Running the deterministic legacy voice smoke test...
[PASSED] All offline voice-accuracy tests passed.
All requested checks completed.
```

---

## 📂 Project Structure

```
ASHER_V2/
├── asher/                       # Core package
│   ├── agent/                   # Agent loop, controller & session state
│   ├── brain/                   # Deterministic routing & Ollama/LLM providers
│   ├── core/                    # Token management, cancellation & events
│   ├── memory/                  # Encrypted SQLite storage & working memory
│   ├── preferences/             # Opt-in owner preference learning
│   ├── security/                # Policy engine, confirmations & risk matrix
│   ├── tools/                   # Allow-listed typed Windows tools
│   ├── ui/                      # PySide6 views, Web Chat & Three.js 3D Orb
│   │   ├── home_companion/      # Companion renderers & anime assets
│   │   ├── web_chat/            # Local HTML5/CSS/JS conversation UI
│   │   └── web_orb/             # WebGL Three.js electric-blue 3D orb
│   ├── voice/                   # VAD, Faster-Whisper STT, TTS & streaming wake
│   └── voiceguard/              # ECAPA-TDNN speaker verification & datasets
├── data/                        # Sample app catalogues & contact definitions
├── docs/                        # Architectural documentation, PRD & media assets
│   └── assets/                  # High-resolution screenshots, GIF demos & videos
├── tests/                       # 333+ automated unit, contract & security tests
├── main.py                      # Application entry point
├── run_asher.ps1                # Main PowerShell runtime launcher
├── run_tests.ps1                # Automated verification runner
└── setup_asher.ps1              # Environment setup & dependency installer
```

---

## 🗺️ Roadmap

- [x] Fullscreen cinematic WebGL electric-blue 3D Companion Orb with UnrealBloom
- [x] Faster-Whisper sub-second speech recognition pipeline
- [x] Deterministic permission policy matrix & zero-shell tool execution
- [x] Session-scoped context & pronoun/follow-up search query resolution
- [x] Privacy-first SQLite memory engine with secret redaction
- [x] WebEngine lifecycle hardening & leak prevention
- [ ] On-device owner voice enrollment wizard with real hardware acoustic calibration
- [ ] Low-latency streaming neural wake-word detector (<200ms latency)
- [ ] Fully rigged 3D avatar scene with lip-sync audio articulation
- [ ] Android companion protocol bridge

---

## 👨‍💻 Author

**Mohammed Yazer**  
*B.Tech Artificial Intelligence & Data Science*  
- **GitHub:** [@mohammedyazer755-svg](https://github.com/mohammedyazer755-svg)  
- **Repository:** [mohammedyazer755-svg/ASHER_V2](https://github.com/mohammedyazer755-svg/ASHER_V2)

---

## 📄 License & Terms

This project is an ongoing experimental engineering research project. All rights reserved by default until an open-source license is formally designated.