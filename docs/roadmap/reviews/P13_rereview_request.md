# P13 independent re-review request

Target: `D:\VOICE AI-P13`, branch `feature/p13-release-quality`.
Final packaged runtime source: `0a792bbdd8eb893f66369968acd38bc1c3df255b`; manifest records `source_dirty: false`. Implementation reruns: build 0, frozen verification 0, full Windows suite 0 (686 tests), fixed 60s soak 0. These outputs are supplied for reproduction, not as an independent verdict.
Read the current HEAD, `git status`, `ASHER_PRD.md`, the manifest's actual final built source checkpoint and [P13 handoff](../handoffs/P13.md). The initial build from `cd812c7` was followed by a measured UI deadlock fix and must not be mistaken for the final candidate. Preserve the original [FAIL review](P13_review.md) as historical evidence.

Please independently re-review the following fixes; the implementer's outputs alone are not approval:

1. `artifact_manifest` permits the public `_internal/faster_whisper/assets/silero_vad_v6.onnx` and OpenWakeWord package resources, while unapproved `.onnx`, profile data, links and credentials remain blocked. Rerun `tests.test_release_candidate` including both allowed and denied paths.
2. The smoke report derives monitor state from a registered/not-stopping/unblocked controller monitor. Missing or stopped monitor cannot produce a passing report. No API acknowledgement is presented as live tool-goal verification.
3. `build_windows_release.ps1` includes the exact versioned Setup EXE in `SHA256SUMS.txt` only after a successful compile in that invocation. The compiler is absent locally, so this specific native compile path is still an explicit manual gate.
4. README and `docs/RELEASE_AND_RECOVERY.md` match versioned ZIP/Setup names, explain SQLite/catalog private backup and new-destination restore, show checksum verification, and disclose unsigned binaries and remaining gates.
5. Rebuild with `.\scripts\build_windows_release.ps1 -SkipDependencyInstall -SkipInstaller`, then rerun `.\.venv\Scripts\python.exe -B scripts/verify_release.py artifacts/release/ASHER --manifest artifacts/release/release-manifest.json --output artifacts/release/review-smoke-report.json`. Use a new report filename or preserve the prior report; no owner profile/recordings belong in artifacts.
6. Rerun `.\run_tests.ps1` and compare actual exit/count with the handoff. Review pushed Git history and manifest source identity independently. Do not infer remote CI success from a push.
7. Check the small UI status lock-order fix against `UIConcurrencyTests` and the diagnostic trace in local logs. The worker must publish state while UI polling reads loop state without either thread deadlocking. Verify the 60s soak completes; its resource growth and heartbeat data do not establish an eight-hour or physical audio gate.

Report PASS / PASS WITH RISKS / FAIL with observed findings and concrete evidence. Keep unrun installer fresh/upgrade/uninstall on a VM/test account, eight-hour soak, real mic/GPU/acoustic latency, P11 integration/visual QA and unverified remote CI explicit. Do not call this a production-certified release until required gates pass. Send any further fixes as a narrow evidence-based request to the original implementer; do not silently rewrite unrelated code.
