"""ASHER P05 live qualification: Playwright Browser Operator and Owner Handoff.

Demonstrates owned Playwright context, strict domain allowlist, semantic locators,
bounded waits, scoped downloads, and deliberate CAPTCHA checkpoint pause/resume.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.core.cancellation import CancellationToken
from asher.testing.web_fixture import WebFixtureServer
from asher.tools.playwright_browser import (
    PLAYWRIGHT_AVAILABLE,
    PlaywrightConfig,
    PlaywrightTools,
    validate_url,
)
from asher.tools.registry import ToolContext
from asher.types import (
    ActionOutcome,
    Actor,
    AuthMethod,
    EvidenceGrade,
    Role,
    SessionContext,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Execute live Playwright browser operator qualification.")
    parser.add_argument("--headed", action="store_true", help="Launch browser with visible GUI instead of headless.")
    args = parser.parse_args()

    if not args.run:
        parser.error("Explicit --run flag is required.")
    if not PLAYWRIGHT_AVAILABLE:
        print("[FAIL] Playwright is not installed.")
        sys.exit(1)

    root = Path(__file__).resolve().parents[1]
    out_dir = root / "logs" / "p05" / f"live-{uuid4().hex[:10]}"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[*] Starting ASHER P05 Playwright Live Qualification at {datetime.now(UTC).isoformat()}...")
    server = WebFixtureServer()
    base_url = server.start()
    print(f"[*] Local Web Fixture Server running at {base_url}")

    download_dir = out_dir / "downloads"
    download_dir.mkdir(parents=True, exist_ok=True)

    config = PlaywrightConfig(
        allowed_domains=("localhost", "127.0.0.1"),
        allowed_roots=(root,),
        protected_paths=(root / "data" / "asher.db", root / "logs" / "audit.jsonl"),
        headless=not args.headed,
        default_timeout_ms=5000,
        downloads_dir=download_dir,
    )
    tools = PlaywrightTools(config)

    now = datetime.now(UTC)
    owner = Actor("owner-0", "Owner", Role.OWNER)
    session = SessionContext("session-p05", owner, now, now + timedelta(hours=1), AuthMethod.LOCAL_UI)

    def make_ctx(name: str) -> ToolContext:
        return ToolContext(session, CancellationToken(), False, {"call_id": uuid4().hex, "tool_name": name})

    records: list[dict[str, Any]] = []

    try:
        # Case 1: Multi-step Form & Saved Record Re-read
        print("\n--- [Case 1] Multi-step Form & Saved Record Verification ---")
        t0 = time.monotonic()
        tools.open_url({"url": f"{base_url}/form/step1"}, make_ctx("web.open"))
        tools.act({"action": "fill", "selector_type": "label", "selector_value": "Full Name", "value": "Alex Morgan"}, make_ctx("web.act"))
        tools.act({"action": "fill", "selector_type": "label", "selector_value": "Email Address", "value": "alex@example.org"}, make_ctx("web.act"))
        tools.act({"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Next Step"}, make_ctx("web.act"))

        tools.act({"action": "select", "selector_type": "label", "selector_value": "Preferred Role", "value": "Developer"}, make_ctx("web.act"))
        tools.act({"action": "check", "selector_type": "label", "selector_value": "Accept Terms and Conditions"}, make_ctx("web.act"))
        tools.act({"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Submit Registration"}, make_ctx("web.act"))

        verify_ctx = make_ctx("web.verify")
        verify_res = tools.verify_page_state(
            {
                "postcondition": "Registration completed for Alex Morgan",
                "expected_url": "/form/complete",
                "expected_text": "Registration Successful",
                "selector_type": "test_id",
                "selector_value": "record-summary",
                "expected_value": "Record saved for Alex Morgan (alex@example.org) with role Developer.",
            },
            verify_ctx,
        )
        conf = tools.confirm_page_postcondition({"postcondition": "Registration completed for Alex Morgan"}, verify_ctx, verify_res)
        c1_passed = verify_res.success and conf.grade is EvidenceGrade.CONFIRMED
        print(f"  Result: {'PASS' if c1_passed else 'FAIL'} (time: {time.monotonic() - t0:.2f}s)")
        records.append({"case": "multi_step_form", "passed": c1_passed, "duration_s": time.monotonic() - t0})

        # Case 2: Delayed Element Wait
        print("\n--- [Case 2] Bounded Wait for Delayed Content ---")
        t0 = time.monotonic()
        tools.open_url({"url": f"{base_url}/delayed"}, make_ctx("web.open"))
        act_res = tools.act(
            {"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Delayed Action Ready", "timeout_ms": 4000},
            make_ctx("web.act"),
        )
        inspect_res = tools.inspect({"selector_type": "test_id", "selector_value": "delayed-result"}, make_ctx("web.inspect"))
        c2_passed = act_res.success and inspect_res.evidence[0].data.get("element_text") == "Async Content Loaded"
        print(f"  Result: {'PASS' if c2_passed else 'FAIL'} (time: {time.monotonic() - t0:.2f}s)")
        records.append({"case": "delayed_content", "passed": c2_passed, "duration_s": time.monotonic() - t0})

        # Case 3: Scoped File Download & Disk Verification
        print("\n--- [Case 3] Scoped File Download & SHA256 Verification ---")
        t0 = time.monotonic()
        tools.open_url({"url": f"{base_url}/download"}, make_ctx("web.open"))
        target_file = download_dir / "sample.txt"
        dl_ctx = make_ctx("web.download")
        dl_res = tools.download({"selector_type": "test_id", "selector_value": "download-link", "target_path": str(target_file)}, dl_ctx)
        ver_res = tools.verify_download({"target_path": str(target_file)}, dl_ctx, dl_res)
        c3_passed = dl_res.success and ver_res.grade is EvidenceGrade.CONFIRMED and target_file.exists()
        print(f"  Downloaded: {target_file.name} ({target_file.stat().st_size if target_file.exists() else 0} bytes)")
        print(f"  Result: {'PASS' if c3_passed else 'FAIL'} (time: {time.monotonic() - t0:.2f}s)")
        records.append({"case": "scoped_download", "passed": c3_passed, "size": target_file.stat().st_size if target_file.exists() else 0})

        # Case 4: CAPTCHA Checkpoint Pause & Resume Handoff
        print("\n--- [Case 4] CAPTCHA Checkpoint Pause & Owner Handoff ---")
        t0 = time.monotonic()
        open_res = tools.open_url({"url": f"{base_url}/checkpoint/captcha"}, make_ctx("web.open"))
        paused_ok = open_res.status == "paused" and open_res.outcome is ActionOutcome.PAUSED
        print(f"  Checkpoint Detected: {open_res.message}")
        print(f"  Paused for Owner: {'PASS' if paused_ok else 'FAIL'}")

        # Simulate owner solving challenge in browser
        tools.act(
            {"action": "click", "selector_type": "role", "selector_value": "button", "role_name": "Simulate Manual Solution"},
            make_ctx("web.act"),
        )
        # Re-check page
        recheck_ctx = make_ctx("web.verify")
        recheck_res = tools.verify_page_state(
            {
                "postcondition": "Owner handoff completed",
                "expected_url": "/checkpoint/solved",
                "expected_text": "Verification Complete",
            },
            recheck_ctx,
        )
        recheck_conf = tools.confirm_page_postcondition({"postcondition": "Owner handoff completed"}, recheck_ctx, recheck_res)
        c4_passed = paused_ok and recheck_res.success and recheck_conf.grade is EvidenceGrade.CONFIRMED
        print(f"  Result: {'PASS' if c4_passed else 'FAIL'} (time: {time.monotonic() - t0:.2f}s)")
        records.append({"case": "captcha_owner_handoff", "passed": c4_passed})

        # Case 5: Security Denials (Unauthorized domain & credentials)
        print("\n--- [Case 5] Strict Domain Allowlist & Security Denials ---")
        v_evil, code_evil, _ = validate_url("https://malicious.org", ("localhost", "127.0.0.1"))
        v_cred, code_cred, _ = validate_url("http://admin:pass@localhost", ("localhost", "127.0.0.1"))
        v_file, code_file, _ = validate_url("file:///etc/passwd", ("localhost", "127.0.0.1"))
        c5_passed = not v_evil and code_evil == "domain_not_allowed" and not v_cred and code_cred == "credentials_in_url" and not v_file and code_file == "invalid_scheme"
        print(f"  Domain Denial: {'PASS' if not v_evil else 'FAIL'} ({code_evil})")
        print(f"  Credentials Denial: {'PASS' if not v_cred else 'FAIL'} ({code_cred})")
        print(f"  Scheme Denial: {'PASS' if not v_file else 'FAIL'} ({code_file})")
        records.append({"case": "security_denials", "passed": c5_passed})

    finally:
        tools.close({}, make_ctx("web.close"))
        tools.worker.close()
        server.stop()

    all_passed = all(r.get("passed", False) for r in records)
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "all_passed": all_passed,
        "cases": records,
        "environment": {
            "os": os.name,
            "python": sys.version,
            "playwright_available": PLAYWRIGHT_AVAILABLE,
        },
    }
    report_file = out_dir / "p05_report.json"
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nReport written to: {report_file}")
    if all_passed:
        print("[SUCCESS] All ASHER P05 Playwright qualifications PASSED on Windows.")
        sys.exit(0)
    else:
        print("[FAILURE] One or more P05 qualification cases failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
