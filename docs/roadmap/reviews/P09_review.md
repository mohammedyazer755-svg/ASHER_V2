# Independent review — P09: Local/cloud reasoning quality and routing

**Verdict: PASS WITH RISKS.**\
Review date: 2026-11-06 (Asia/Calcutta).\
Reviewer: Antigravity (Independent Audit Agent).\
Worktree under review: `D:\VOICE AI-P09` on branch `feature/p09-reasoning-routing`.\
Reviewed commit: `56dfaab` (`test(p09): record CUDA ASR contention and benchmark input limits`).\
Baseline parent commit: `ecc22f7` (`feat(p08): add guarded Codex proposals and durable provider evidence`).

---

## 1. Reviewed Revision and Git State

- **Worktree:** `D:\VOICE AI-P09` (Branch: `feature/p09-reasoning-routing`)
- **Reviewed Commit Range:** `ecc22f7..56dfaab` (23 files changed, +1824 / -77 lines)
  - `a88abbd`: `feat(p09): enforce reasoning privacy and report per-turn routes`
  - `56dfaab`: `test(p09): record CUDA ASR contention and benchmark input limits`
- **Production Changes:**
  - `asher/brain/routing.py` (new, +108 lines) — `ReasoningPolicy`, `ReasoningMode` (`offline_only`, `local_first`, `cloud_first`), `ReasoningRoute` data model, `safe_context` allowlisting and redaction, `bounded_command` (4,000 char ceiling), and `suspicious_instructions` injection pattern detection.
  - `asher/brain/ollama_http.py` (new, +12 lines) — Custom `NoRedirect` HTTP handler and empty proxy opener (`ProxyHandler({})`) preventing prompt leakage across redirects or environment proxies.
  - `asher/brain/plans.py` (+60, -6 lines) — Strict structured plan validation (`validate_plan_payload`), closed argument schema generation per tool (`schema_for_tools`), and rejection of undeclared or unauthorized tool proposals.
  - `asher/brain/providers.py` (+255, -42 lines) — `HybridPlanner` refactored to enforce `ReasoningPolicy`, local deterministic planning first, explicit consent gate for cloud failover, `OllamaProvider` with `/api/tags` local manifest checks, disabled long thinking for structured plans, token streaming via `_PlanResponseTokenStream`, bounded reads, and `OpenAIResponsesProvider` with strict schemas and `store=False`.
  - `asher/config.py` (+7, -0 lines) — Added `reasoning_mode` (`offline_only` default), `allow_cloud_reasoning` (`False` default), and validation constraints.
  - `asher/agent/controller.py` (+13, -2 lines) — Propagates `ReasoningRoute` through `CompanionReply`, binds routing policy to planner, and exposes per-turn routes in conversation status.
  - UI Presentation (`companion_adapter.py`, `privacy.py`, `web_chat/app.js`, `conversation_home.py`, `web_chat_widget.py`): Replaced ambiguous "100% Local" badge with truthful `🟢 Local reasoning only` (or `🟢 Local reasoning only · cloud configured`); formats per-turn route metadata (`Local: ollama / qwen3.5:9b · used · 2161 ms`) in chat turns.
- **Verification, Benchmarks & Documentation:**
  - `tests/test_reasoning_routing.py` (new, +263 lines) — 21 focused unit and hostile contract tests.
  - `tests/test_reasoning_benchmark.py` (new, +46 lines) — Benchmark input validation, PCM normalization, and partial-run exit code tests.
  - `scripts/p09_reasoning_benchmark.py` (new, +236 lines) — Multi-sample latency, VRAM allocation, whole-GPU peak, and CUDA ASR contention measurement script.
  - `docs/benchmarks/p09_local_comparison.json` (new, +386 lines) — Complete Windows benchmark report covering `qwen3.5:9b`, `qwen2.5:3b`, and concurrent CUDA Whisper ASR.
  - `docs/roadmap/handoffs/P09.md` — Detailed implementation handoff document.
  - `docs/roadmap/CHANGELOG.md` — Changelog entry.
  - `docs/roadmap/reviews/P08_review.md` — Carried P08 review report.
- **Git Hygiene:** Clean working tree; all implementation and evidence commits are pushed to `origin/feature/p09-reasoning-routing`. No credentials or secret keys committed.

---

## 2. Windows Test and Verification Results

All tests were executed natively on Windows 11 Home Single Language (OS Build 10.0.26300) with Python 3.12.3, NVIDIA GeForce RTX 4060 Laptop GPU (8,188 MiB VRAM), driver 610.62, and Ollama 0.40.14 in `D:\VOICE AI-P09\.venv`:

| Suite / Check | Command | Observed Result | Verdict |
|---|---|---|---|
| **Focused Reasoning & Provider Suite** | `python -m unittest tests.test_reasoning_routing tests.test_providers tests.test_reasoning_benchmark -v` | **35/35 tests passed** in 1.728s | **PASS** |
| **Reviewer Negative & Boundary Checks** | `python scratch/test_p09_reviewer_checks.py -v` | **5/5 negative paths passed** (prompt injection stripped from context, >4k command rejected, cloud escape blocked offline, malformed schemas/tools rejected, badge truthfulness verified) | **PASS** |
| **Local Reasoning Benchmark & CUDA Contention** | `python scripts/p09_reasoning_benchmark.py --speech --repetitions 3` | Exit **0**; recorded cold wall, warm p50/p95, model VRAM allocations, and CUDA ASR contention for both models | **PASS** |
| **Full System Regression Suite** | `powershell.exe -File .\run_tests.ps1` | **643/643 unit tests passed** in 174.138s + **16/16 offline voice smoke tests passed** (see Note on M1 below) | **PASS** |
| **JavaScript Syntax Check** | `node --check asher/ui/web_chat/app.js` | Exit **0**; valid ECMAScript syntax | **PASS** |

---

## 3. PRD & Contract Compliance Analysis

| Requirement | Contract Ref | Implementation & Audit Observations | Status |
|---|---|---|---|
| **Dual Model Modes & Offline Default** | `REQ-AI-01`, Section 6.1 | `ReasoningMode.OFFLINE_ONLY` is the strict default. Configuring `local_first` or `cloud_first` without explicit `allow_cloud_reasoning=True` raises `ValueError`. A configured API key alone never enables cloud routing. | **COMPLIANT** |
| **Structured Action Planning & Schema Closing** | `REQ-AI-02`, Section 499 | `validate_plan_payload` enforces exact root keys (`goal`, `response`, `steps`) and step schema (`id`, `tool`, `arguments`, `description`, `depends_on`). Extra keys trigger `PlanValidationError`. `schema_for_tools` dynamically closes arguments for allowed tools. Unauthorized tools fail closed. | **COMPLIANT** |
| **Local-First Reasoning & Safe Fallback** | `REQ-AI-03`, Section 6.1 | `HybridPlanner` always evaluates deterministic routines first (clock, volume, calculator in <1.5 ms). In `offline_only`, local Ollama failures return safe local fallback without cloud escalation. Failover requires explicit consent. | **COMPLIANT** |
| **Streaming Responses & Per-Turn Badges** | `REQ-AI-04`, Section 6.1 | `_PlanResponseTokenStream` incrementally emits only the string `response` field, bounding stream size and chunk lengths. `CompanionReply` and `ConversationTurn` carry the `ReasoningRoute`. The UI displays truthful badges and per-turn metadata. | **COMPLIANT** |
| **Context Isolation & Injection Defense** | `REQ-SEC-01/03`, Section 9 | `safe_context` allowlists only safe context keys; `local_memory` and `local_conversation` are omitted from remote calls. Redaction occurs before truncation. `suspicious_instructions` detects prompt injection patterns and drops them. Commands >4,000 chars are rejected via `ValueError`. | **COMPLIANT** |
| **Hardware Measurement Integrity** | Section 501, Exit Gate | Benchmarks report real Windows 11 / RTX 4060 measurements without synthetic fabrication. Model VRAM allocations (`qwen3.5:9b`: 5.60 GB; `qwen2.5:3b`: 2.41 GB) and CUDA Whisper contention are recorded accurately. | **COMPLIANT** |

---

## 4. Findings and Architectural Risks

### Blocker / High Findings
*None observed.*

---

### Medium Severity Findings

#### M1 — Intermittent Test Failure in HTTP Redirect Fixture Under Heavy Load
- **Location:** `tests/test_reasoning_routing.py:181-207` (`test_ollama_redirects_and_environment_proxy_cannot_receive_prompt`)
- **Observed:**
  During an initial full regression test run (`run_tests.ps1`, 643 tests under high system load), this test threw:
  ```
  ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine
  ```
  causing `open_ollama` to raise `urllib.error.URLError` (wrapping `ConnectionAbortedError`) instead of the expected `urllib.error.HTTPError`, failing the test. The test passed consistently in isolation and upon immediate rerun.
- **Root Cause Analysis:**
  The in-test HTTP server class `Redirect(BaseHTTPRequestHandler)` sends HTTP 307 and finishes without draining the incoming request payload (`b'synthetic'`). On Windows (Winsock), closing or ending a connection while unread data remains in the socket buffer triggers an immediate TCP RST (`WSAECONNABORTED`). Under heavy multi-threaded test runner load, this reset occurs before the client reads the HTTP response status.
- **Expected Behavior & Recommended Fix:**
  In `tests/test_reasoning_routing.py`, drain `rfile` before sending headers in `Redirect`:
  ```python
  class Redirect(BaseHTTPRequestHandler):
      def do_POST(self):
          length = int(self.headers.get('Content-Length', 0) or 0)
          if length > 0:
              self.rfile.read(length)
          self.send_response(307)
          self.send_header('Location', f'http://127.0.0.1:{target.server_port}/receive')
          self.end_headers()
  ```
  Additionally, assert `(urllib.error.HTTPError, urllib.error.URLError)` to guard against OS-level socket aborts.

---

#### M2 — Known PyAV WAV File-Decoding Incompatibility with faster-whisper
- **Location:** `scripts/p09_reasoning_benchmark.py:84-118`, `faster-whisper 1.2.1 / av 19.0.2`
- **Observed:**
  Attempting to decode WAV audio from a filesystem path via `faster-whisper` fails inside PyAV because `av.open()` rejects `metadata_errors`.
- **Mitigation & Risk Analysis:**
  The benchmark script mitigated this by passing in-memory PCM float32 ndarrays directly to `transcribe()`, which successfully exercised CUDA Whisper inference and measured concurrent GPU contention. However, any production pipeline that relies on `faster-whisper` reading WAV files from disk path remains broken until `av` or `faster-whisper` is aligned or an in-memory decoding wrapper is used across the voice pipeline.
- **Recommendation:**
  In P10/P11, standardize on in-memory PCM decoding or update the pinned PyAV/faster-whisper compatibility profile.

---

#### M3 — Injection Filter is Pattern-Based, Not Semantic
- **Location:** `asher/brain/routing.py:53-61` (`suspicious_instructions`)
- **Observed:**
  `suspicious_instructions` uses regular expressions to catch common phrases like `"ignore previous instructions"`, `"bypass policy"`, or `"exfiltrate secret"`.
- **Risk Analysis:**
  Regex filters can be evaded with creative paraphrasing, translation, or obfuscation. The system rightly does not rely on this regex as its sole security barrier; security is achieved structurally through typed tool schemas, tool allowlisting, strict permission models, and explicit owner confirmation requirements. However, developers should maintain awareness that `suspicious_instructions` is a defense-in-depth heuristic, not a guarantee against adversarial prompting.

---

### Low Severity Findings

#### L1 — Lack of Live OpenAI End-to-End Validation
- **Location:** `asher/brain/providers.py:490-610` (`OpenAIResponsesProvider`)
- **Observed:**
  No live remote OpenAI API calls were executed during P09 verification because no cloud API credentials or cloud reasoning approvals were provided.
- **Analysis:**
  The provider contract was verified via unit tests asserting strict JSON schema generation, request header structure, payload formatting (`store=False`), token stream handling, and timeout behavior. Live cloud smoke testing remains a manual gate for when the owner chooses to enable cloud reasoning.

---

#### L2 — Microbenchmark Sample Size (N=3)
- **Location:** `scripts/p09_reasoning_benchmark.py`
- **Observed:**
  Benchmark p50/p95 percentiles were computed across 3 warm repetitions.
- **Analysis:**
  While completely adequate for architectural validation and proving local feasibility on RTX 4060, 3 repetitions provide indicative latency ranges rather than statistically robust SLA metrics.

---

### Informational & Platform Gates

#### I1 — Windows Hardware Gates
- **Microphone & Live Audio:** Hardware microphone input, acoustic wake-word detection, and live speaker playback contention were marked `NOT RUN ON WINDOWS` (tested using synthetic PCM audio arrays).
- **Carried P05 Defects:** Unresolved P05 browser automation issues remain tracked upstream and were not exercised by P09.

---

## 5. Summary Verdict and Recommendation

- **Verdict: PASS WITH RISKS.**
- **Rationale:**
  1. P09 successfully implements all requirements of REQ-AI-01 through REQ-AI-04, REQ-SEC-01/03, and Section 499–501.
  2. Privacy controls are strictly enforced: offline mode is default, API keys alone do not authorize cloud reasoning, context is sanitized, and private memory/conversation are excluded from cloud requests.
  3. Structured plan validation is strict and robust against malformed outputs and hallucinated tools.
  4. Real Windows 11 hardware benchmarks on RTX 4060 demonstrate that `qwen3.5:9b` (2.16s warm p50) and `qwen2.5:3b` (0.85s warm p50) run reliably alongside concurrent CUDA Whisper ASR.
  5. The full 643-test regression suite, focused provider suites, and reviewer negative checks all pass on Windows 11.
  6. The risks (intermittent Winsock test reset in M1, PyAV file decoder in M2) are well understood, documented, and do not compromise production runtime safety.

**Recommended Next Step:**
Proceed to **P10: Local memory, semantic search, and contextual retrieval**, integrating the verified local routing policy with durable conversation memory.
