"""Tag mutations behind the sidebar's Tags section: rename, delete, re-parent.

Each runs as a CollectionOp, so it lands on Anki's undo stack and fires
operation_did_execute, which is what refreshes the tray and the sidebar. The
prompt flows start the op only once the user has confirmed; *notify* is given
a short message for the user when the op has finished.
"""
from __future__ import annotations

from collections.abc import Callable

from aqt.operations import CollectionOp
from aqt.qt import QInputDialog, QMessageBox

from ..core.tag_tree import SEPARATOR

Notify = Callable[[str], None]


def prompt_rename_tag(parent, full_name: str, notify: Notify) -> None:
    """Prompt for a new last component and rename the tag; its children follow."""
    head, _, leaf = full_name.rpartition(SEPARATOR)
    new_leaf, ok = QInputDialog.getText(parent, "Rename Tag", "New name:", text=leaf)
    # Anki drops quotes from a tag typed in its sidebar; a tag cannot hold one.
    new_leaf = new_leaf.replace('"', "").strip()
    if not ok or not new_leaf or new_leaf == leaf:
        return
    if any(ch.isspace() for ch in new_leaf):
        QMessageBox.warning(parent, "Invalid Name", "A tag can't contain spaces.")
        return
    new_name = f"{head}{SEPARATOR}{new_leaf}" if head else new_leaf
    _run(
        parent,
        lambda col: col.tags.rename(old=full_name, new=new_name),
        lambda count: (
            f"Renamed the tag on {_notes(count)}" if count
            else "No note has that tag, so there was nothing to rename"
        ),
        notify,
    )


def confirm_delete_tag(parent, full_name: str, notify: Notify) -> None:
    """After confirmation, remove the tag and the tags below it from every note."""
    confirm = QMessageBox.question(
        parent, "Delete Tag",
        f'Remove the tag "{full_name}" and the tags below it from all notes?\n\n'
        "The notes themselves are kept.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    if confirm != QMessageBox.StandardButton.Yes:
        return
    _run(
        parent,
        lambda col: col.tags.remove(space_separated_tags=full_name),
        lambda count: f"Removed the tag from {_notes(count)}",
        notify,
    )


def reparent_tag(parent, full_name: str, new_parent: str, notify: Notify) -> None:
    """Move the tag, with the tags below it, under *new_parent* ("" = top level)."""
    _run(
        parent,
        lambda col: col.tags.reparent(tags=[full_name], new_parent=new_parent),
        lambda count: f"Moved the tag on {_notes(count)}",
        notify,
    )


def _run(parent, op, message: Callable[[int], str], notify: Notify) -> None:
    CollectionOp(parent, op).success(
        lambda out: notify(message(out.count))
    ).run_in_background()


def _notes(count: int) -> str:
    return "1 note" if count == 1 else f"{count} notes"
