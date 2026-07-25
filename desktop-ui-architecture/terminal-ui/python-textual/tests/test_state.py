from forge_terminal_ui.domain.models import Tab
from forge_terminal_ui.ui.state import AppState, LayoutMode, clamp_cursor, layout_mode, move_cursor


def test_tab_order_is_exactly_dependencies_then_preferences() -> None:
    assert tuple(Tab) == (Tab.DEPENDENCIES, Tab.PREFERENCES)


def test_cursor_is_clamped_at_both_list_boundaries() -> None:
    assert clamp_cursor(-2, 3) == 0
    assert clamp_cursor(99, 3) == 2
    assert move_cursor(0, -1, 3) == 0
    assert move_cursor(2, 1, 3) == 2
    assert move_cursor(0, 1, 0) == 0


def test_layout_policy_handles_normal_compact_short_and_tiny_sizes() -> None:
    assert layout_mode(80, 24) is LayoutMode.NORMAL
    assert layout_mode(40, 24) is LayoutMode.COMPACT
    assert layout_mode(80, 12) is LayoutMode.SHORT
    assert layout_mode(1, 1) is LayoutMode.MINIMAL
    assert layout_mode(0, 0) is LayoutMode.MINIMAL


def test_app_state_keeps_row_and_detail_scroll_independent() -> None:
    state = AppState(row_scroll=4, detail_scroll=12)

    assert state.row_scroll == 4
    assert state.detail_scroll == 12
