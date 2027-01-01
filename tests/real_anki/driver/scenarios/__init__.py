"""The scenarios, in the order they run.

Each one is a generator taking the driver's Context: it yields steps (see
steps.py) and records what it finds with ctx.check, ctx.metric and ctx.shot.
Every scenario starts from common.ready(), so one that fails or is skipped
leaves nothing behind for the next.
"""
from . import actions, dialogs, layout, lifecycle, navigation, opening, selection, styles

SCENARIOS = [
    opening.open_browser,
    opening.scroll_through_deck,
    layout.columns_and_densities,
    layout.card_menu_on_screen,
    navigation.click_deck_in_tree,
    navigation.search_and_clear,
    navigation.tag_filter,
    navigation.notes_mode,
    navigation.table_view,
    navigation.invalid_search,
    navigation.sidebar_sections,
    navigation.sidebar_tags,
    selection.select_cards,
    selection.toast_above_selection_bar,
    selection.flag_keeps_selection,
    actions.suspend_and_unsuspend,
    actions.flag,
    actions.bury,
    actions.toggle_mark_with_ctrl_k,
    actions.set_due_date_then_forget,
    actions.grade_now,
    dialogs.detail_overlay,
    dialogs.inline_edit,
    dialogs.open_anki_editor,
    dialogs.create_copy,
    dialogs.find_and_replace,
    dialogs.change_notetype_opens,
    dialogs.export_dialogs,
    dialogs.filtered_deck_dialog,
    dialogs.find_duplicates,
    styles.notetype_styles,
    lifecycle.close_and_reopen,
    lifecycle.close_profile_with_browser_open,
]
