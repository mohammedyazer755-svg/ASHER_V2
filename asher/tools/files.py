"""Allow-listed file/folder tools with path traversal protection."""

from __future__ import annotations

import os
import hashlib
import stat
from itertools import islice
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult
from asher.core.redaction import contains_prohibited_secret


class FileTools:
    def __init__(
        self,
        allowed_roots: list[str | Path],
        *,
        protected_paths: list[str | Path] | tuple[str | Path, ...] = (),
    ) -> None:
        self.allowed_roots = tuple(Path(root).expanduser().resolve() for root in allowed_roots)
        self.protected_paths = tuple(Path(path).expanduser().resolve() for path in protected_paths)

    def definitions(self) -> tuple[ToolDefinition, ...]:
        path_schema = {"type": "string", "minLength": 1, "maxLength": 4096}
        return (
            ToolDefinition(
                name='files.inspect_project', description='Read a bounded project folder inventory and README excerpt locally.',
                input_schema={'type':'object','properties':{'path':path_schema},'required':['path'],'additionalProperties':False},
                policy=ToolPolicy('private_files', RiskLevel.SENSITIVE), timeout_seconds=10,
                handler=self.inspect_project,
                preview=lambda args:(args['path'], 'Read this project folder and its README locally', dict(args)),
                verifier=self.verify_project_inspection, idempotent=True,
                expected_postcondition='The allowed project inventory and README snapshot match an independent read-back.',
                verification_method='filesystem.project_snapshot',
            ),
            ToolDefinition(
                name="files.list", description="List files and folders under an allow-listed root.",
                input_schema={"type": "object", "properties":{"path": path_schema}, "required":["path"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=10,
                handler=self.list_files, preview=lambda args: (args["path"], f"List the contents of {args['path']}", {"path": args["path"]}), idempotent=True,
            ),
            ToolDefinition(
                name="files.read_text", description="Read a UTF-8 text file under an allow-listed root.",
                input_schema={"type":"object", "properties":{"path":path_schema, "max_chars":{"type":"integer"}}, "required":["path"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=10,
                handler=self.read_text, preview=lambda args: (args["path"], f"Read the text in {args['path']}", {"path": args["path"]}), idempotent=True,
            ),
            ToolDefinition(
                name="files.write_text", description="Create a new UTF-8 file under an existing allowed directory; never overwrite.",
                input_schema={"type":"object", "properties":{"path":path_schema, "content":{"type":"string", "maxLength":1_000_000}}, "required":["path","content"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=15,
                handler=self.write_text, preview=lambda args: (args["path"], f"Create a new file at {args['path']} (no overwrite)", {"path": args["path"], "content": args["content"]}),
                verifier=self.verify_written_text,
                expected_postcondition="The allowed file contains the exact requested text.",
                verification_method="filesystem.read_text",
            ),
            ToolDefinition(
                name="files.delete", description="Move an allow-listed file to the recycle bin when supported.",
                input_schema={"type":"object", "properties":{"path":path_schema}, "required":["path"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=15,
                handler=self.delete, preview=lambda args: (args["path"], f"Move {args['path']} to the recycle bin", {"path": args["path"]}),
                verifier=self.verify_deleted, expected_postcondition="The recycled file is absent from its original allowed path.",
                verification_method="filesystem.exists",
            ),
            ToolDefinition(
                name="files.mkdir", description="Create one new folder under an existing allowed directory.",
                input_schema={"type":"object", "properties":{"path":path_schema}, "required":["path"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=10,
                handler=self.mkdir, preview=lambda args: (args["path"], f"Create folder {args['path']} (must not exist)", dict(args)),
                verifier=self.verify_directory, expected_postcondition="The requested new allowed directory exists.",
                verification_method="filesystem.is_dir",
            ),
            *tuple(ToolDefinition(
                name=f"files.{operation}", description=f"{operation.title()} one regular allowed file to a new destination; no overwrite.",
                input_schema={"type":"object", "properties":{"source":path_schema,"destination":path_schema},
                              "required":["source","destination"], "additionalProperties":False},
                policy=ToolPolicy("private_files", RiskLevel.SENSITIVE), timeout_seconds=20,
                handler=self.copy_file if operation == "copy" else self.move_file,
                preview=lambda args, op=operation: (args["destination"], f"{op.title()} {args['source']} to {args['destination']} (no overwrite)", dict(args)),
                verifier=self.verify_transfer,
                expected_postcondition=("The new copy matches the source file." if operation == "copy" else "The destination contains the moved file and the source is absent."),
                verification_method="filesystem.sha256",
            ) for operation in ("copy", "move")),
        )

    def _resolve(self, raw: str) -> Path:
        if not isinstance(raw, str) or not raw.strip() or '\0' in raw:
            raise PermissionError("A local filesystem path is required")
        path = Path(raw).expanduser()
        if os.name == "nt":
            if raw.startswith(('\\\\', '//')):
                raise PermissionError("Network and device namespace paths are not supported")
            for part in path.parts[1:] if path.drive else path.parts:
                stem = part.split('.')[0].strip(' .').upper()
                if ':' in part or (part not in {'.', '..'} and part.endswith((' ', '.'))) or stem in {
                    'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', 'CLOCK$',
                    *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10)),
                    *(f'COM{i}' for i in '¹²³'), *(f'LPT{i}' for i in '¹²³')
                }:
                    raise PermissionError("Alternate streams and Windows-special path components are not supported")
        candidate = path.resolve()
        if not any(candidate == root or root in candidate.parents for root in self.allowed_roots):
            raise PermissionError("Path is outside ASHER's configured allow-list")
        for component in (path.absolute(), *path.absolute().parents):
            try:
                info = component.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise PermissionError("Symlinks, junctions and reparse points are not allowed in tool paths")
        if candidate.is_file() and candidate.stat().st_nlink > 1:
            raise PermissionError("Hard-linked files are not supported")
        return candidate

    def _is_protected(self, path: Path) -> bool:
        return any(path == protected for protected in self.protected_paths)

    def list_files(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            path = self._resolve(arguments["path"])
            if not path.is_dir():
                return _failure(context, "not_directory", "The requested path is not a directory")
            entries = sorted(path.iterdir(), key=lambda item: item.name.casefold())[:500]
            data = [{"name": item.name, "directory": item.is_dir()} for item in entries]
            if context.dry_run:
                data = [{"count": len(data)}]
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"], f"Found {len(entries)} entries.", (Evidence("directory_listing", "Allow-listed directory was inspected", {"path": str(path), "entries": data}),), dry_run=context.dry_run)
        except (OSError, PermissionError) as error:
            return _failure(context, "path_denied", str(error))

    def _project_snapshot(self, raw, context):
        context.cancellation.raise_if_cancelled()
        path = self._resolve(raw)
        if not path.is_dir():
            raise ValueError('The requested project folder does not exist')
        entries = list(islice(path.iterdir(), 501))
        names = sorted(item.name for item in entries[:500]
                       if not item.name.startswith('.') and item.name not in {'logs','data','artifacts','node_modules','__pycache__'})
        snapshot = {'path':str(path), 'entries':names, 'truncated':len(entries)>500, 'readme_sha256':''}
        excerpt = ''
        if not context.dry_run:
            readme = path / 'README.md'
            if readme.exists() or readme.is_symlink():
                readme = self._resolve(str(readme))
                if self._is_protected(readme) or not readme.is_file():
                    raise PermissionError('The project documentation is protected or unsupported')
                with readme.open('rb') as source:
                    content = source.read(16000)
                snapshot['readme_sha256'] = hashlib.sha256(content).hexdigest()
                text = content.decode('utf-8', errors='replace')
                if not contains_prohibited_secret(text):
                    excerpt = ' '.join(text.split())[:800]
        context.cancellation.raise_if_cancelled()
        return snapshot, excerpt

    def inspect_project(self, arguments, context):
        try:
            snapshot, excerpt = self._project_snapshot(arguments['path'], context)
        except (OSError, ValueError) as error:
            return _failure(context, 'project_inspection_denied', str(error))
        if context.dry_run:
            message = f'Dry run would inspect {snapshot["path"]}. Documentation contents were not read.'
        else:
            message = f'Inspected project folder {snapshot["path"]}. Items: ' + ', '.join(snapshot['entries'][:15]) + '.'
            message += (' README excerpt: ' + excerpt) if excerpt else ' No readable non-sensitive README excerpt was available.'
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'], message,
            (Evidence('project_snapshot', 'Bounded local project source snapshot', snapshot),), dry_run=context.dry_run)

    def verify_project_inspection(self, arguments, context, result):
        snapshot, _excerpt = self._project_snapshot(arguments['path'], context)
        matches = snapshot == result.evidence[0].data
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.PARTIAL,
            'The allowed project inventory and README snapshot match an independent read-back.',
            'filesystem.project_snapshot',
            (Evidence('project_reobserved', 'Project source snapshot independently read again', {'matches':matches},
                      source='filesystem.project_snapshot'),))

    def read_text(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            path = self._resolve(arguments["path"])
            if not path.is_file():
                return _failure(context, "not_file", "The requested path is not a file")
            max_chars = max(1, min(int(arguments.get("max_chars", 20_000)), 100_000))
            with path.open(encoding="utf-8") as source:
                content = source.read(max_chars)
            if context.dry_run:
                return successful_result(context.metadata["call_id"], context.metadata["tool_name"], "Dry run verified the file is readable.", (Evidence("dry_run", "File contents were not exposed", {"path": str(path), "characters": len(content)}),), dry_run=True)
            # Content is deliberately not placed in audit evidence; callers may
            # consume it through a separate trusted UI response channel.
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"], f"Read {len(content)} characters from {path.name}.", (Evidence("file_read", "Allow-listed text file was read", {"path": str(path), "characters": len(content)}),))
        except (OSError, UnicodeError, PermissionError) as error:
            return _failure(context, "read_failed", str(error))

    def write_text(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            path = self._resolve(arguments["path"])
            if self._is_protected(path):
                return _failure(context, "protected_target", "ASHER's runtime data cannot be overwritten through the file tool")
            if path.exists():
                return _failure(context, "overwrite_refused", "The destination already exists. Choose a new file; existing data was not replaced.")
            if not path.parent.is_dir():
                return _failure(context, "parent_missing", "Create the allowed parent directory first.")
            if context.dry_run:
                return successful_result(context.metadata["call_id"], context.metadata["tool_name"], "Dry run verified the requested file write.", (Evidence("dry_run", "No file was modified", {"path": str(path), "characters": len(arguments["content"])}),), dry_run=True)
            context.cancellation.raise_if_cancelled()
            path = self._resolve(arguments["path"])
            # Exclusive creation cannot replace a file that appeared after preview.
            with path.open("x", encoding="utf-8", newline="") as target:
                target.write(arguments["content"])
            if not path.is_file() or not self._text_matches(path, arguments["content"]):
                return _failure(context, "write_unverified", "The file write could not be verified")
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"], f"Created {path.name}.", (Evidence("file_hashless_match", "Written text was read back successfully", {"path": str(path), "characters": len(arguments["content"])}),))
        except (OSError, UnicodeError, PermissionError) as error:
            return _failure(context, "write_failed", str(error))

    def verify_written_text(self, arguments: dict[str, Any], context: ToolContext, result: ToolResult) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        path = self._resolve(arguments["path"])
        if self._is_protected(path):
            raise PermissionError("Protected runtime file")
        matches = path.is_file() and self._text_matches(path, arguments["content"])
        return VerificationResult(
            EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
            "The allowed file contains the exact requested text.", "filesystem.read_text",
            (Evidence("file_content_observed", "File contents compared with the approved text",
                      {"matches": matches}, source="filesystem.read_text"),),
            "File contents match the approved text." if matches else "File contents do not match the approved text.",
        )

    @staticmethod
    def _text_matches(path, content):
        expected = content.encode('utf-8')
        with path.open('rb') as source:
            return source.read(len(expected) + 1) == expected

    def delete(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            path = self._resolve(arguments["path"])
            if path in self.allowed_roots:
                return _failure(context, "root_delete_forbidden", "Deleting an allow-listed root is not permitted")
            if path.is_dir():
                return _failure(context, "directory_delete_forbidden", "Only individual files may be moved to the recycle bin")
            if self._is_protected(path):
                return _failure(context, "protected_target", "ASHER's runtime data cannot be deleted through the file tool")
            if not path.exists():
                return _failure(context, "not_found", "The requested file does not exist")
            if context.dry_run:
                return successful_result(context.metadata["call_id"], context.metadata["tool_name"], "Dry run verified the requested deletion.", (Evidence("dry_run", "No file was removed", {"path": str(path)}),), dry_run=True)
            try:
                from send2trash import send2trash  # type: ignore[import-not-found]
            except ImportError:
                return _failure(context, "recycle_bin_unavailable", "Safe recycle-bin integration is unavailable; file was not removed")
            send2trash(str(path))
            context.cancellation.raise_if_cancelled()
            if path.exists():
                return _failure(context, "delete_unverified", "The file still exists after the recycle-bin request")
            return successful_result(context.metadata["call_id"], context.metadata["tool_name"], f"Moved {path.name} to the recycle bin.", (Evidence("file_absent", "Target is no longer at the original path", {"path": str(path)}),))
        except (OSError, PermissionError) as error:
            return _failure(context, "delete_failed", str(error))

    def mkdir(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            path = self._resolve(arguments["path"])
            if path.exists() or not path.parent.is_dir():
                return _failure(context, "invalid_destination", "A new destination under an existing allowed directory is required.")
            if context.dry_run:
                return self._result(context, "Would create the folder.", (Evidence("dry_run", "No directory was created"),))
            context.cancellation.raise_if_cancelled()
            self._resolve(arguments["path"]).mkdir()
            return self._result(context, "Folder created.", (Evidence("directory_created", "Exclusive directory creation returned"),))
        except (OSError, PermissionError) as error:
            return _failure(context, "mkdir_failed", str(error))

    def _transfer_paths(self, arguments):
        source, destination = self._resolve(arguments["source"]), self._resolve(arguments["destination"])
        if self._is_protected(source) or self._is_protected(destination):
            raise PermissionError("ASHER runtime data cannot be transferred through the file tool")
        if not source.is_file() or source.stat().st_size > 64 * 1024 * 1024:
            raise PermissionError("A regular source file of at most 64 MiB is required")
        if destination.exists() or not destination.parent.is_dir():
            raise PermissionError("Destination must be new and its allowed parent must exist")
        return source, destination

    @staticmethod
    def _digest(path, context):
        digest, size = hashlib.sha256(), 0
        with path.open('rb') as stream:
            while chunk := stream.read(65536):
                context.cancellation.raise_if_cancelled()
                size += len(chunk)
                if size > 64 * 1024 * 1024:
                    raise OSError("File exceeds the bounded transfer limit")
                digest.update(chunk)
        return digest.hexdigest()

    def copy_file(self, arguments, context):
        try:
            source, destination = self._transfer_paths(arguments)
            if context.dry_run:
                return self._result(context, "Would copy the file without replacing data.", (Evidence("dry_run", "No file was copied"),))
            context.cancellation.raise_if_cancelled()
            source, destination = self._transfer_paths(arguments)
            with source.open('rb') as reader, destination.open('xb') as writer:
                size = 0
                while chunk := reader.read(65536):
                    context.cancellation.raise_if_cancelled()
                    size += len(chunk)
                    if size > 64 * 1024 * 1024:
                        raise OSError("File exceeds the bounded transfer limit")
                    writer.write(chunk)
            return self._result(context, "Copy dispatched to a new file.", (Evidence("file_copied", "Exclusive copy finished"),))
        except (OSError, PermissionError) as error:
            return _failure(context, "copy_failed", str(error))

    def move_file(self, arguments, context):
        try:
            source, destination = self._transfer_paths(arguments)
            if source.stat().st_dev != destination.parent.stat().st_dev:
                return _failure(context, "cross_volume_move_refused", "Cross-volume moves require a separate reviewed copy and recycle operation.")
            if context.dry_run:
                return self._result(context, "Would move the file without replacing data.", (Evidence("dry_run", "No file was moved"),))
            digest = self._digest(source, context)
            context.cancellation.raise_if_cancelled()
            source, destination = self._transfer_paths(arguments)
            if os.name == 'nt':
                # Windows rename fails atomically if the destination exists.
                source.rename(destination)
            else:
                # POSIX rename may overwrite; exclusive link + unlink does not.
                os.link(source, destination)
                source.unlink()
            return self._result(context, "File moved without destination replacement.",
                                (Evidence("file_moved", "Same-volume move returned", {"sha256": digest}),))
        except (OSError, PermissionError) as error:
            return _failure(context, "move_failed", str(error))

    @staticmethod
    def _result(context, message, evidence):
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'], message,
                                 evidence, dry_run=context.dry_run)

    def verify_directory(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        matches = self._resolve(arguments['path']).is_dir()
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
                                  "The requested new allowed directory exists.", "filesystem.is_dir",
                                  (Evidence("directory_observed", "Directory read back", {"exists": matches}, source="filesystem.is_dir"),))

    def verify_deleted(self, arguments, context, result):
        context.cancellation.raise_if_cancelled()
        absent = not self._resolve(arguments['path']).exists()
        return VerificationResult(EvidenceGrade.CONFIRMED if absent else EvidenceGrade.CONTRADICTED,
                                  "The recycled file is absent from its original allowed path.", "filesystem.exists",
                                  (Evidence("absence_observed", "Original path inspected after recycle request", {"absent": absent}, source="filesystem.exists"),))

    def verify_transfer(self, arguments, context, result):
        destination = self._resolve(arguments['destination'])
        source = self._resolve(arguments['source'])
        moved = context.metadata['tool_name'] == 'files.move'
        expected = next((item.data['sha256'] for item in result.evidence if item.kind == 'file_moved'), None) if moved else self._digest(source, context)
        matches = destination.is_file() and self._digest(destination, context) == expected and (not source.exists() if moved else True)
        return VerificationResult(EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
                                  "The destination contains the moved file and the source is absent." if moved else "The new copy matches the source file.",
                                  "filesystem.sha256", (Evidence("transfer_observed", "File bytes and source/destination state independently inspected",
                                  {"matches": matches}, source="filesystem.sha256"),))


def _failure(context: ToolContext, code: str, message: str) -> ToolResult:
    now = datetime.now(UTC)
    return ToolResult(call_id=context.metadata["call_id"], tool_name=context.metadata["tool_name"], success=False, status="failed", message=message, error_code=code, started_at=now, completed_at=now)
