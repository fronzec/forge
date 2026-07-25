from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from forge_terminal_ui.domain.models import (
    DependencyRecord,
    OperationKind,
    OperationResult,
    PreferencePlan,
    PreferenceTarget,
    PreferenceTargetState,
    Tab,
)


class LayoutMode(str, Enum):
    NORMAL = "normal"
    COMPACT = "compact"
    SHORT = "short"
    MINIMAL = "minimal"


def layout_mode(width: int, height: int) -> LayoutMode:
    """Choose a safe rendering mode for any terminal dimensions."""
    if width <= 10 or height <= 5:
        return LayoutMode.MINIMAL
    if height <= 12:
        return LayoutMode.SHORT
    if width <= 48:
        return LayoutMode.COMPACT
    return LayoutMode.NORMAL


def clamp_cursor(cursor: int, row_count: int) -> int:
    if row_count <= 0:
        return 0
    return max(0, min(cursor, row_count - 1))


def move_cursor(cursor: int, delta: int, row_count: int) -> int:
    return clamp_cursor(cursor + delta, row_count)


@dataclass(frozen=True)
class AppState:
    active_tab: Tab = Tab.DEPENDENCIES
    width: int = 80
    height: int = 24
    dependencies: tuple[DependencyRecord, ...] = ()
    preference_states: tuple[PreferenceTargetState, ...] = ()
    dependency_cursor: int = 0
    preference_cursor: int = 0
    row_scroll: int = 0
    detail_scroll: int = 0
    selected_target_id: str = "claude-code"
    dependencies_loading: bool = False
    preferences_loading: bool = False
    pending_plan: PreferencePlan | None = None
    pending_operation: OperationKind | None = None
    confirmation: bool = False
    last_result: OperationResult | None = None
    rollback_available: bool = False
    error: str | None = None
    error_area: str | None = None
    warnings: tuple[str, ...] = ()
    notice: str | None = None
    operation_in_flight: bool = False
    generation: int = 0

    @property
    def layout(self) -> LayoutMode:
        return layout_mode(self.width, self.height)

    @property
    def selected_dependency(self) -> DependencyRecord | None:
        if not self.dependencies:
            return None
        return self.dependencies[clamp_cursor(self.dependency_cursor, len(self.dependencies))]

    @property
    def selected_preference(self) -> PreferenceTargetState | None:
        if not self.preference_states:
            return None
        return self.preference_states[
            clamp_cursor(self.preference_cursor, len(self.preference_states))
        ]

    def with_cursor(self, cursor: int) -> AppState:
        if self.active_tab is Tab.DEPENDENCIES:
            return replace(self, dependency_cursor=clamp_cursor(cursor, len(self.dependencies)))
        selected = self.preference_states[clamp_cursor(cursor, len(self.preference_states))]
        return replace(
            self,
            preference_cursor=clamp_cursor(cursor, len(self.preference_states)),
            selected_target_id=selected.target.target_id,
        )
