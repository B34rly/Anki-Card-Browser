"""Construction of CardBrowserWidget's panels.

Each builder creates one panel's controls, stores the ones the widget needs
later as attributes on it (the same convention as filter_bar's
build_filter_panel), wires their signals to the widget's handlers and
returns the panel. No behaviour lives here.
"""
from __future__ import annotations

from aqt.qt import (
    QComboBox,
    QCompleter,
    QHBoxLayout,
    QKeySequence,
    QLabel,
    QLineEdit,
    QPushButton,
    QShortcut,
    QStringListModel,
    QTimer,
    QToolButton,
    QVBoxLayout,
    QWidget,
    Qt,
)

from ..sidebar import SidebarTree
from .style import _SVG_DUPLICATES, _svg_icon


def build_deck_panel(widget) -> QWidget:
    """Left panel: deck dropdown, sidebar filter + mode/refresh/undo/duplicates
    buttons, and the sidebar tree."""
    left_panel = QWidget()
    left_panel.setMinimumWidth(180)
    left_layout = QVBoxLayout(left_panel)
    left_layout.setContentsMargins(6, 6, 6, 0)
    left_layout.setSpacing(4)

    widget._combo = QComboBox()
    widget._combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    widget._combo.currentIndexChanged.connect(widget._on_deck_changed)
    left_layout.addWidget(widget._combo, 0)

    # Search bar + view/edit toggle on one row
    widget._edit_mode = widget._default_edit_mode
    search_row = QHBoxLayout()
    search_row.setContentsMargins(0, 0, 0, 0)
    search_row.setSpacing(4)
    widget._search = QLineEdit()
    # The box is narrow at the panel's default width: the placeholder is
    # kept short, and the tooltip and accessible name say the rest.
    widget._search.setPlaceholderText("Filter…")
    widget._search.setAccessibleName("Filter the sidebar")
    widget._search.setToolTip(
        "Shows only the sidebar rows whose name contains this text: decks, "
        "tags, flags, note types, saved searches. To search card content, "
        "use the search box above the grid (Ctrl+F)."
    )
    widget._search.setClearButtonEnabled(True)
    # Filtering reads every tag name: once per pause in typing, not per key.
    widget._sidebar_filter_timer = QTimer()
    widget._sidebar_filter_timer.setSingleShot(True)
    widget._sidebar_filter_timer.setInterval(200)
    widget._sidebar_filter_timer.timeout.connect(widget._filter_sidebar)
    widget._search.textChanged.connect(lambda: widget._sidebar_filter_timer.start())
    widget._search.returnPressed.connect(widget._filter_sidebar)
    search_row.addWidget(widget._search, 1)
    widget._mode_btn = QToolButton()
    widget._mode_btn.setCheckable(True)
    widget._mode_btn.setToolTip("Toggle between View and Edit mode")
    widget._mode_btn.toggled.connect(widget._on_mode_toggled)
    widget._update_mode_icon()
    search_row.addWidget(widget._mode_btn, 0)

    widget._refresh_btn = QToolButton()
    widget._refresh_btn.setToolTip("Refresh")
    widget._refresh_btn.clicked.connect(widget._refresh_current_deck)
    widget._update_refresh_icon()
    search_row.addWidget(widget._refresh_btn, 0)

    # Undo/redo: same ops as Anki's Edit menu, surfaced in the browser
    # (the window host has no menu bar; it adds Ctrl+Z/Ctrl+Shift+Z).
    widget._undo_btn = QToolButton()
    widget._undo_btn.clicked.connect(widget.trigger_undo)
    search_row.addWidget(widget._undo_btn, 0)
    widget._redo_btn = QToolButton()
    widget._redo_btn.clicked.connect(widget.trigger_redo)
    search_row.addWidget(widget._redo_btn, 0)
    widget._update_undo_actions()

    # Here, not in the filter toolbar: this row has width to spare under the
    # panel's minimum, and the toolbar rows have none.
    widget._duplicates_btn = QToolButton()
    widget._duplicates_btn.setIcon(_svg_icon(_SVG_DUPLICATES.format(
        color=widget.palette().windowText().color().name()
    )))
    widget._duplicates_btn.setAccessibleName("Find duplicates")
    widget._duplicates_btn.setToolTip(
        "Find duplicates: notes that repeat a field's value "
        "(Anki's Find Duplicates)"
    )
    widget._duplicates_btn.clicked.connect(widget._open_find_duplicates)
    search_row.addWidget(widget._duplicates_btn, 0)

    left_layout.addLayout(search_row)

    widget._sidebar = SidebarTree()
    widget._sidebar.deck_selected.connect(widget._on_tree_deck_selected)
    widget._sidebar.subdeck_created.connect(widget._refresh_current_deck)
    widget._sidebar.cards_dropped.connect(widget._on_sidebar_drop)
    widget._sidebar.search_requested.connect(widget.join_search)
    left_layout.addWidget(widget._sidebar, 1)
    return left_panel


def build_search_row(widget) -> QWidget:
    """Toolbar row 1: card search, saved searches, match count, state chips."""
    row1 = QWidget()
    row1_layout = QHBoxLayout(row1)
    row1_layout.setContentsMargins(8, 6, 8, 2)
    row1_layout.setSpacing(6)

    widget._card_search = QLineEdit()
    widget._card_search.setPlaceholderText("Search cards…  (Ctrl+F)")
    widget._card_search.setToolTip(
        "Searches the deck being shown, with Anki's search syntax:\n"
        "dog cat · \"a phrase\" · dog or cat · -dog · d*g · front:dog\n"
        "tag:leech · is:due · flag:1 · added:7 · prop:ivl>=10 · re:\\d+\n"
        "Ctrl+F or / focuses this box from anywhere."
    )
    widget._card_search.setClearButtonEnabled(True)
    # Recent committed queries feed an inline completer (and the ☆ menu).
    widget._history_model = QStringListModel()
    completer = QCompleter(widget._history_model, widget._card_search)
    completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    completer.setFilterMode(Qt.MatchFlag.MatchContains)
    widget._card_search.setCompleter(completer)
    widget._card_search.editingFinished.connect(widget._commit_search)
    widget._saved_search_btn = QPushButton("☆")
    widget._saved_search_btn.setObjectName("sortDirBtn")
    widget._saved_search_btn.setToolTip("Saved searches")
    widget._saved_search_btn.clicked.connect(widget._open_saved_searches)
    widget._search_timer = QTimer()
    widget._search_timer.setSingleShot(True)
    widget._search_timer.setInterval(300)
    widget._search_timer.timeout.connect(widget._apply_filters)
    widget._card_search.textChanged.connect(lambda: widget._search_timer.start())
    # The box takes the row's spare width, so the chips end at the right edge.
    row1_layout.addWidget(widget._card_search, 1)
    row1_layout.addWidget(widget._saved_search_btn)

    # Live match count ("17 matches") — visible only while filtering.
    widget._match_label = QLabel("")
    widget._match_label.setObjectName("matchCount")
    widget._match_label.setVisible(False)
    widget._search_error = ""  # Anki's message while the box's query is invalid
    row1_layout.addWidget(widget._match_label)

    # Ctrl+F from anywhere in the browser focuses the search box (the
    # page JS bridges the same for Ctrl+F// while the webview has focus).
    shortcut = QShortcut(QKeySequence.StandardKey.Find, widget)
    shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut.activated.connect(widget._focus_search)
    # Anki's browser keys for a filtered deck from the search (the page JS
    # bridges the same); with Alt it becomes the deck's second filter.
    for keys, second in (("Ctrl+G", False), ("Ctrl+Alt+G", True)):
        shortcut = QShortcut(QKeySequence(keys), widget)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(
            lambda second=second: widget.create_filtered_deck(second)
        )

    sep1 = QLabel("│")
    sep1.setObjectName("filterLabel")
    row1_layout.addWidget(sep1)

    widget._chip_buttons: dict[str, QPushButton] = {}
    chip_labels = {
        "new": ("New", "Cards never studied"),
        "learning": ("Learning", "Cards in the learning/relearning step"),
        "due": ("Due", "Review cards due today or earlier"),
        "upcoming": ("Upcoming", "Review cards due in the future"),
        "suspended": ("Suspended", "Manually suspended cards"),
        "buried": ("Buried", "Cards buried until tomorrow"),
    }
    for key, (label, tip) in chip_labels.items():
        btn = QPushButton(label)
        btn.setObjectName("filterChip")
        btn.setCheckable(True)
        btn.setToolTip(f"Show only: {tip}")
        btn.toggled.connect(widget._on_chip_toggled)
        row1_layout.addWidget(btn)
        widget._chip_buttons[key] = btn

    return row1


def build_view_row(widget) -> QWidget:
    """Toolbar row 2: filter toggle, collapse/expand, active-filter chips,
    view and density controls, sort, shortcut help."""
    row2 = QWidget()
    row2_layout = QHBoxLayout(row2)
    row2_layout.setContentsMargins(8, 2, 8, 4)
    row2_layout.setSpacing(6)

    widget._filter_btn = QPushButton("⚙ Filters")
    widget._filter_btn.setObjectName("filterToggle")
    widget._filter_btn.setToolTip(
        "Advanced filters: tag, flag, notetype, and ease / interval / "
        "lapse / review ranges"
    )
    widget._filter_btn.clicked.connect(widget._toggle_filter_panel)
    row2_layout.addWidget(widget._filter_btn)

    for glyph, tip, collapsed in (
        ("⊟", "Collapse all subdecks", True),
        ("⊞", "Expand all subdecks", False),
    ):
        btn = QPushButton(glyph)
        btn.setObjectName("sortDirBtn")
        btn.setToolTip(tip)
        btn.clicked.connect(
            lambda _=False, c=collapsed: widget.tray.set_all_collapsed(c)
        )
        row2_layout.addWidget(btn)

    # Active advanced filters as removable chips (see filter_bar).
    chips_box = QWidget()
    widget._active_chips_layout = QHBoxLayout(chips_box)
    widget._active_chips_layout.setContentsMargins(0, 0, 0, 0)
    widget._active_chips_layout.setSpacing(4)
    row2_layout.addWidget(chips_box)
    row2_layout.addStretch(1)

    # Grid / table view toggle (persisted per collection)
    widget._view_btn = QToolButton()
    widget._view_btn.clicked.connect(widget._on_view_toggled)
    widget._update_view_icon()
    row2_layout.addWidget(widget._view_btn)

    # Grid density (persisted per collection; applied live, no re-render)
    widget._density_combo = QComboBox()
    widget._density_combo.addItem("Compact", userData="compact")
    widget._density_combo.addItem("Comfortable", userData="comfortable")
    widget._density_combo.addItem("Spacious", userData="spacious")
    widget._density_combo.setCurrentIndex(1)
    widget._density_combo.setToolTip("Grid density")
    widget._density_combo.currentIndexChanged.connect(
        lambda _i: widget.tray.set_density(widget._density_combo.currentData())
    )
    row2_layout.addWidget(widget._density_combo)

    sort_label = QLabel("Sort:")
    sort_label.setObjectName("filterLabel")
    row2_layout.addWidget(sort_label)
    widget._sort_combo = QComboBox()
    widget._sort_combo.addItem("Deck order", userData="deck")
    widget._sort_combo.addItem("Due date", userData="due")
    widget._sort_combo.addItem("Card state", userData="state")
    widget._sort_combo.addItem("Sort field", userData="sort_field")
    widget._sort_combo.addItem("Ease", userData="ease")
    widget._sort_combo.addItem("Interval", userData="interval")
    widget._sort_combo.addItem("Lapse count", userData="lapses")
    widget._sort_combo.addItem("Review count", userData="reps")
    widget._sort_combo.addItem("Created", userData="created")
    widget._sort_combo.addItem("Last modified", userData="modified")
    widget._sort_combo.setMinimumWidth(120)
    widget._sort_combo.currentIndexChanged.connect(widget._apply_filters)
    row2_layout.addWidget(widget._sort_combo)

    widget._sort_dir_btn = QPushButton()
    widget._sort_dir_btn.setObjectName("sortDirBtn")
    widget._sort_ascending = True
    widget._sort_dir_btn.setToolTip("Toggle ascending / descending")
    widget._sort_dir_btn.clicked.connect(widget._on_sort_dir_clicked)
    widget._update_sort_dir_icon()
    row2_layout.addWidget(widget._sort_dir_btn)

    widget._help_btn = QPushButton("?")
    widget._help_btn.setObjectName("sortDirBtn")
    widget._help_btn.setToolTip("Keyboard shortcuts (or press ? in the grid)")
    widget._help_btn.clicked.connect(lambda: widget.tray.show_shortcuts())
    row2_layout.addWidget(widget._help_btn)
    return row2
