from __future__ import annotations

import os
import importlib.metadata
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from importlib.resources import files as resource_files
from pathlib import Path
from typing import Mapping, Sequence

from forge_terminal_ui.domain.models import (
    DependencyKind,
    DependencyRecord,
    DependencyScope,
    DependencyStatus,
    PreferenceTarget,
)


class StaticPreferencesSource:
    def __init__(self, content: str | None) -> None:
        self.content = content

    def read(self) -> str:
        if self.content is None:
            raise OSError("source file is unavailable")
        return self.content


class FilePreferencesSource:
    def __init__(self, path: Path) -> None:
        self.path = path.expanduser()

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8")


class PackagePreferencesSource:
    def read(self) -> str:
        return resource_files("forge_terminal_ui.data").joinpath("preferences.md").read_text(
            encoding="utf-8"
        )


class MemoryFileStore:
    def __init__(
        self,
        files: Mapping[Path, bytes] | None = None,
        *,
        fail_reads: set[Path] | None = None,
        fail_writes: set[Path] | None = None,
    ) -> None:
        self.files = {Path(path): content for path, content in (files or {}).items()}
        self.fail_reads = set(fail_reads or set())
        self.fail_writes = set(fail_writes or set())

    def read(self, path: Path) -> bytes | None:
        path = Path(path)
        if path in self.fail_reads:
            raise OSError("simulated read failure")
        return self.files.get(path)

    def write(self, path: Path, content: bytes) -> None:
        path = Path(path)
        if path in self.fail_writes:
            raise OSError("simulated write failure")
        self.files[path] = content

    def delete(self, path: Path) -> None:
        path = Path(path)
        if path in self.fail_writes:
            raise OSError("simulated delete failure")
        self.files.pop(path, None)


class LocalFileStore:
    def read(self, path: Path) -> bytes | None:
        path = Path(path).expanduser()
        if not path.exists():
            return None
        return path.read_bytes()

    def write(self, path: Path, content: bytes) -> None:
        path = Path(path).expanduser()
        destination = path.resolve() if path.is_symlink() else path
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary_path = Path(temporary.name)
            os.replace(temporary_path, destination)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    def delete(self, path: Path) -> None:
        path = Path(path).expanduser()
        destination = path.resolve() if path.is_symlink() else path
        if destination.exists() or destination.is_symlink():
            destination.unlink()


class MemoryBackupStore:
    def __init__(self, *, fail_reads: set[str] | None = None) -> None:
        self.backups: dict[str, bytes] = {}
        self.fail_reads = set(fail_reads or set())

    def create(self, target: PreferenceTarget, content: bytes) -> str:
        backup_id = f"memory-{len(self.backups) + 1}"
        self.backups[backup_id] = content
        return backup_id

    def read(self, backup_id: str) -> bytes:
        if backup_id in self.fail_reads:
            raise OSError("simulated backup read failure")
        return self.backups[backup_id]


class FileBackupStore:
    def __init__(self, root: Path) -> None:
        self.root = root.expanduser()

    def create(self, target: PreferenceTarget, content: bytes) -> str:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)
        backup_id = uuid.uuid4().hex
        backup_path = self.root / f"{backup_id}.bak"
        backup_path.write_bytes(content)
        backup_path.chmod(0o600)
        return backup_id

    def read(self, backup_id: str) -> bytes:
        return (self.root / f"{backup_id}.bak").read_bytes()


class FixtureDependencyProvider:
    def __init__(self, records: Sequence[DependencyRecord]) -> None:
        self.records = tuple(records)

    def load(self) -> tuple[DependencyRecord, ...]:
        return self.records


class HostDependencyProvider:
    """Small host adapter used only when explicit filesystem mode is selected."""

    _SPECS = (
        ("git", DependencyKind.BINARY, DependencyScope.REQUIRED, "2.40", "git"),
        ("python", DependencyKind.BINARY, DependencyScope.REQUIRED, "3.11", sys.executable),
        ("textual", DependencyKind.PIP, DependencyScope.REQUIRED, "6.6.0", "textual"),
        ("uv", DependencyKind.BINARY, DependencyScope.OPTIONAL, "0.9", "uv"),
        ("podman", DependencyKind.BINARY, DependencyScope.OPTIONAL, "5.0", "podman"),
    )

    def load(self) -> tuple[DependencyRecord, ...]:
        records: list[DependencyRecord] = []
        for name, kind, scope, minimum, lookup in self._SPECS:
            detected = self._detect(kind, lookup)
            if detected is None:
                status = DependencyStatus.NOT_FOUND
            elif self._version_tuple(detected) < self._version_tuple(minimum):
                status = DependencyStatus.BELOW_MIN
            else:
                status = DependencyStatus.INSTALLED
            records.append(
                DependencyRecord(name, kind, scope, detected, minimum, status)
            )
        return tuple(records)

    @staticmethod
    def _detect(kind: DependencyKind, lookup: str) -> str | None:
        if kind is DependencyKind.PIP:
            try:
                return importlib.metadata.version(lookup)
            except importlib.metadata.PackageNotFoundError:
                return None
        executable = lookup if Path(lookup).is_file() else shutil.which(lookup)
        if executable is None:
            return None
        try:
            completed = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        match = re.search(r"\d+(?:\.\d+)+", completed.stdout + completed.stderr)
        return match.group(0) if match else None

    @staticmethod
    def _version_tuple(version: str) -> tuple[int, ...]:
        return tuple(int(part) for part in re.findall(r"\d+", version))
