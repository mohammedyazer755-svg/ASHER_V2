"""Optional microphone diagnostics with no hardware access on import."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import threading

from dotenv import load_dotenv


def print_microphones() -> None:
    try:
        import sounddevice as sd  # type: ignore[import-not-found]
        devices = sd.query_devices()
    except Exception as error:
        print(f"Microphone diagnostics unavailable: {type(error).__name__}")
        return
    inputs = [
        (index, item.get("name", "Input device"))
        for index, item in enumerate(devices)
        if isinstance(item, dict) and int(item.get("max_input_channels", 0)) > 0
    ]
    if not inputs:
        print("No input microphones were reported.")
        return
    for index, name in inputs:
        print(f"[{index}] {name}")
    print("Set ASHER_MIC_INDEX locally in .env if a specific device is required.")


def main(argv=None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Use the authenticated main voice runtime (opens hardware)")
    parser.add_argument("--json", action="store_true", help="Read-only device/readiness inventory; no microphone stream")
    parser.add_argument("--runtime-dir", help="Use an isolated local runtime profile")
    parser.add_argument("--timing-report", type=Path, help="Write a NEW local JSON timing file, without audio or transcripts")
    parser.add_argument("--max-seconds", type=float, default=300, help="Bound an explicit live test (1–1800 seconds)")
    parser.add_argument("--environment", choices=("quiet", "noisy", "unspecified"), default="unspecified")
    args = parser.parse_args(argv)
    if not 1 <= args.max_seconds <= 1800:
        parser.error("--max-seconds must be between 1 and 1800")
    if args.timing_report and not args.test:
        parser.error("--timing-report requires --test")
    if args.timing_report and args.timing_report.exists():
        parser.error("Choose a new --timing-report path; existing reports are preserved")
    from asher.config import AsherConfig
    from asher.voice.diagnostics import voice_readiness
    config = AsherConfig.load(args.runtime_dir)
    if args.json:
        print(json.dumps(voice_readiness(config), indent=2))
    else:
        print_microphones()
    if args.test:
        from asher.agent.controller import CompanionController
        from asher.voice.runtime import VoiceRuntime, load_active_voiceguard_verifier

        controller = CompanionController(replace(config, dry_run=True))
        unavailable = []
        def event_log(event):
            # Event messages can contain private transcript/reply text. Do not
            # print them into a redirected diagnostic log.
            print(json.dumps({"event": event.kind, "request_id": event.request_id}))
            if event.kind == "voice_unavailable":
                unavailable.append(True)
        runtime = VoiceRuntime(controller, voiceguard=load_active_voiceguard_verifier(controller), on_event=event_log)
        timer = threading.Timer(args.max_seconds, runtime.stop)
        timer.daemon = True
        timer.start()
        try:
            runtime.run_forever()
        finally:
            timer.cancel()
            runtime.stop()
            runtime.tts.close(wait=False)
            report = {"source": "runtime_observation", "environment": args.environment,
                      "voice_quality": "OWNER_LABELS_REQUIRED_NOT_AN_ACCURACY_BENCHMARK",
                      "timings": runtime.latency.snapshot(), "counters": runtime.latency.counters(),
                      "stages": runtime.latency.events()}
            if args.timing_report:
                with args.timing_report.open("x", encoding="utf-8") as stream:
                    json.dump(report, stream, indent=2)
            print(json.dumps({"timings": report["timings"], "counters": report["counters"]}, indent=2))
        return 2 if unavailable else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

