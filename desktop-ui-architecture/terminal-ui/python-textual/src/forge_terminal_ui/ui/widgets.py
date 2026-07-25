from __future__ import annotations

from rich.text import Text
from textual.widgets import Static

from forge_terminal_ui.domain.models import Tab
from forge_terminal_ui.ui.state import LayoutMode


class TabBar(Static):
    def update_tabs(self, active_tab: Tab, mode: LayoutMode, width: int) -> None:
        compact = mode is not LayoutMode.NORMAL
        text = Text()
        for index, tab in enumerate((Tab.DEPENDENCIES, Tab.PREFERENCES)):
            if index:
                text.append("   ")
            is_active = tab is active_tab
            label = tab.value
            if width < 4:
                rendered = tab.value[0] if is_active else " "
            elif width < 20 or mode is LayoutMode.MINIMAL:
                rendered = f"[{tab.value[0]}]" if is_active else tab.value.split()[0]
            elif compact:
                rendered = f"[{label}]" if is_active else label
            else:
                rendered = f"[ {label} ]"
            text.append(rendered, style="bold bright_green" if is_active else "green")
        self.update(text)


class StatusBar(Static):
    def update_status(self, text: str) -> None:
        self.update(Text(text, style="green"))


class ConfirmationPrompt(Static):
    def update_prompt(self, text: str | None) -> None:
        self.display = bool(text)
        self.update(Text(text or "", style="bold bright_green"))
