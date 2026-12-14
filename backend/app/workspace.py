import hashlib
import hmac
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any


class WorkspaceService:
    """Bounded, local-only file access rooted inside one user-selected workspace."""

    max_file_bytes = 1_000_000
    max_results = 200
    max_depth = 4

    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative_path: str, *, allow_root: bool = False) -> Path:
        if not isinstance(relative_path, str) or not relative_path.strip():
            if allow_root:
                return self.root
            raise ValueError("Choose a file path inside the workspace.")
        candidate = Path(relative_path)
        if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
            raise ValueError("Workspace paths must stay inside the selected folder.")
        target = self.root.joinpath(candidate)
        current = self.root
        for part in candidate.parts:
            if part in ("", "."):
                continue
            current = current / part
            if current.is_symlink():
                raise ValueError("Symbolic links are not allowed in the workspace.")
        resolved = target.resolve(strict=False)
        if resolved != self.root and self.root not in resolved.parents:
            raise ValueError("Workspace paths must stay inside the selected folder.")
        return resolved

    def list_files(self, relative_dir: str = ".") -> dict[str, Any]:
        folder = self._resolve(relative_dir, allow_root=True)
        if not folder.exists() or not folder.is_dir():
            raise ValueError("That workspace folder does not exist.")
        items = []
        for path in sorted(folder.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))[: self.max_results]:
            if path.is_symlink():
                continue
            items.append({
                "name": path.name,
                "path": path.relative_to(self.root).as_posix(),
                "kind": "folder" if path.is_dir() else "file",
                "size": path.stat().st_size if path.is_file() else None,
            })
        return {"root": str(self.root), "directory": relative_dir or ".", "files": items}

    def read_file(self, relative_path: str) -> dict[str, Any]:
        path = self._resolve(relative_path)
        if not path.exists() or not path.is_file():
            raise ValueError("The requested workspace file was not found.")
        if path.stat().st_size > self.max_file_bytes:
            raise ValueError("This file is larger than the 1 MB workspace reading limit.")
        try:
            raw = path.read_bytes()
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Only UTF-8 text files can be read by Nexus.") from exc
        digest = hashlib.sha256(raw).hexdigest()
        return {"path": path.relative_to(self.root).as_posix(), "content": content, "sha256": digest}

    def search_files(self, query: str, relative_dir: str = ".") -> dict[str, Any]:
        needle = query.strip().casefold()
        if not needle:
            raise ValueError("Enter text to search for.")
        folder = self._resolve(relative_dir, allow_root=True)
        if not folder.exists() or not folder.is_dir():
            raise ValueError("That workspace folder does not exist.")
        matches = []
        for path in folder.rglob("*"):
            if len(matches) >= self.max_results:
                break
            if path.is_symlink() or not path.is_file():
                continue
            try:
                relative = path.relative_to(folder)
                if len(relative.parts) > self.max_depth or path.stat().st_size > self.max_file_bytes:
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError, ValueError):
                continue
            if needle in text.casefold() or needle in path.name.casefold():
                matches.append({"path": path.relative_to(self.root).as_posix(), "name": path.name})
        return {"query": query, "matches": matches}

    def create_file(self, relative_path: str, content: str) -> dict[str, Any]:
        if len(content.encode("utf-8")) > self.max_file_bytes:
            raise ValueError("New workspace files are limited to 1 MB.")
        path = self._resolve(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Re-resolve after directory creation, then use exclusive creation to avoid overwrites.
        path = self._resolve(relative_path)
        with path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(content)
        return {"created": True, "path": path.relative_to(self.root).as_posix()}


    def create_folder(self, relative_path: str) -> dict[str, Any]:
        path = self._resolve(relative_path)
        path.mkdir(parents=True, exist_ok=False)
        return {"created": True, "path": path.relative_to(self.root).as_posix()}

    def write_file(self, relative_path: str, content: str, expected_sha256: str) -> dict[str, Any]:
        if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
            raise ValueError("A current file hash is required before editing an existing file.")
        if len(content.encode("utf-8")) > self.max_file_bytes:
            raise ValueError("Edited workspace files are limited to 1 MB.")
        path = self._resolve(relative_path)
        if not path.exists() or not path.is_file():
            raise ValueError("The requested workspace file does not exist.")
        current = path.read_bytes()
        try:
            current.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Only UTF-8 text files can be edited by Nexus.") from exc
        current_hash = hashlib.sha256(current).hexdigest()
        if not hmac.compare_digest(current_hash, expected_sha256):
            raise ValueError("The file changed since it was read. Read it again before editing.")
        descriptor, temporary_name = tempfile.mkstemp(prefix=".nexus-edit-", dir=str(path.parent))
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            # Re-check the expected version immediately before the atomic replacement.
            latest_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if not hashlib.compare_digest(latest_hash, expected_sha256):
                raise ValueError("The file changed while the edit was being prepared. No changes were saved.")
            os.replace(temporary_name, path)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
        return {"updated": True, "path": path.relative_to(self.root).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def move_file(self, source_path: str, destination_path: str) -> dict[str, Any]:
        source = self._resolve(source_path)
        destination = self._resolve(destination_path)
        if not source.exists() or not source.is_file():
            raise ValueError("Only existing files can be moved by this tool.")
        if source.stat().st_size > 100_000_000:
            raise ValueError("Files larger than 100 MB cannot be moved by this tool.")
        if destination.exists():
            raise FileExistsError("The destination already exists; Nexus will not overwrite it.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = self._resolve(source_path)
        destination = self._resolve(destination_path)
        if destination.exists():
            raise FileExistsError("The destination already exists; Nexus will not overwrite it.")
        try:
            with source.open("rb") as input_file, destination.open("xb") as output_file:
                shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
            source.unlink()
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"moved": True, "source": source_path, "destination": destination_path}
