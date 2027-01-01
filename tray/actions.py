"""Card mutations behind the tray's menus, detail overlay, and drag-drop.

Every mutation runs through CollectionOp, so Anki's undo stack and the
`operation_did_execute` hook fire exactly as they do for Anki's own UI —
the tray's op handler then refreshes the page. One pipeline serves our own
changes and external ones alike; nothing here touches the webview.

Helpers prompt where needed, start the op, and report whether an op was
started (False = cancelled prompt / invalid target), so callers know
whether to clear the selection. Success feedback goes through _toast →
CardTray.show_op_toast (an in-page toast, styled with the browser).
"""
from __future__ import annotations

from anki.cards import CardId
from anki.decks import DeckId
from anki.notes import NoteId
from anki.scheduler_pb2 import CardAnswer
from anki.tags import MARKED_TAG
from aqt import dialogs, mw
from aqt.operations import CollectionOp
from aqt.qt import QInputDialog, QMessageBox

from ..core.card_data import (
    filter_cards_by_tag,
    get_cards_metadata,
    get_tags_for_cards,
)

# Bridge actions handled by apply_scheduling_action / the tag & deck prompts
# (plus any "flag_N").
CARD_ACTIONS = (
    "suspend", "unsuspend", "review_now", "bury", "unbury", "forget",
    "set_due", "grade_now", "reposition", "add_tag", "remove_tag",
    "toggle_mark", "change_deck", "change_notetype", "create_copy",
    "export_notes",
)


def _toast(parent, msg: str) -> None:
    """Success feedback as an in-page toast (*parent* is the CardTray)."""
    try:
        parent.show_op_toast(msg)
    except Exception:
        pass  # never let feedback break the op's success path


def _start_op(parent, op, msg: str | None = None, unstamped=()) -> None:
    """Run *op* through CollectionOp (undo + op hook); see _run_op."""
    _run_op(parent, CollectionOp(parent, op), msg, unstamped)


def _run_op(parent, collection_op, msg: str | None = None, unstamped=()) -> None:
    """Run a CollectionOp as the tray's own, toasting *msg* on success (in
    place of whatever feedback the op came with).

    *unstamped* are the cards the op changes without stamping their mod time.
    The tray finds what an op changed by mod time, so it is told of these:
    on success, which Anki reports before it fires the op hook.
    """
    def on_success(_res) -> None:
        if unstamped:
            parent.name_changed_cards(unstamped)
        if msg:
            _toast(parent, msg)

    if msg or unstamped:
        collection_op.success(on_success)
    collection_op.run_in_background(initiator=parent)


def _cards_label(n: int) -> str:
    return f"{n} cards" if n != 1 else "1 card"


def _notes_label(n: int) -> str:
    return f"{n} notes" if n != 1 else "1 note"


def _note_ids(col, cids) -> list[NoteId]:
    """The notes behind *cids*, each once."""
    meta = get_cards_metadata(col, [int(c) for c in cids])
    return sorted(NoteId(n) for n in {m["nid"] for m in meta.values()})


def apply_scheduling_action(parent, col, action: str, cids) -> bool:
    """Start the op for a flag/scheduling action.

    Returns True when an op was started (False = cancelled prompt). The
    page refresh arrives via the tray's operation_did_execute handler.
    """
    label = _cards_label(len(cids))
    if action.startswith("flag_"):
        flag = int(action[5:])
        msg = f"Cleared flag on {label}" if flag == 0 else f"Flagged {label}"
        _start_op(
            parent, lambda c: c.set_user_flag_for_cards(flag, cids), msg,
            unstamped=cids,
        )
    elif action == "suspend":
        _start_op(parent, lambda c: c.sched.suspend_cards(cids), f"Suspended {label}")
    elif action == "unsuspend":
        _start_op(parent, lambda c: c.sched.unsuspend_cards(cids), f"Unsuspended {label}")
    elif action == "review_now":
        _start_op(parent, lambda c: c.sched.set_due_date(cids, "0"), f"{label} due now")
    elif action == "bury":
        _start_op(parent, lambda c: c.sched.bury_cards(cids), f"Buried {label}")
    elif action == "unbury":
        _start_op(parent, lambda c: c.sched.unbury_cards(cids), f"Unburied {label}")
    elif action == "forget":
        _start_op(
            parent, lambda c: c.sched.schedule_cards_as_new(cids),
            f"Reset {label} to new",
        )
    elif action == "set_due":
        # Anki's own dialog: remembers the last input and builds the op,
        # which is the caller's to run (None = cancelled).
        from anki.config import Config
        from aqt.operations.scheduling import set_due_date_dialog

        op = set_due_date_dialog(
            parent=parent, card_ids=cids,
            config_key=Config.String.SET_DUE_BROWSER,
        )
        if op is None:
            return False
        _run_op(parent, op, f"Set due date of {label}")
    elif action == "grade_now":
        rating = _get_grade_now_rating(parent)
        if rating is None:
            return False
        # The backend call behind Anki's Cards > Grade Now; the collection
        # has no public wrapper for it.
        _start_op(
            parent,
            lambda c: c._backend.grade_now(card_ids=cids, rating=rating),
            f"Graded {label}",
        )
    elif action == "reposition":
        pos, ok = QInputDialog.getInt(
            parent, "Reposition New Cards", "New position:", 1, 0, 9999999
        )
        if not ok:
            return False
        _start_op(
            parent,
            lambda c: c.sched.reposition_new_cards(cids, pos, 1, False, False),
            f"Repositioned {label}",
        )
    else:
        return False
    return True


_GRADES = (
    (1, "Again", CardAnswer.AGAIN),
    (2, "Hard", CardAnswer.HARD),
    (3, "Good", CardAnswer.GOOD),
    (4, "Easy", CardAnswer.EASY),
)


def _get_grade_now_rating(parent):
    """Modal Grade Now dialog: one button per answer, as in Anki's browser
    (whose dialog is built inside its Browser window and cannot be opened
    from here). Each button also answers to the reviewer's key for it.

    Returns the chosen rating, or None when the dialog was closed. Split from
    apply_scheduling_action so tests can drive the op without a dialog.
    """
    from aqt.qt import QDialog, QHBoxLayout, QKeySequence, QPushButton, QShortcut

    dlg = QDialog(parent)
    dlg.setWindowTitle("Grade Now")
    row = QHBoxLayout(dlg)
    chosen = []

    def choose(rating) -> None:
        chosen.append(rating)
        dlg.accept()

    for ease, label, rating in _GRADES:
        button = QPushButton(label)
        button.clicked.connect(lambda _checked=False, r=rating: choose(r))
        if key := mw.pm.get_answer_key(ease):
            QShortcut(QKeySequence(key), dlg, activated=button.click)
            button.setToolTip(f"Shortcut key: {key}")
        row.addWidget(button)
    dlg.exec()
    return chosen[0] if chosen else None


def prompt_tag_action(parent, col, action: str, cids) -> bool:
    """Prompt for and start an add/remove tag op on the note(s) behind *cids*."""
    note_ids = _note_ids(col, cids)
    if not note_ids:
        return False
    n_label = _notes_label(len(note_ids))
    if action == "add_tag":
        tag, ok = QInputDialog.getText(
            parent, "Add Tag", "Tag(s) to add (space-separated):"
        )
        tag = tag.strip()
        if not ok or not tag:
            return False
        _start_op(
            parent, lambda c: c.tags.bulk_add(note_ids, tag),
            f"Tagged {n_label}",
        )
    else:
        current = set(get_tags_for_cards(col, [int(c) for c in cids]))
        if not current:
            QMessageBox.information(parent, "Remove Tag", "There are no tags to remove.")
            return False
        tag, ok = QInputDialog.getItem(
            parent, "Remove Tag", "Tag to remove:",
            sorted(current, key=str.lower), 0, False,
        )
        if not ok or not tag:
            return False
        _start_op(
            parent, lambda c: c.tags.bulk_remove(note_ids, tag),
            f"Untagged {n_label}",
        )
    return True


def toggle_mark(parent, col, cids) -> bool:
    """Start the op marking the notes behind *cids* (Anki's `marked` tag), or
    unmarking them when every one is marked already."""
    card_ids = [int(c) for c in cids]
    note_ids = _note_ids(col, card_ids)
    if not note_ids:
        return False
    n_label = _notes_label(len(note_ids))
    if len(filter_cards_by_tag(col, card_ids, MARKED_TAG)) == len(card_ids):
        _start_op(
            parent, lambda c: c.tags.bulk_remove(note_ids, MARKED_TAG),
            f"Unmarked {n_label}",
        )
    else:
        _start_op(
            parent, lambda c: c.tags.bulk_add(note_ids, MARKED_TAG),
            f"Marked {n_label}",
        )
    return True


def undo_redo(parent, redo: bool = False) -> None:
    """Start the undo (or redo) op; the page refresh arrives via the op
    pipeline like any other change. UndoEmpty is swallowed — callers keep
    the buttons disabled in that state anyway, this is just a race guard."""
    from anki.errors import UndoEmpty

    verb = "Redid" if redo else "Undid"

    def op(c):
        return c.redo() if redo else c.undo()

    def on_failure(exc):
        if not isinstance(exc, UndoEmpty):
            QMessageBox.warning(parent, "Undo", str(exc))

    (
        CollectionOp(parent, op)
        .success(lambda out: _toast(parent, f"{verb} {out.operation}"))
        .failure(on_failure)
        .run_in_background(initiator=parent)
    )


def _get_find_replace_spec(parent, col, note_ids):
    """Modal Find & Replace dialog.

    Returns (search, replacement, field_name, regex, match_case) or None on
    cancel/empty search. Split from prompt_find_replace so tests can drive
    the op without a dialog.
    """
    from aqt.qt import (
        QCheckBox,
        QComboBox,
        QDialog,
        QDialogButtonBox,
        QFormLayout,
        QLineEdit,
    )

    dlg = QDialog(parent)
    dlg.setWindowTitle("Find & Replace")
    form = QFormLayout(dlg)
    find_edit = QLineEdit()
    replace_edit = QLineEdit()
    field_combo = QComboBox()
    field_combo.addItem("All fields", userData=None)
    for name in col.field_names_for_note_ids(note_ids):
        field_combo.addItem(name, userData=name)
    case_cb = QCheckBox("Match case")
    regex_cb = QCheckBox("Regular expression")
    form.addRow("Find:", find_edit)
    form.addRow("Replace with:", replace_edit)
    form.addRow("In:", field_combo)
    form.addRow(case_cb)
    form.addRow(regex_cb)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    find_edit.setFocus()
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    search = find_edit.text()
    if not search:
        return None
    return (
        search,
        replace_edit.text(),
        field_combo.currentData(),
        regex_cb.isChecked(),
        case_cb.isChecked(),
    )


def prompt_find_replace(parent, col, cids) -> bool:
    """Prompt for and start a find & replace over the notes behind *cids*.

    Returns True when an op was started (False = cancelled/empty prompt).
    """
    note_ids = _note_ids(col, cids)
    if not note_ids:
        return False
    spec = _get_find_replace_spec(parent, col, note_ids)
    if spec is None:
        return False
    search, replacement, field_name, regex, match_case = spec
    total = len(note_ids)

    (
        CollectionOp(
            parent,
            lambda c: c.find_and_replace(
                note_ids=note_ids,
                search=search,
                replacement=replacement,
                regex=regex,
                field_name=field_name,
                match_case=match_case,
            ),
        )
        .success(lambda out: _toast(parent, f"Replaced in {out.count} of {total} notes"))
        .run_in_background(initiator=parent)
    )
    return True


def open_change_notetype(parent, col, cids) -> None:
    """Open Anki's Change Notetype dialog for the notes behind *cids*.

    The dialog enforces the single-source-notetype rule itself (it warns on
    a mixed selection) and runs its own op, so the page refresh arrives via
    the normal pipeline (changes.notetype → full re-render).
    """
    from aqt.changenotetype import change_notetype_dialog

    note_ids = _note_ids(col, cids)
    if not note_ids:
        return
    change_notetype_dialog(parent=parent, note_ids=note_ids)


def open_create_copy(col, cids) -> None:
    """Open Anki's Add dialog filled in from the note behind the first of
    *cids*, for the deck that card is in (Anki's Notes > Create Copy).

    Nothing is added here: the dialog's own Add runs the op.
    """
    card = col.get_card(CardId(int(cids[0])))
    dialogs.open("AddCards", mw).set_note(card.note(), card.current_deck_id())


def open_export_notes(parent, col, cids) -> None:
    """Open Anki's Export dialog for the notes behind *cids* (Anki's
    Notes > Export Notes). The dialog does the export; nothing changes here.
    """
    from aqt.import_export.exporting import ExportDialog

    note_ids = _note_ids(col, cids)
    if note_ids:
        ExportDialog(mw, nids=note_ids, parent=parent)


def prompt_change_deck(parent, col, cids) -> int | None:
    """Prompt for a target deck for *cids*; returns its id or None."""
    choices = [d.name for d in col.decks.all_names_and_ids(include_filtered=False)]
    choices.sort(key=str.lower)
    if not choices:
        return None
    try:
        cur_name = col.decks.name(col.get_card(cids[0]).did)
    except Exception:
        cur_name = ""
    start = choices.index(cur_name) if cur_name in choices else 0
    name, ok = QInputDialog.getItem(
        parent, "Change Deck", "Move to deck:", choices, start, False
    )
    if not ok or not name:
        return None
    did = col.decks.id(name)
    return int(did) if did is not None else None


def resolve_normal_deck(col, deck_id: int):
    """The deck for *deck_id*, or None when missing or filtered (dyn).

    Cards can't live in a filtered deck — moving them there directly would
    corrupt scheduling, so move targets must be normal decks.
    """
    try:
        deck = col.decks.get(DeckId(deck_id), default=False)
    except Exception:  # newer Anki raises NotFoundError for unknown ids
        return None
    if not deck or deck.get("dyn"):
        return None
    return deck


def move_cards(parent, col, cids, deck_id: int) -> bool:
    """Start the op moving exactly *cids* to *deck_id* (False = bad target)."""
    deck = resolve_normal_deck(col, deck_id)
    if deck is None:
        return False
    card_ids = [CardId(int(c)) for c in cids]
    _start_op(
        parent, lambda c: c.set_deck(card_ids, DeckId(deck_id)),
        f"Moved {_cards_label(len(card_ids))} to {deck['name']}",
    )
    return True


def confirm_delete(parent, count: int) -> bool:
    """Ask before deleting *count* card(s); True to proceed."""
    label = _cards_label(count)
    confirm = QMessageBox.question(
        parent, "Delete Cards",
        f"Delete {label}? (This can be undone with Ctrl+Z.)",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    return confirm == QMessageBox.StandardButton.Yes


def delete_cards(parent, col, cids) -> bool:
    """Confirm, then start the op removing card(s) + newly orphaned notes."""
    if not confirm_delete(parent, len(cids)):
        return False
    card_ids = [CardId(int(c)) for c in cids]
    _start_op(
        parent, lambda c: c.remove_cards_and_orphaned_notes(card_ids),
        f"Deleted {_cards_label(len(card_ids))}",
    )
    return True
