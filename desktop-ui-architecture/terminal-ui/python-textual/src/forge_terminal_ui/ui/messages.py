from __future__ import annotations

from textual.message import Message

from forge_terminal_ui.domain.models import (
    DependencyRecord,
    OperationKind,
    OperationResult,
    PreferencePlan,
    PreferenceTargetState,
)


class DependenciesLoaded(Message):
    def __init__(self, generation: int, records: tuple[DependencyRecord, ...]) -> None:
        super().__init__()
        self.generation = generation
        self.records = records


class PreferencesLoaded(Message):
    def __init__(
        self,
        generation: int,
        target_id: str,
        states: tuple[PreferenceTargetState, ...],
    ) -> None:
        super().__init__()
        self.generation = generation
        self.target_id = target_id
        self.states = states


class PlanReady(Message):
    def __init__(self, generation: int, target_id: str, plan: PreferencePlan) -> None:
        super().__init__()
        self.generation = generation
        self.target_id = target_id
        self.plan = plan


class OperationApplied(Message):
    def __init__(self, generation: int, target_id: str, result: OperationResult) -> None:
        super().__init__()
        self.generation = generation
        self.target_id = target_id
        self.result = result


class RollbackApplied(Message):
    def __init__(self, generation: int, target_id: str, result: OperationResult) -> None:
        super().__init__()
        self.generation = generation
        self.target_id = target_id
        self.result = result


class AsyncFailure(Message):
    def __init__(
        self,
        generation: int,
        area: str,
        message: str,
        target_id: str | None = None,
    ) -> None:
        super().__init__()
        self.generation = generation
        self.area = area
        self.message = message
        self.target_id = target_id
