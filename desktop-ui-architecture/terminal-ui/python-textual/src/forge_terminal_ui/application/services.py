from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from forge_terminal_ui.domain.models import (
    OperationKind,
    OperationResult,
    PreferencePlan,
    PreferenceTarget,
    PreferenceTargetState,
    PreferenceStatus,
)
from forge_terminal_ui.domain.ports import BackupStore, FileStore, PreferencesSource


START_MARKER = b"<!-- forge:terminal-ui:preferences:start -->"
END_MARKER = b"<!-- forge:terminal-ui:preferences:end -->"


class PreferenceError(Exception):
    """Base class for expected preference workflow failures."""


class SourceError(PreferenceError):
    """The source could not be read or was not usable."""


class PlanError(PreferenceError):
    """The target cannot be safely planned or has changed since planning."""


class WriteError(PreferenceError):
    """A sanctioned write failed."""


class RollbackError(PreferenceError):
    """A one-use rollback failed or was already consumed."""


@dataclass(frozen=True)
class ManagedSection:
    start: int
    end: int
    content: bytes


def build_managed_section(source: str) -> bytes:
    if not source or not source.strip():
        raise SourceError("The preferences source is missing or empty.")
    try:
        body = source.encode("utf-8").rstrip(b"\r\n")
    except UnicodeEncodeError as exc:
        raise SourceError("The preferences source is not valid UTF-8.") from exc
    return START_MARKER + b"\n" + body + b"\n" + END_MARKER + b"\n"


def find_managed_section(content: bytes) -> ManagedSection | None:
    pattern = re.compile(
        rb"(?ms)^"
        + re.escape(START_MARKER)
        + rb"[ \t]*\r?\n.*?^"
        + re.escape(END_MARKER)
        + rb"[ \t]*(?:\r?\n|$)"
    )
    matches = list(pattern.finditer(content))
    if len(matches) > 1:
        raise PlanError("The target contains more than one managed section.")
    start_present = START_MARKER in content
    end_present = END_MARKER in content
    if not matches and (start_present or end_present):
        raise PlanError("The target contains incomplete managed-section markers.")
    if not matches:
        return None
    match = matches[0]
    return ManagedSection(match.start(), match.end(), match.group(0))


def _replace_section(content: bytes, section: bytes) -> bytes:
    managed = find_managed_section(content)
    if managed is None:
        separator = b"" if not content or content.endswith((b"\n", b"\r")) else b"\n"
        return content + separator + section
    return content[: managed.start] + section + content[managed.end :]


def _remove_section(content: bytes) -> bytes:
    managed = find_managed_section(content)
    if managed is None:
        return content
    return content[: managed.start] + content[managed.end :]


def _preview(before: bytes, after: bytes, target: PreferenceTarget) -> str:
    try:
        before_text = before.decode("utf-8").splitlines(keepends=True)
        after_text = after.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError as exc:
        raise PlanError(f"Target {target.path} is not valid UTF-8.") from exc
    diff = difflib.unified_diff(
        before_text,
        after_text,
        fromfile=f"{target.path} (current)",
        tofile=f"{target.path} (planned)",
    )
    rendered = "".join(diff)
    return rendered or "No changes required."


class PreferenceService:
    """Plan and apply marked-section operations behind infrastructure ports."""

    def __init__(
        self,
        source: PreferencesSource,
        files: FileStore,
        backups: BackupStore,
    ) -> None:
        self._source = source
        self._files = files
        self._backups = backups
        self._used_backups: set[str] = set()

    def inspect(self, target: PreferenceTarget) -> PreferenceTargetState:
        try:
            current = self._files.read(target.path) or b""
            managed = find_managed_section(current)
            if managed is None:
                return PreferenceTargetState(target, PreferenceStatus.NOT_SYNCED)
            source = self._read_source()
            expected = build_managed_section(source)
            status = (
                PreferenceStatus.SYNCED
                if managed.content == expected
                else PreferenceStatus.DRIFTED
            )
            return PreferenceTargetState(target, status)
        except PreferenceError as exc:
            return PreferenceTargetState(target, PreferenceStatus.ERROR, str(exc))
        except OSError as exc:
            return PreferenceTargetState(target, PreferenceStatus.ERROR, str(exc))

    def inspect_all(self, targets: tuple[PreferenceTarget, ...]) -> tuple[PreferenceTargetState, ...]:
        return tuple(self.inspect(target) for target in targets)

    def plan_sync(self, target: PreferenceTarget) -> PreferencePlan:
        source = self._read_source()
        managed_section = build_managed_section(source)
        before, before_exists = self._read_target(target)
        after = _replace_section(before, managed_section)
        return PreferencePlan(
            target=target,
            operation=OperationKind.SYNC,
            before=before,
            after=after,
            preview=_preview(before, after, target),
            source=source,
            is_noop=before == after,
            before_exists=before_exists,
            after_exists=True,
        )

    def plan_remove(self, target: PreferenceTarget) -> PreferencePlan:
        before, before_exists = self._read_target(target)
        after = _remove_section(before)
        return PreferencePlan(
            target=target,
            operation=OperationKind.REMOVE,
            before=before,
            after=after,
            preview=_preview(before, after, target),
            source=None,
            is_noop=before == after,
            before_exists=before_exists,
            after_exists=before_exists,
        )

    def apply(self, plan: PreferencePlan) -> OperationResult:
        current, current_exists = self._read_target(plan.target)
        if current_exists != plan.before_exists or current != plan.before:
            raise PlanError("The target changed after the preview was created.")
        if plan.is_noop:
            return OperationResult(
                target=plan.target,
                operation=plan.operation,
                message="No changes were required.",
                changed=False,
                backup_id=None,
                rollback_available=False,
                before=plan.before,
                after=plan.after,
                before_exists=plan.before_exists,
                after_exists=plan.after_exists,
            )
        try:
            backup_id = self._backups.create(plan.target, plan.before)
            self._files.write(plan.target.path, plan.after)
        except OSError as exc:
            raise WriteError(f"Could not write {plan.target.path}: {exc}") from exc
        return OperationResult(
            target=plan.target,
            operation=plan.operation,
            message=f"{plan.operation.value.title()} applied to {plan.target.agent_name}.",
            changed=True,
            backup_id=backup_id,
            rollback_available=True,
            before=plan.before,
            after=plan.after,
            before_exists=plan.before_exists,
            after_exists=plan.after_exists,
        )

    def rollback(self, result: OperationResult) -> OperationResult:
        backup_id = result.backup_id
        if not backup_id or not result.rollback_available or backup_id in self._used_backups:
            raise RollbackError("This operation has no available rollback.")
        self._used_backups.add(backup_id)
        try:
            current, current_exists = self._read_target(result.target)
            if current_exists != result.after_exists or current != result.after:
                raise RollbackError("The target changed after the operation completed.")
            original = self._backups.read(backup_id)
            if result.before_exists:
                self._files.write(result.target.path, original)
            else:
                self._files.delete(result.target.path)
        except (KeyError, OSError) as exc:
            raise RollbackError(f"Could not restore {result.target.path}: {exc}") from exc
        return OperationResult(
            target=result.target,
            operation=result.operation,
            message=f"Rollback restored {result.target.agent_name}.",
            changed=True,
            backup_id=backup_id,
            rollback_available=False,
            before=result.before,
            after=result.after,
            before_exists=result.before_exists,
            after_exists=result.after_exists,
        )

    def _read_source(self) -> str:
        try:
            source = self._source.read()
        except OSError as exc:
            raise SourceError(f"Could not read the preferences source: {exc}") from exc
        if not source or not source.strip():
            raise SourceError("The preferences source is missing or empty.")
        return source

    def _read_target(self, target: PreferenceTarget) -> tuple[bytes, bool]:
        try:
            content = self._files.read(target.path)
            return content or b"", content is not None
        except OSError as exc:
            raise PlanError(f"Could not read {target.path}: {exc}") from exc
