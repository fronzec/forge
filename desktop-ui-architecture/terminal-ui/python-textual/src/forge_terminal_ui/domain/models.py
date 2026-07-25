from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class Tab(str, Enum):
    DEPENDENCIES = "Dependencies"
    PREFERENCES = "My preferences"


class DependencyKind(str, Enum):
    BINARY = "binary"
    PIP = "pip"


class DependencyScope(str, Enum):
    REQUIRED = "Required"
    OPTIONAL = "Optional"


class DependencyStatus(str, Enum):
    INSTALLED = "Installed"
    BELOW_MIN = "BelowMin"
    NOT_FOUND = "NotFound"

    @property
    def display(self) -> str:
        glyph = {
            self.INSTALLED: "=",
            self.BELOW_MIN: "~",
            self.NOT_FOUND: "x",
        }[self]
        return f"{glyph} {self.value}"


class PreferenceStatus(str, Enum):
    NOT_SYNCED = "Not synced"
    SYNCED = "Synced"
    DRIFTED = "Drifted"
    ERROR = "Error"
    NA = "N/A"

    @property
    def display(self) -> str:
        glyph = {
            self.NOT_SYNCED: "○",
            self.SYNCED: "=",
            self.DRIFTED: "~",
            self.ERROR: "x",
            self.NA: ".",
        }[self]
        return f"{glyph} {self.value}"


class OperationKind(str, Enum):
    SYNC = "sync"
    REMOVE = "remove"


@dataclass(frozen=True)
class DependencyRecord:
    name: str
    kind: DependencyKind
    scope: DependencyScope
    detected: str | None
    minimum: str | None
    status: DependencyStatus


@dataclass(frozen=True)
class PreferenceTarget:
    target_id: str
    agent_name: str
    path: Path


@dataclass(frozen=True)
class PreferenceTargetState:
    target: PreferenceTarget
    status: PreferenceStatus
    error: str | None = None


@dataclass(frozen=True)
class PreferencePlan:
    target: PreferenceTarget
    operation: OperationKind
    before: bytes
    after: bytes
    preview: str
    source: str | None
    is_noop: bool = False
    before_exists: bool = True
    after_exists: bool = True


@dataclass(frozen=True)
class OperationResult:
    target: PreferenceTarget
    operation: OperationKind
    message: str
    changed: bool
    backup_id: str | None
    rollback_available: bool
    before: bytes = b""
    after: bytes = b""
    before_exists: bool = True
    after_exists: bool = True
