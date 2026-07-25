from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from forge_terminal_ui.domain.models import DependencyKind, DependencyRecord, DependencyScope, DependencyStatus, Tab
from forge_terminal_ui.infrastructure.fixtures import fixture_environment
from forge_terminal_ui.ui.app import TerminalUIApp
from forge_terminal_ui.ui.messages import DependenciesLoaded, PreferencesLoaded
from forge_terminal_ui.ui.widgets import TabBar


async def settle() -> None:
    await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_tabs_navigate_in_required_order() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        assert app.state.active_tab is Tab.DEPENDENCIES
        assert app.state.warnings
        rendered = app.query_one("#tabs", TabBar).render()
        assert "Dependencies" in rendered.plain
        assert "My preferences" in rendered.plain

        await pilot.press("right")
        await pilot.pause(0.05)
        assert app.state.active_tab is Tab.PREFERENCES
        await pilot.press("left")
        assert app.state.active_tab is Tab.DEPENDENCIES


@pytest.mark.asyncio
async def test_dependency_cursor_clamps_and_preferences_are_not_management_actions() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("up")
        assert app.state.dependency_cursor == 0
        await pilot.press(*(["down"] * 10))
        assert app.state.dependency_cursor == 4

        await pilot.press("right")
        await pilot.pause(0.05)
        await pilot.press("s")
        assert app.state.confirmation is True
        await pilot.press("n")
        assert app.state.confirmation is False


@pytest.mark.asyncio
async def test_preference_sync_requires_preview_confirmation_and_can_rollback() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("right", "down")
        await pilot.pause(0.1)
        await pilot.press("s")
        await pilot.pause(0.1)

        assert app.state.confirmation is True
        assert app.state.pending_plan is not None
        assert "planned" in app.state.pending_plan.preview

        await pilot.press("enter")
        await pilot.pause(0.15)
        assert app.state.last_result is not None
        assert app.state.last_result.changed is True
        assert app.state.rollback_available is True

        await pilot.press("u")
        await pilot.pause(0.15)
        assert app.state.rollback_available is False
        assert app.state.last_result is not None
        assert "Rollback" in app.state.last_result.message


@pytest.mark.asyncio
async def test_switching_targets_hides_previous_target_rollback() -> None:
    environment = fixture_environment()
    app = TerminalUIApp(environment)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("right", "down", "s")
        await pilot.pause(0.1)
        await pilot.press("enter")
        await pilot.pause(0.15)
        assert app.state.rollback_available is True

        await pilot.press("up")
        await pilot.pause(0.05)
        assert app.state.selected_target_id == "claude-code"
        assert app.state.rollback_available is False
        await pilot.press("u")
        assert app.state.operation_in_flight is False


@pytest.mark.asyncio
async def test_remove_preview_can_be_cancelled_without_writing() -> None:
    environment = fixture_environment()
    before = environment.files.read(environment.targets[0].path)
    app = TerminalUIApp(environment)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("right")
        await pilot.press("x")
        await pilot.pause(0.1)
        assert app.state.confirmation is True
        await pilot.press("escape")
        assert app.state.confirmation is False
        assert environment.files.read(environment.targets[0].path) == before


@pytest.mark.asyncio
async def test_stale_async_responses_do_not_replace_current_state() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        current_records = app.state.dependencies
        stale_record = DependencyRecord(
            "stale",
            DependencyKind.BINARY,
            DependencyScope.REQUIRED,
            "0",
            "0",
            DependencyStatus.NOT_FOUND,
        )
        app.post_message(DependenciesLoaded(app.state.generation - 1, (stale_record,)))
        await pilot.pause(0.05)
        assert app.state.dependencies == current_records

        current_states = app.state.preference_states
        app.post_message(PreferencesLoaded(app.state.generation, "old-target", current_states))
        await pilot.pause(0.05)
        assert app.state.preference_states == current_states


@pytest.mark.asyncio
async def test_preference_selection_does_not_leave_dependency_refresh_loading() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("right")
        generation = app.state.generation
        await pilot.press("down")

        assert app.state.generation == generation


@pytest.mark.asyncio
async def test_tiny_and_changing_terminals_render_without_overflow() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        for width, height in ((1, 1), (10, 5), (30, 12), (80, 24), (120, 40)):
            await pilot.resize_terminal(width, height)
            await pilot.pause(0.02)
            assert app.state.width == width
            assert app.state.height == height
            for widget in app.query("Widget"):
                if widget.display:
                    assert widget.region.right <= width
                    assert widget.region.bottom <= height


@pytest.mark.asyncio
async def test_detail_scroll_does_not_move_the_row_cursor() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        initial_cursor = app.state.dependency_cursor
        await pilot.press("pagedown")
        assert app.state.dependency_cursor == initial_cursor
        assert app.state.detail_scroll > 0


@pytest.mark.asyncio
async def test_empty_dependency_result_is_safe() -> None:
    environment = fixture_environment()
    environment.dependencies.records = ()
    app = TerminalUIApp(environment)
    async with app.run_test(size=(30, 12)) as pilot:
        await pilot.pause(0.1)
        assert app.state.dependencies == ()
        assert app.state.dependency_cursor == 0
        assert app.query_one("#table").row_count == 1
        assert "No dependency checks available." in app.query_one("#detail-content").render().plain


@pytest.mark.asyncio
async def test_navigation_and_quit_are_harmless_while_write_is_in_flight() -> None:
    app = TerminalUIApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(0.1)
        generation = app.state.generation
        app.state = replace(app.state, operation_in_flight=True)
        await pilot.press("right", "down", "r", "escape", "q")
        assert app.state.active_tab is Tab.DEPENDENCIES
        assert app.state.generation == generation
        assert app.is_running is True
