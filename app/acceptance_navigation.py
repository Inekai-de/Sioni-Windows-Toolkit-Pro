"""Read-only command navigation for the nonce-bound, disposable GUI probe.

A startup category may legitimately contain one command. Sorting is tested only
AFTER a real visible navigation click selects the complete command view. This module never
changes application defaults, relaxes compatibility filters or executes commands.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from time import monotonic
from typing import Any

PROBE_CONTRACT_REVISION = 2
GUI_TIMEOUT_MS = 5_000
GUI_POLL_MS = 10
ALL_COMMANDS_ID = "__all__"


def require_command_rows(
    rows: Sequence[tuple[str, str]],
    expected: Sequence[tuple[str, str]],
    *,
    header_clickable: bool,
    context: str,
    minimum_rows: int = 1,
) -> None:
    """Check actual title/ID bindings, not a misleading combined row-count guard."""
    if not header_clickable:
        raise RuntimeError(f"{context}: command header is not clickable (rows={len(rows)})")
    if not rows:
        raise RuntimeError(f"{context}: command list is empty (expected={len(expected)})")
    if len(rows) < minimum_rows:
        raise RuntimeError(f"{context}: need at least {minimum_rows} rows for sorting; got {len(rows)}")
    if any(not title or not command_id for title, command_id in rows):
        raise RuntimeError(f"{context}: command title or ID missing")
    if len({command_id for _, command_id in rows}) != len(rows):
        raise RuntimeError(f"{context}: duplicate command IDs")
    if Counter(rows) != Counter(expected):
        raise RuntimeError(
            f"{context}: displayed command title/ID set differs from the filtered catalogue "
            f"(actual={len(rows)}, expected={len(expected)})"
        )


def wait_for_gui(
    predicate: Callable[[], bool],
    *,
    process_events: Callable[[], None],
    wait_ms: Callable[[int], None],
    exceptions: list[str],
    describe: Callable[[], object],
    phase: str,
    timeout_ms: int = GUI_TIMEOUT_MS,
    clock: Callable[[], float] = monotonic,
) -> None:
    """Pump real Qt events until ready; never swallow slot errors or wait forever."""
    if timeout_ms <= 0:
        raise ValueError("GUI timeout must be positive")
    deadline = clock() + timeout_ms / 1000
    while True:
        process_events()
        if exceptions:
            raise RuntimeError(f"{phase}: Qt callback failed:\n" + "\n".join(exceptions))
        if predicate():
            return
        if clock() >= deadline:
            raise RuntimeError(f"{phase}: GUI readiness timed out: {describe()!r}")
        wait_ms(GUI_POLL_MS)


def command_rows(window: Any, id_role: int) -> list[tuple[str, str]]:
    tree = window.command_tree
    return [(tree.topLevelItem(i).text(0), tree.topLevelItem(i).data(0, id_role))
            for i in range(tree.topLevelItemCount())]


def command_view_state(window: Any, id_role: int) -> dict[str, object]:
    sidebar = window.category_list
    item = sidebar.currentItem()
    controller = getattr(window.command_tree, "_sioni_sort_controller", None)
    return {
        "category_id": item.data(id_role) if item is not None else None,
        "category_count": sidebar.count(),
        "row_count": window.command_tree.topLevelItemCount(),
        "header_clickable": window.command_tree.header().sectionsClickable(),
        "sort_pending": getattr(controller, "_pending", False),
        "sort_applying": getattr(controller, "_applying", False),
        "ui_mode": window.ui_mode,
        "os_key": getattr(window.os_profile, "key", ""),
    }


def prepare_main_command_view(
    window: Any, app: Any, *, id_role: int, exceptions: list[str], report: dict[str, Any]
) -> list[tuple[str, str]]:
    """Validate startup as-is, click All commands, then require a sortable dataset."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from .command_catalog import COMMANDS

    def state() -> dict[str, object]:
        return command_view_state(window, id_role)

    def settled() -> bool:
        current = state()
        return bool(current["category_count"] and not current["sort_pending"]
                    and not current["sort_applying"])

    def wait(predicate: Callable[[], bool], phase: str) -> None:
        wait_for_gui(predicate, process_events=app.processEvents, wait_ms=QTest.qWait,
                     exceptions=exceptions, describe=state, phase=phase)

    def expected_rows() -> list[tuple[str, str]]:
        category = window._current_category()
        search = window.search.text()
        return [(window._command_title(spec), spec.id) for spec in COMMANDS
                if (category is None or spec.category == category)
                and window._spec_matches(spec, search)
                and window._spec_visible_for_mode(spec)
                and window._spec_visible_for_filters(spec)]

    # Do not change startup selection just to make a failing startup pass.
    wait(settled, "startup")
    report["startup_command_view"] = state()
    require_command_rows(command_rows(window, id_role), expected_rows(),
                         header_clickable=window.command_tree.header().sectionsClickable(),
                         context=f"startup category {state()['category_id']!r}")
    report["checks"].append("startup_filtered_category_content_and_header")

    shell = getattr(window, "tile_shell", None) if getattr(window, "using_tiles", False) else None
    if shell is not None:
        # 3.0 has no visible sidebar. Exercise the real top-level navigation,
        # then explicitly select the existing table/order view before header tests.
        QTest.mouseClick(shell.nav_buttons[1][0], Qt.MouseButton.LeftButton)
        wait(lambda: settled() and state()["category_id"] == ALL_COMMANDS_ID,
             "top All commands click")
        if not shell.list_toggle.isChecked():
            shell.list_action.trigger()
        shell.command_scroll.verticalScrollBar().setValue(0)
        app.processEvents()
        combo = window.command_order_combo
        if combo.currentData() != "columns":
            QTest.mouseClick(combo, Qt.MouseButton.LeftButton)
            QTest.keyClick(combo, Qt.Key.Key_Down)
            QTest.keyClick(combo, Qt.Key.Key_Return)
        wait(lambda: settled() and window.command_tree.isVisible()
             and combo.currentData() == "columns", "tile table ready")
        report["sort_command_view"] = state()
        rows = command_rows(window, id_role)
        require_command_rows(rows, expected_rows(),
                             header_clickable=window.command_tree.header().sectionsClickable(),
                             context="All commands sort precondition", minimum_rows=2)
        report["checks"].append("real_top_all_commands_click_and_complete_id_set")
        return rows

    sidebar = window.category_list
    matches = [sidebar.item(i) for i in range(sidebar.count())
               if sidebar.item(i).data(id_role) == ALL_COMMANDS_ID]
    if len(matches) != 1:
        raise RuntimeError(f"All commands category missing or ambiguous: matches={len(matches)}")
    item = matches[0]
    sidebar.scrollToItem(item)
    app.processEvents()
    rect = sidebar.visualItemRect(item)
    if rect.isEmpty() or not sidebar.viewport().rect().contains(rect.center()):
        raise RuntimeError("All commands category is not inside the clickable sidebar viewport")
    QTest.mouseClick(sidebar.viewport(), Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, rect.center())
    wait(lambda: settled() and state()["category_id"] == ALL_COMMANDS_ID,
         "sidebar All commands click")
    report["sort_command_view"] = state()
    rows = command_rows(window, id_role)
    require_command_rows(rows, expected_rows(),
                         header_clickable=window.command_tree.header().sectionsClickable(),
                         context="All commands sort precondition", minimum_rows=2)
    report["checks"].append("real_sidebar_all_commands_click_and_complete_id_set")
    return rows
