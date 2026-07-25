from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from forge_terminal_ui.application.services import PreferenceService, build_managed_section
from forge_terminal_ui.domain.models import (
    DependencyKind,
    DependencyRecord,
    DependencyScope,
    DependencyStatus,
    PreferenceTarget,
)
from forge_terminal_ui.domain.ports import BackupStore, DependencyProvider, FileStore, PreferencesSource

from .adapters import (
    FileBackupStore,
    FilePreferencesSource,
    FixtureDependencyProvider,
    HostDependencyProvider,
    LocalFileStore,
    MemoryBackupStore,
    MemoryFileStore,
    PackagePreferencesSource,
    StaticPreferencesSource,
)
from .registry import configured_targets


PREFERENCES_SOURCE = """# Shared terminal preferences

- Keep changes focused.
- Run the narrowest relevant verification before delivery.
"""

DEFAULT_SOURCE_PATH = Path(__file__).resolve().parents[3] / "agents-md" / "preferences.md"


@dataclass(frozen=True)
class FixtureEnvironment:
    source: PreferencesSource
    files: FileStore
    backups: BackupStore
    dependencies: DependencyProvider
    service: PreferenceService
    targets: tuple[PreferenceTarget, ...]


def fixture_dependencies() -> tuple[DependencyRecord, ...]:
    return (
        DependencyRecord(
            "git", DependencyKind.BINARY, DependencyScope.REQUIRED, "2.47.0", "2.40", DependencyStatus.INSTALLED
        ),
        DependencyRecord(
            "python", DependencyKind.BINARY, DependencyScope.REQUIRED, "3.14.6", "3.11", DependencyStatus.INSTALLED
        ),
        DependencyRecord(
            "textual", DependencyKind.PIP, DependencyScope.REQUIRED, "6.6.0", "6.6.0", DependencyStatus.INSTALLED
        ),
        DependencyRecord(
            "uv", DependencyKind.BINARY, DependencyScope.OPTIONAL, "0.8.0", "0.9.0", DependencyStatus.BELOW_MIN
        ),
        DependencyRecord(
            "podman", DependencyKind.BINARY, DependencyScope.OPTIONAL, None, "5.0", DependencyStatus.NOT_FOUND
        ),
    )


def fixture_environment() -> FixtureEnvironment:
    targets = configured_targets()
    source = StaticPreferencesSource(PREFERENCES_SOURCE)
    claude_content = (
        b"# Existing Claude guidance\n\n"
        + build_managed_section(PREFERENCES_SOURCE)
        + b"\nUnrelated Claude content stays here.\n"
    )
    opencode_content = (
        b"# Existing OpenCode guidance\n\n"
        + build_managed_section("# Old terminal preferences\n\n- This content has drifted.\n")
        + b"\nUnrelated OpenCode content stays here.\n"
    )
    files = MemoryFileStore(
        {
            targets[0].path: claude_content,
            targets[1].path: opencode_content,
        }
    )
    backups = MemoryBackupStore()
    dependencies = FixtureDependencyProvider(fixture_dependencies())
    service = PreferenceService(source, files, backups)
    return FixtureEnvironment(source, files, backups, dependencies, service, targets)


def real_environment(
    source_path: Path | None = None,
    backup_root: Path = Path("~/.cache/forge-terminal-ui/backups"),
) -> FixtureEnvironment:
    """Build the explicit host-backed environment without changing defaults."""
    targets = configured_targets()
    source = (
        FilePreferencesSource(source_path)
        if source_path is not None
        else FilePreferencesSource(DEFAULT_SOURCE_PATH)
        if DEFAULT_SOURCE_PATH.is_file()
        else PackagePreferencesSource()
    )
    files = LocalFileStore()
    backups = FileBackupStore(backup_root)
    dependencies = HostDependencyProvider()
    service = PreferenceService(source, files, backups)
    return FixtureEnvironment(source, files, backups, dependencies, service, targets)
