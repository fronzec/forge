from __future__ import annotations

from pathlib import Path
from typing import Protocol, Sequence

from .models import DependencyRecord, PreferenceTarget


class PreferencesSource(Protocol):
    def read(self) -> str:
        """Read the source at operation time."""


class FileStore(Protocol):
    def read(self, path: Path) -> bytes | None:
        """Return file bytes, or None when the target does not exist."""

    def write(self, path: Path, content: bytes) -> None:
        """Write through the sanctioned filesystem boundary."""

    def delete(self, path: Path) -> None:
        """Delete a target through the sanctioned filesystem boundary."""


class BackupStore(Protocol):
    def create(self, target: PreferenceTarget, content: bytes) -> str:
        """Persist a backup and return its opaque identifier."""

    def read(self, backup_id: str) -> bytes:
        """Read a previously created backup."""


class DependencyProvider(Protocol):
    def load(self) -> Sequence[DependencyRecord]:
        """Load dependency checks in deterministic registry order."""
