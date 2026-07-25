from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.events import Resize
from textual.widgets import DataTable, Label, Static

from forge_terminal_ui.application.services import PreferenceError, PreferenceService
from forge_terminal_ui.domain.models import (
    DependencyRecord,
    DependencyStatus,
    OperationKind,
    OperationResult,
    PreferencePlan,
    PreferenceStatus,
    PreferenceTarget,
    PreferenceTargetState,
    Tab,
)
from forge_terminal_ui.infrastructure.fixtures import (
    FixtureEnvironment,
    fixture_environment,
    real_environment,
)
from forge_terminal_ui.ui.messages import (
    AsyncFailure,
    DependenciesLoaded,
    OperationApplied,
    PlanReady,
    PreferencesLoaded,
    RollbackApplied,
)
from forge_terminal_ui.ui.state import AppState, LayoutMode, clamp_cursor, move_cursor
from forge_terminal_ui.ui.widgets import ConfirmationPrompt, StatusBar, TabBar


class TerminalUIApp(App[None]):
    """Two-tab terminal application with fixture-backed operations."""

    TITLE = "Terminal UI"
    CSS_PATH = "styles.tcss"

    BINDINGS = [
        Binding("left", "previous_tab", "Previous tab", show=False, priority=True),
        Binding("right", "next_tab", "Next tab", show=False, priority=True),
        Binding("up", "move_up", "Move up", show=False, priority=True),
        Binding("down", "move_down", "Move down", show=False, priority=True),
        Binding("pageup", "page_up", "Page up", show=False, priority=True),
        Binding("pagedown", "page_down", "Page down", show=False, priority=True),
        Binding("enter", "confirm_or_open", "Open / confirm", show=False, priority=True),
        Binding("r", "refresh", "Refresh", show=False, priority=True),
        Binding("s", "prepare_sync", "Sync", show=False, priority=True),
        Binding("x", "prepare_remove", "Remove", show=False, priority=True),
        Binding("y", "confirm_or_open", "Confirm", show=False, priority=True),
        Binding("escape", "cancel_operation", "Cancel", show=False, priority=True),
        Binding("n", "cancel_operation", "Cancel", show=False, priority=True),
        Binding("u", "rollback", "Rollback", show=False, priority=True),
        Binding("q", "quit", "Quit", show=False, priority=True),
    ]

    def __init__(self, environment: FixtureEnvironment | None = None) -> None:
        super().__init__()
        self.environment = environment or fixture_environment()
        self.service: PreferenceService = self.environment.service
        self.targets = self.environment.targets
        self._rendering = False
        self.state = AppState(
            preference_states=tuple(
                PreferenceTargetState(target, PreferenceStatus.NA) for target in self.targets
            )
        )

    def compose(self) -> ComposeResult:
        yield TabBar(id="tabs")
        with Vertical(id="content"):
            with Vertical(id="list-pane"):
                yield Label("", id="list-title")
                yield DataTable(id="table", cursor_type="row")
            with Vertical(id="detail-pane"):
                yield Label("", id="detail-title")
                with VerticalScroll(id="detail-scroll"):
                    yield Static("", id="detail-content")
                yield Static("", id="warning")
        yield ConfirmationPrompt(id="confirmation")
        yield StatusBar(id="status-bar")

    def on_mount(self) -> None:
        table = self.query_one("#table", DataTable)
        # DataTable keeps its header fixed by default; no data row needs pinning.
        table.fixed_rows = 0
        table.cursor_type = "row"
        self._render_all()
        self._begin_refresh()

    def on_resize(self, event: Resize) -> None:
        self.state = replace(self.state, width=max(0, event.size.width), height=max(0, event.size.height))
        self._render_all()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        # Priority bindings own keyboard cursor state. DataTable emits
        # highlight messages while rows are rebuilt, which must not overwrite
        # the current selection with its transient reset position.
        return

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.cursor_row >= 0:
            self.action_confirm_or_open()

    def on_dependencies_loaded(self, message: DependenciesLoaded) -> None:
        if message.generation != self.state.generation:
            return
        self.state = replace(
            self.state,
            dependencies=message.records,
            dependencies_loading=False,
            dependency_cursor=clamp_cursor(self.state.dependency_cursor, len(message.records)),
            warnings=tuple(
                f"{record.name}: {record.status.display}"
                for record in message.records
                if record.status is not DependencyStatus.INSTALLED
            ),
        )
        if self.state.error_area == "dependencies":
            self.state = replace(self.state, error=None, error_area=None)
        self._render_all()

    def on_preferences_loaded(self, message: PreferencesLoaded) -> None:
        if message.generation != self.state.generation:
            return
        if message.target_id != self.state.selected_target_id:
            return
        self.state = replace(
            self.state,
            preference_states=message.states,
            preferences_loading=False,
            preference_cursor=clamp_cursor(self.state.preference_cursor, len(message.states)),
        )
        if self.state.error_area == "preferences":
            self.state = replace(self.state, error=None, error_area=None)
        self._render_all()

    def on_plan_ready(self, message: PlanReady) -> None:
        if message.generation != self.state.generation:
            return
        if message.target_id != self.state.selected_target_id:
            return
        self.state = replace(
            self.state,
            pending_plan=message.plan,
            pending_operation=message.plan.operation,
            confirmation=True,
            preferences_loading=False,
            error=None,
            error_area=None,
            notice=None,
            detail_scroll=0,
        )
        self._render_all()

    def on_operation_applied(self, message: OperationApplied) -> None:
        if message.generation != self.state.generation:
            return
        if message.target_id != self.state.selected_target_id:
            return
        self.state = replace(
            self.state,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            last_result=message.result,
            rollback_available=message.result.rollback_available,
            notice=message.result.message,
            error=None,
            error_area=None,
            operation_in_flight=False,
        )
        self._begin_refresh(preserve_notice=True)

    def on_rollback_applied(self, message: RollbackApplied) -> None:
        if message.generation != self.state.generation:
            return
        if message.target_id != self.state.selected_target_id:
            return
        self.state = replace(
            self.state,
            last_result=message.result,
            rollback_available=False,
            notice=message.result.message,
            error=None,
            error_area=None,
            operation_in_flight=False,
        )
        self._begin_refresh(preserve_notice=True)

    def on_async_failure(self, message: AsyncFailure) -> None:
        if message.generation != self.state.generation:
            return
        if message.target_id is not None and message.target_id != self.state.selected_target_id:
            return
        self.state = replace(
            self.state,
            dependencies_loading=(
                False
                if message.area == "dependencies"
                else self.state.dependencies_loading
            ),
            preferences_loading=(
                False
                if message.area in {"preferences", "plan", "write", "rollback"}
                else self.state.preferences_loading
            ),
            error=message.message,
            error_area=message.area,
            notice=None,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            operation_in_flight=self.state.operation_in_flight
            if message.area not in {"write", "rollback"}
            else False,
        )
        if message.target_id is not None:
            self.state = replace(
                self.state,
                preference_states=tuple(
                    replace(
                        target_state,
                        status=PreferenceStatus.ERROR,
                        error=message.message,
                    )
                    if target_state.target.target_id == message.target_id
                    else target_state
                    for target_state in self.state.preference_states
                ),
            )
        self._render_all()

    def action_previous_tab(self) -> None:
        self._switch_tab(-1)

    def action_next_tab(self) -> None:
        self._switch_tab(1)

    def action_move_up(self) -> None:
        self._move_cursor(-1)

    def action_move_down(self) -> None:
        self._move_cursor(1)

    def action_page_up(self) -> None:
        self._scroll_detail(-1)

    def action_page_down(self) -> None:
        self._scroll_detail(1)

    def action_refresh(self) -> None:
        if self.state.operation_in_flight:
            return
        self._begin_refresh()

    def action_confirm_or_open(self) -> None:
        if self.state.operation_in_flight:
            return
        if self.state.confirmation and self.state.pending_plan is not None:
            self._apply_plan()
            return
        selected = self.state.selected_dependency if self.state.active_tab is Tab.DEPENDENCIES else self.state.selected_preference
        if selected is None:
            return
        label = selected.name if isinstance(selected, DependencyRecord) else selected.target.agent_name
        self.state = replace(
            self.state,
            notice=f"Selected {label}.",
            error=None,
            error_area=None,
        )
        self._render_status()

    def action_prepare_sync(self) -> None:
        if (
            self.state.active_tab is not Tab.PREFERENCES
            or self.state.confirmation
            or self.state.operation_in_flight
        ):
            return
        selected = self.state.selected_preference
        if selected is None:
            return
        self._prepare_plan(OperationKind.SYNC, selected.target)

    def action_prepare_remove(self) -> None:
        if (
            self.state.active_tab is not Tab.PREFERENCES
            or self.state.confirmation
            or self.state.operation_in_flight
        ):
            return
        selected = self.state.selected_preference
        if selected is None:
            return
        self._prepare_plan(OperationKind.REMOVE, selected.target)

    def action_cancel_operation(self) -> None:
        if self.state.operation_in_flight:
            return
        if not self.state.confirmation and self.state.pending_plan is None:
            return
        self.state = replace(
            self.state,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            error=None,
            error_area=None,
            notice="Pending operation cancelled.",
        )
        self._render_all()

    def action_rollback(self) -> None:
        if (
            self.state.operation_in_flight
            or not self.state.rollback_available
            or self.state.last_result is None
            or self.state.last_result.target.target_id != self.state.selected_target_id
        ):
            return
        result = self.state.last_result
        display_result = replace(result, rollback_available=False)
        generation = self.state.generation + 1
        self.state = replace(
            self.state,
            last_result=display_result,
            rollback_available=False,
            preferences_loading=True,
            error=None,
            error_area=None,
            notice="Rolling back...",
            operation_in_flight=True,
            generation=generation,
        )
        self._render_all()
        self._rollback_worker(generation, result)

    def action_quit(self) -> None:
        if self.state.operation_in_flight:
            return
        self.exit()

    def _switch_tab(self, delta: int) -> None:
        if self.state.operation_in_flight:
            return
        tabs = (Tab.DEPENDENCIES, Tab.PREFERENCES)
        index = tabs.index(self.state.active_tab)
        new_tab = tabs[(index + delta) % len(tabs)]
        if new_tab is self.state.active_tab:
            return
        self.state = replace(
            self.state,
            active_tab=new_tab,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            detail_scroll=0,
            row_scroll=0,
            error=None,
            error_area=None,
            notice=None,
            generation=self.state.generation + 1,
        )
        self._render_all()
        self._begin_refresh()

    def _move_cursor(self, delta: int) -> None:
        if self.state.operation_in_flight:
            return
        count = len(self.state.dependencies) if self.state.active_tab is Tab.DEPENDENCIES else len(self.state.preference_states)
        current = self.state.dependency_cursor if self.state.active_tab is Tab.DEPENDENCIES else self.state.preference_cursor
        next_cursor = move_cursor(current, delta, count)
        if next_cursor == current:
            return
        table = self.query_one("#table", DataTable)
        table.move_cursor(row=next_cursor, column=0, animate=False)
        if self.state.active_tab is Tab.DEPENDENCIES:
            self.state = replace(
                self.state,
                dependency_cursor=next_cursor,
                row_scroll=max(0, next_cursor - max(1, self.state.height // 3)),
                detail_scroll=0,
                notice=None,
            )
            self._render_detail()
        else:
            self._select_preference_cursor(next_cursor)

    def _select_preference_cursor(self, cursor: int) -> None:
        if self.state.operation_in_flight or not self.state.preference_states:
            return
        cursor = clamp_cursor(cursor, len(self.state.preference_states))
        selected = self.state.preference_states[cursor]
        if cursor == self.state.preference_cursor and selected.target.target_id == self.state.selected_target_id:
            return
        rollback_available = (
            self.state.last_result is not None
            and self.state.last_result.target.target_id == selected.target.target_id
            and self.state.last_result.rollback_available
        )
        self.state = replace(
            self.state,
            preference_cursor=cursor,
            selected_target_id=selected.target.target_id,
            row_scroll=max(0, cursor - max(1, self.state.height // 3)),
            detail_scroll=0,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            error=None,
            error_area=None,
            notice=None,
            preferences_loading=True,
            rollback_available=rollback_available,
        )
        self._render_all()
        self._load_preferences(self.state.generation, selected.target.target_id)

    def _scroll_detail(self, direction: int) -> None:
        page = max(1, self.state.height // 2)
        next_scroll = max(0, self.state.detail_scroll + direction * page)
        scroll = self.query_one("#detail-scroll", VerticalScroll)
        scroll.scroll_relative(y=direction * page, animate=False)
        self.state = replace(self.state, detail_scroll=next_scroll)
        self._render_status()

    def _begin_refresh(self, preserve_notice: bool = False) -> None:
        if self.state.operation_in_flight:
            return
        generation = self.state.generation + 1
        self.state = replace(
            self.state,
            dependencies_loading=True,
            preferences_loading=True,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            error=None,
            error_area=None,
            notice=self.state.notice if preserve_notice else None,
            row_scroll=0,
            detail_scroll=0,
            warnings=(),
            generation=generation,
        )
        self._render_all()
        self._load_dependencies(generation)
        self._load_preferences(generation, self.state.selected_target_id)

    def _prepare_plan(self, operation: OperationKind, target: PreferenceTarget) -> None:
        generation = self.state.generation + 1
        self.state = replace(
            self.state,
            generation=generation,
            preferences_loading=True,
            error=None,
            error_area=None,
            notice=f"Preparing {operation.value} preview...",
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
        )
        self._render_all()
        self._plan_worker(generation, target, operation)

    def _apply_plan(self) -> None:
        plan = self.state.pending_plan
        if plan is None:
            return
        generation = self.state.generation
        self.state = replace(
            self.state,
            pending_plan=None,
            pending_operation=None,
            confirmation=False,
            preferences_loading=True,
            error=None,
            error_area=None,
            notice="Applying confirmed operation...",
            operation_in_flight=True,
        )
        self._render_all()
        self._apply_worker(generation, plan)

    @work(thread=True, exclusive=False)
    def _load_dependencies(self, generation: int) -> None:
        try:
            records = tuple(self.environment.dependencies.load())
        except Exception as exc:  # Infrastructure failures become visible UI state.
            self.call_from_thread(
                self.post_message,
                AsyncFailure(generation, "dependencies", str(exc)),
            )
            return
        self.call_from_thread(self.post_message, DependenciesLoaded(generation, records))

    @work(thread=True, exclusive=False)
    def _load_preferences(self, generation: int, target_id: str) -> None:
        try:
            states = self.service.inspect_all(self.targets)
        except Exception as exc:  # Defensive boundary for adapter failures.
            self.call_from_thread(
                self.post_message,
                AsyncFailure(generation, "preferences", str(exc), target_id),
            )
            return
        self.call_from_thread(
            self.post_message,
            PreferencesLoaded(generation, target_id, states),
        )

    @work(thread=True, exclusive=False)
    def _plan_worker(self, generation: int, target: PreferenceTarget, operation: OperationKind) -> None:
        try:
            plan = self.service.plan_sync(target) if operation is OperationKind.SYNC else self.service.plan_remove(target)
        except (PreferenceError, OSError) as exc:
            self.call_from_thread(
                self.post_message,
                AsyncFailure(generation, "plan", str(exc), target.target_id),
            )
            return
        self.call_from_thread(self.post_message, PlanReady(generation, target.target_id, plan))

    @work(thread=True, exclusive=False)
    def _apply_worker(self, generation: int, plan: PreferencePlan) -> None:
        try:
            result = self.service.apply(plan)
        except (PreferenceError, OSError) as exc:
            self.call_from_thread(
                self.post_message,
                AsyncFailure(generation, "write", str(exc), plan.target.target_id),
            )
            return
        self.call_from_thread(
            self.post_message,
            OperationApplied(generation, plan.target.target_id, result),
        )

    @work(thread=True, exclusive=False)
    def _rollback_worker(self, generation: int, result: OperationResult) -> None:
        try:
            rolled_back = self.service.rollback(result)
        except (PreferenceError, OSError) as exc:
            self.call_from_thread(
                self.post_message,
                AsyncFailure(generation, "rollback", str(exc), result.target.target_id),
            )
            return
        self.call_from_thread(
            self.post_message,
            RollbackApplied(generation, result.target.target_id, rolled_back),
        )

    def _render_all(self) -> None:
        if not self.is_attached:
            return
        self._rendering = True
        try:
            self._update_layout_classes()
            self._render_tabs()
            self._render_table()
            self._render_detail()
            self._render_confirmation()
            self._render_status()
        finally:
            self._rendering = False

    def _update_layout_classes(self) -> None:
        mode = self.state.layout
        for class_name in (LayoutMode.NORMAL.value, LayoutMode.COMPACT.value, LayoutMode.SHORT.value, LayoutMode.MINIMAL.value):
            self.screen.remove_class(class_name)
        self.screen.add_class(mode.value)

    def _render_tabs(self) -> None:
        self.query_one("#tabs", TabBar).update_tabs(
            self.state.active_tab,
            self.state.layout,
            self.state.width,
        )

    def _render_table(self) -> None:
        table = self.query_one("#table", DataTable)
        table.clear(columns=True)
        if self.state.active_tab is Tab.DEPENDENCIES:
            title = "Dependency health"
            if self.state.dependencies_loading:
                title += " (loading...)"
            self.query_one("#list-title", Label).update(title)
            table.add_columns("Name", "Kind", "Scope", "Detected", "Minimum", "Status")
            if self.state.dependencies_loading and not self.state.dependencies:
                table.add_row("Loading...", "", "", "", "", ". N/A")
            for record in self.state.dependencies:
                table.add_row(
                    record.name,
                    record.kind.value,
                    record.scope.value,
                    record.detected or "—",
                    record.minimum or "—",
                    record.status.display,
                )
            if not self.state.dependencies_loading and not self.state.dependencies:
                table.add_row("No dependency checks", "", "", "", "", ". N/A")
            cursor = clamp_cursor(self.state.dependency_cursor, len(self.state.dependencies))
        else:
            title = "Preference targets"
            if self.state.preferences_loading:
                title += " (loading...)"
            self.query_one("#list-title", Label).update(title)
            table.add_columns("Agent", "Target path", "Status")
            if self.state.preferences_loading and not self.state.preference_states:
                table.add_row("Loading...", "", ". N/A")
            for target_state in self.state.preference_states:
                table.add_row(
                    target_state.target.agent_name,
                    str(target_state.target.path),
                    target_state.status.display,
                )
            if not self.state.preferences_loading and not self.state.preference_states:
                table.add_row("No preference targets", "", ". N/A")
            cursor = clamp_cursor(self.state.preference_cursor, len(self.state.preference_states))
        if table.row_count:
            table.move_cursor(row=min(cursor, table.row_count - 1), column=0, animate=False)

    def _render_detail(self) -> None:
        title = self.query_one("#detail-title", Label)
        content = self.query_one("#detail-content", Static)
        warning = self.query_one("#warning", Static)
        lines: list[str] = []
        if self.state.active_tab is Tab.DEPENDENCIES:
            selected = self.state.selected_dependency
            title.update(f"Selected dependency: {selected.name}" if selected else "Selected dependency")
            if self.state.dependencies_loading and selected is None:
                lines.append("Loading dependency checks...")
            elif selected is None:
                lines.append("No dependency checks available.")
            elif selected is not None:
                lines.extend(
                    (
                        f"Name: {selected.name}",
                        f"Kind: {selected.kind.value}",
                        f"Scope: {selected.scope.value}",
                        f"Detected: {selected.detected or '—'}",
                        f"Minimum: {selected.minimum or '—'}",
                        f"Status: {selected.status.display}",
                        "",
                        "Dependencies are read-only.",
                    )
                )
        else:
            selected = self.state.selected_preference
            title.update(
                f"Selected target: {selected.target.agent_name}"
                if selected
                else "Selected target"
            )
            if selected is not None:
                lines.extend(
                    (
                        f"Agent: {selected.target.agent_name}",
                        f"Target path: {selected.target.path}",
                        f"Current status: {selected.status.display}",
                    )
                )
                if self.state.pending_plan is not None:
                    lines.extend(
                        (
                            "",
                            f"Pending operation: {self.state.pending_plan.operation.value}",
                            "Dry-run preview:",
                            self.state.pending_plan.preview,
                        )
                    )
                if (
                    self.state.last_result is not None
                    and self.state.last_result.target.target_id == selected.target.target_id
                ):
                    lines.extend(("", f"Last operation: {self.state.last_result.message}"))
                if self.state.rollback_available:
                    lines.append("Rollback: available once (press u).")
                else:
                    lines.append("Rollback: unavailable.")
            if self.state.preferences_loading:
                lines.extend(("", "Loading preference state..."))
            elif selected is None:
                lines.append("No preference targets available.")
            if selected is not None and selected.error:
                lines.extend(("", f"Actionable error: {selected.error}"))
        if self.state.error:
            lines.extend(("", f"Error: {self.state.error}"))
        content.update(Text("\n".join(lines), style="green"))
        if self.state.warnings:
            warning.display = True
            warning.update(Text("Warning: " + " | ".join(self.state.warnings), style="yellow"))
        else:
            warning.display = False
            warning.update("")

    def _render_confirmation(self) -> None:
        prompt = None
        if self.state.confirmation and self.state.pending_plan is not None:
            prompt = "Preview ready. Press y or Enter to apply; press n or Escape to cancel."
        self.query_one("#confirmation", ConfirmationPrompt).update_prompt(prompt)

    def _render_status(self) -> None:
        if self.state.layout is LayoutMode.MINIMAL:
            message = self.state.active_tab.value[0]
        elif self.state.confirmation:
            message = "CONFIRM: y/Enter apply | n/Esc cancel"
        elif self.state.notice:
            message = self.state.notice
        elif self.state.active_tab is Tab.PREFERENCES:
            message = "Left/Right tabs | Up/Down rows | PgUp/PgDn detail | s sync | x remove | u rollback | r refresh | q quit"
        else:
            message = "Left/Right tabs | Up/Down rows | PgUp/PgDn detail | r refresh | q quit"
        self.query_one("#status-bar", StatusBar).update_status(message)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the terminal UI experiment.")
    parser.add_argument(
        "--real-filesystem",
        action="store_true",
        help="Use the reference source and configured host target paths.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="Override the reference preferences source in real filesystem mode.",
    )
    args = parser.parse_args()
    environment = (
        real_environment(source_path=args.source)
        if args.real_filesystem
        else fixture_environment()
    )
    TerminalUIApp(environment).run()


if __name__ == "__main__":
    main()
