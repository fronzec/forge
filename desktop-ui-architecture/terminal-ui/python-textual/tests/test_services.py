from __future__ import annotations

import stat
from pathlib import Path

import pytest

from forge_terminal_ui.application.services import (
    PlanError,
    PreferenceService,
    RollbackError,
    SourceError,
    WriteError,
    build_managed_section,
)
from forge_terminal_ui.domain.models import (
    DependencyStatus,
    OperationKind,
    PreferenceStatus,
    PreferenceTarget,
)
from forge_terminal_ui.infrastructure.adapters import (
    FileBackupStore,
    HostDependencyProvider,
    LocalFileStore,
    MemoryBackupStore,
    MemoryFileStore,
    StaticPreferencesSource,
)
import forge_terminal_ui.infrastructure.fixtures as fixture_module
from forge_terminal_ui.infrastructure.fixtures import (
    DEFAULT_SOURCE_PATH,
    PREFERENCES_SOURCE,
    fixture_environment,
    real_environment,
)
from forge_terminal_ui.infrastructure.registry import configured_targets


def test_fixture_statuses_distinguish_synced_and_drifted_targets() -> None:
    environment = fixture_environment()

    states = environment.service.inspect_all(environment.targets)

    assert [state.status for state in states] == [PreferenceStatus.SYNCED, PreferenceStatus.DRIFTED]


def test_status_vocabulary_contains_every_required_dependency_and_target_state() -> None:
    assert [status.display for status in DependencyStatus] == [
        "= Installed",
        "~ BelowMin",
        "x NotFound",
    ]
    assert [status.display for status in PreferenceStatus] == [
        "○ Not synced",
        "= Synced",
        "~ Drifted",
        "x Error",
        ". N/A",
    ]


def test_missing_target_is_not_synced_and_missing_source_is_an_error_only_when_needed() -> None:
    environment = fixture_environment()
    target = environment.targets[0]
    del environment.files.files[target.path]
    assert environment.service.inspect(target).status is PreferenceStatus.NOT_SYNCED

    environment = fixture_environment()
    environment.source.content = None
    assert environment.service.inspect(environment.targets[0]).status is PreferenceStatus.ERROR


def test_host_dependency_adapter_keeps_registry_order_and_status_shape() -> None:
    records = HostDependencyProvider().load()

    assert [record.name for record in records] == ["git", "python", "textual", "uv", "podman"]
    assert all(record.status.display for record in records)


def test_real_environment_uses_the_versioned_reference_source() -> None:
    environment = real_environment()

    assert environment.source.path == DEFAULT_SOURCE_PATH
    assert environment.source.read() == PREFERENCES_SOURCE


def test_sync_preview_preserves_unrelated_content_and_supports_one_use_rollback() -> None:
    environment = fixture_environment()
    target = environment.targets[1]
    before = environment.files.read(target.path)
    assert before is not None

    plan = environment.service.plan_sync(target)
    assert plan.operation is OperationKind.SYNC
    assert "---" in plan.preview
    assert b"Unrelated OpenCode content stays here." in plan.after

    result = environment.service.apply(plan)
    assert result.changed is True
    assert result.rollback_available is True
    assert environment.files.read(target.path) == plan.after
    assert len(environment.backups.backups) == 1

    rolled_back = environment.service.rollback(result)
    assert rolled_back.rollback_available is False
    assert environment.files.read(target.path) == before

    with pytest.raises(RollbackError):
        environment.service.rollback(result)


def test_remove_preview_only_removes_the_managed_section() -> None:
    environment = fixture_environment()
    target = environment.targets[0]
    before = environment.files.read(target.path)
    assert before is not None

    plan = environment.service.plan_remove(target)
    result = environment.service.apply(plan)
    after = environment.files.read(target.path)

    assert result.changed is True
    assert after is not None
    assert b"forge:terminal-ui:preferences" not in after
    assert b"# Existing Claude guidance" in after
    assert b"Unrelated Claude content stays here." in after
    assert before != after


@pytest.mark.parametrize("source", [None, "", " \n\t"])
def test_sync_rejects_missing_or_empty_source(source: str | None) -> None:
    environment = fixture_environment()
    environment.source.content = source

    with pytest.raises(SourceError):
        environment.service.plan_sync(environment.targets[0])


def test_plan_rejects_target_changes_after_preview() -> None:
    environment = fixture_environment()
    target = environment.targets[1]
    plan = environment.service.plan_sync(target)
    environment.files.write(target.path, b"changed by another process")

    with pytest.raises(PlanError, match="changed"):
        environment.service.apply(plan)


def test_failed_write_is_reported_and_does_not_claim_success() -> None:
    environment = fixture_environment()
    target = environment.targets[1]
    environment.files.fail_writes.add(target.path)

    with pytest.raises(WriteError):
        environment.service.apply(environment.service.plan_sync(target))


def test_failed_rollback_is_not_reported_as_restored_and_is_single_use() -> None:
    environment = fixture_environment()
    target = environment.targets[1]
    result = environment.service.apply(environment.service.plan_sync(target))
    environment.files.fail_writes.add(target.path)

    with pytest.raises(RollbackError):
        environment.service.rollback(result)
    with pytest.raises(RollbackError):
        environment.service.rollback(result)


def test_unrelated_bytes_survive_section_removal() -> None:
    target = configured_targets()[0]
    source = StaticPreferencesSource(PREFERENCES_SOURCE)
    section = build_managed_section(PREFERENCES_SOURCE)
    prefix = b"prefix\r\n"
    suffix = b"suffix\r\n"
    files = MemoryFileStore({target.path: prefix + section + suffix})
    service = PreferenceService(source, files, MemoryBackupStore())

    plan = service.plan_remove(target)

    assert plan.after == prefix + suffix


def test_local_filesystem_and_file_backup_adapters_restore_original_bytes(tmp_path: Path) -> None:
    target = PreferenceTarget("local", "Local agent", tmp_path / "target.md")
    source = StaticPreferencesSource(PREFERENCES_SOURCE)
    files = LocalFileStore()
    backups = FileBackupStore(tmp_path / "backups")
    original = b"unrelated header\r\n"
    files.write(target.path, original)
    service = PreferenceService(source, files, backups)

    result = service.apply(service.plan_sync(target))

    assert result.backup_id is not None
    assert list((tmp_path / "backups").glob("*.bak"))
    service.rollback(result)
    assert files.read(target.path) == original
    backup_path = next((tmp_path / "backups").glob("*.bak"))
    assert stat.S_IMODE((tmp_path / "backups").stat().st_mode) == 0o700
    assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600


def test_rollback_of_a_created_target_restores_nonexistence() -> None:
    environment = fixture_environment()
    target = environment.targets[0]
    del environment.files.files[target.path]

    result = environment.service.apply(environment.service.plan_sync(target))
    assert environment.files.read(target.path) is not None

    environment.service.rollback(result)

    assert environment.files.read(target.path) is None


def test_rollback_rejects_external_changes_after_apply() -> None:
    environment = fixture_environment()
    target = environment.targets[1]
    result = environment.service.apply(environment.service.plan_sync(target))
    environment.files.write(target.path, b"changed after the operation")

    with pytest.raises(RollbackError, match="changed"):
        environment.service.rollback(result)


def test_broken_symlink_rollback_preserves_the_link_and_removes_created_destination(
    tmp_path: Path,
) -> None:
    target = PreferenceTarget("local", "Local agent", tmp_path / "target.md")
    destination = tmp_path / "destination.md"
    target.path.symlink_to(destination)
    files = LocalFileStore()
    service = PreferenceService(
        StaticPreferencesSource(PREFERENCES_SOURCE),
        files,
        FileBackupStore(tmp_path / "backups"),
    )

    result = service.apply(service.plan_sync(target))
    assert target.path.is_symlink()
    assert destination.exists()

    service.rollback(result)

    assert target.path.is_symlink()
    assert not destination.exists()


def test_installed_mode_falls_back_to_packaged_reference_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fixture_module, "DEFAULT_SOURCE_PATH", tmp_path / "missing" / "preferences.md")

    environment = real_environment()

    assert environment.source.read() == PREFERENCES_SOURCE
