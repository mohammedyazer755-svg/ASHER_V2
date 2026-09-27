"""Click handlers for safe, user-initiated failure recovery actions."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from asher.paths import application_catalog_path

from PySide6.QtCore import QUrlQuery
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox


class RecoveryActions:
    def perform_recovery(self, action: str, payload: str = "") -> None:
        if action == "edit_spoken_text":
            self.select_page("Home")
            self.home.input.setText(str(payload))
            self.home.input.setFocus()
            self.home.input.selectAll()
            return
        if action == "select_audio":
            self.select_page("Settings")
            self.settings_page.select_section("Voice")
            self.settings_page.mic.setFocus()
            self.settings_page.mic.lineEdit().selectAll()
            self.settings_page.message.setText("Choose a microphone index, then apply settings and try voice again.")
            return
        if action == "start_ollama":
            starter = getattr(self.controller, "start_ollama_service", None)
            if not callable(starter):
                self._show_error("This controller cannot start Ollama. Start the local Ollama app, then retry.")
                return
            self._run(starter, on_result=lambda result: self._recovery_complete(str(result)))
            return
        if action == "browse_app":
            self.browse_app_path(payload)

    def _recovery_complete(self, message: str) -> None:
        self.header_message.setText(message)
        self.header_message.setVisible(True)
        self._refresh_status()

    def browse_app_path(self, app_name: str = "") -> None:
        name = str(app_name).strip() or "Custom application"
        path, _filter = QFileDialog.getOpenFileName(self, f"Browse executable for {name}", "", "Windows applications (*.exe)")
        if not path:
            return
        executable = Path(path).resolve()
        if executable.suffix.casefold() != ".exe" or not executable.is_file():
            self._show_error("Choose an existing Windows .exe file. No app path was saved.")
            return
        runtime_root = getattr(getattr(getattr(self.controller, "companion", None), "config", None), "runtime", None)
        manifest = application_catalog_path(runtime_root.root) if runtime_root is not None else Path(__file__).resolve().parents[3] / "data" / "apps.json"
        try:
            values = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
            if not isinstance(values, dict):
                raise ValueError("App catalog must contain a JSON object")
            values[name] = [str(executable)]
            manifest.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix="apps-", suffix=".json", dir=manifest.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                    json.dump(values, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                os.replace(temporary, manifest)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            registry = getattr(getattr(self.controller, "companion", None), "registry", None)
            definition = registry.get("app.open") if registry is not None else None
            catalog = getattr(getattr(definition, "handler", None), "__self__", None)
            if catalog is not None and hasattr(catalog, "catalog"):
                catalog.catalog.refresh()
            self._recovery_complete(f"Saved {name} at {executable} to the local app catalog. Retry your command.")
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self._show_error(f"Could not save the local app path: {type(error).__name__}")

    def handle_recovery_link(self, url) -> None:
        action = url.path().lstrip("/") or url.host()
        payload = QUrlQuery(url).queryItemValue("payload")
        self.perform_recovery(action, payload)

    def handle_interactive_link(self, url) -> None:
        if url.scheme() == "asher-recovery":
            self.handle_recovery_link(url)
        elif url.scheme() == "asher-memory":
            self.handle_memory_reference_link(url)

    def handle_memory_reference_link(self, url) -> None:
        self.open_referenced_memory(url.host(), url.path().strip("/"))

    def open_referenced_memory(self, action: str, memory_id: str) -> None:
        records = self.controller.list_memories()
        record = next((item for item in records if item.memory_id == memory_id), None)
        if record is None:
            self._show_error("That referenced memory has been removed or is no longer available.")
            return
        self.select_page("Memory")
        self.memory_page.refresh(records)
        for row in range(self.memory_page.table.rowCount()):
            header = self.memory_page.table.verticalHeaderItem(row)
            if header and header.data(Qt.ItemDataRole.UserRole) == memory_id:
                self.memory_page.table.setCurrentCell(row, 1)
                break
        if action == "edit":
            self.edit_memory()
        elif action == "delete":
            answer = QMessageBox.question(
                self,
                "Delete referenced memory",
                f"Delete the local memory used in this answer?\nKey: {record.key}\nSource: {record.source}\nConfidence: {record.confidence:.0%}\nUpdated: {record.updated_at.isoformat()}\nRisk: permanent local memory deletion.",
                defaultButton=QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._run(self.controller.delete_memory, memory_id, on_result=lambda _result: self._refresh_views())
