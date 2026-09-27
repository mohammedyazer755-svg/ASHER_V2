"""Private runtime paths kept separate from source code."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    database: Path
    audit_log: Path
    recordings: Path
    models: Path
    evaluations: Path
    screenshots: Path

    @classmethod
    def discover(cls, override: str | Path | None = None) -> "RuntimePaths":
        configured = override or os.getenv("ASHER_RUNTIME_DIR")
        if configured:
            root = Path(configured).expanduser().resolve()
        else:
            roaming_app_data = os.getenv("APPDATA")
            local_app_data = os.getenv("LOCALAPPDATA")
            if roaming_app_data:
                root = (Path(roaming_app_data) / "ASHER").resolve()
                legacy = (Path(local_app_data) / "Asher").resolve() if local_app_data else None
                # Keep an existing pre-packaging profile as the active profile
                # until the user explicitly migrates it; this prevents a new
                # install from appearing to lose local memory/settings.
                if (legacy is not None and legacy.is_dir() and (legacy / "asher.db").is_file()
                        and not (root / "asher.db").is_file()):
                    root = legacy
            else:
                base = Path(local_app_data) if local_app_data else Path.home() / ".local" / "share"
                root = (base / "Asher").resolve()

        return cls(
            root=root,
            database=root / "asher.db",
            audit_log=root / "audit.jsonl",
            recordings=root / "recordings",
            models=root / "models",
            evaluations=root / "evaluations",
            screenshots=root / "screenshots",
        )

    def ensure(self) -> "RuntimePaths":
        for path in (
            self.root,
            self.recordings,
            self.models,
            self.evaluations,
            self.screenshots,
        ):
            path.mkdir(parents=True, exist_ok=True)
        return self


def application_catalog_path(runtime_root: str | Path) -> Path:
    """Return the writable per-user application catalog, seeding bundled defaults."""
    destination = Path(runtime_root) / "apps.json"
    if destination.is_file():
        return destination
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        bundle_root = Path(__file__).resolve().parents[1]
    bundled = bundle_root / "data" / "apps.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if bundled.is_file():
        shutil.copy2(bundled, destination)
    else:
        destination.write_text("{}\n", encoding="utf-8")
    return destination
