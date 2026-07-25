# Terminal UI with Textual

## Concept

This experiment explores stateful terminal UI architecture with Python and Textual. It keeps domain operations, infrastructure adapters, asynchronous state transitions, and rendering responsibilities separate.

## Hypothesis or problem

A production-shaped state and service boundary can support a responsive two-tab terminal application without letting rendering code perform filesystem reads or writes. Evidence comes from behavior-focused state, service, adapter, and Pilot tests.

## Architecture

| Boundary | Role |
| --- | --- |
| `domain` | Typed dependency, target, operation-plan, result, and status models. |
| `application` | Plans and applies synchronization/removal, creates backups, and performs one-use rollback. |
| `infrastructure` | Deterministic fixtures, dependency data, target registry, filesystem, and backup ports. |
| `ui` | Textual app, state transitions, keyboard actions, workers, messages, widgets, and responsive styles. |

The default runtime uses deterministic fixtures. Filesystem-backed adapters are explicit and are covered with temporary paths in tests.

## Quick path

Prerequisites: Python 3.11 or newer, below Python 3.15, and Task.

```bash
python -m venv .venv
task install
task run
```

The application has exactly two visible tabs: **Dependencies** and **My preferences**. It is keyboard-first and uses the documented status glyphs and labels.

## Commands

```bash
task install
task run
task run-real
task test
task compile
task clean
```

Task commands use `.venv/bin/python` directly, so shell activation is optional. Equivalent test command: `.venv/bin/python -m pytest`.
No dedicated lint task is configured for this focused experiment; `task compile` is the static syntax check.

## Configuration

No secrets or environment variables are required. The versioned source of truth is `agents-md/preferences.md`; edit that file before running a real sync. Installed distributions include the same content as a packaged fallback. Fixture target paths are configured through the target registry. The default command never touches host files. `task run-real` reads the versioned source, can write the managed sections in `~/.claude/CLAUDE.md` and `~/.config/opencode/AGENTS.md`, and stores backups under `~/.cache/forge-terminal-ui/backups`. Use `--source <path>` with the module entrypoint to override the reference source.

## Expected behavior

The application keeps the tab bar and status bar pinned, provides independently navigable rows and details, safely degrades in narrow or short terminals, and never applies a preference operation without a preview and explicit confirmation. Unrelated target bytes remain outside the managed section.

## Tradeoffs

Textual is pinned to `6.6.0` for repeatable behavior. The initial data sources are deterministic fixtures so the UI and state machine can be exercised without host-specific dependencies. Real filesystem integration is isolated behind ports and intentionally does not run by default.

## Status

Status: **active experiment**. The bounded scope is the two-tab terminal UI and its dependency/preferences workflows; unrelated resource tabs are out of scope.

## Verification

Verified on 2026-07-25 with Python 3.11.15:

- `task compile` passed without activating the virtual environment.
- `task test` passed without activating the virtual environment, with 34 tests.
- `.venv/bin/python -m forge_terminal_ui --help` passed.
- `uv pip check --python .venv/bin/python` reported that all installed packages are compatible.
- Manual `task run-real` smoke test confirmed synchronization workflows for both Claude Code and OpenCode using `agents-md/preferences.md`.
- Headless Textual Pilot tests cover keyboard behavior, workflows, and constrained layouts.

## Agent boundaries

Inherit the root `AGENTS.md`. Keep the experiment self-contained, preserve the two-tab scope, do not add external service calls, and do not commit virtual environments, real configuration files, or generated terminal output.
