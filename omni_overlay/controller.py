"""Connects the overlay to Anki: what to show, hotkey actions, reminder."""
import aqt
from aqt import gui_hooks
from aqt.qt import QAction, QApplication, QTimer
from aqt.utils import tooltip

from . import config, hotkeys, render
from .window import OverlayWindow

overlay = None
_reminder = None
_menu_added = False
_refresh_pending = False


def mw():
    return aqt.mw


# --- what to show ------------------------------------------------------------------

def deck_names_for_card(card):
    """Decks whose settings apply to a card, most specific first: its deck and
    that deck's parents, then (in a filtered deck) its home deck and parents."""
    names = []
    for did in (card.did, getattr(card, "odid", 0)):
        if not did:
            continue
        deck = mw().col.decks.get(did, default=False)
        if not deck:
            continue
        for name in config.deck_chain(deck["name"]):
            if name not in names:
                names.append(name)
    return names


def due_count():
    """Cards due today in the selected deck, or None if unknown."""
    try:
        return sum(mw().col.sched.counts())
    except Exception:
        return None


def _counter_html():
    try:
        current, counts = mw().reviewer._v3.counts()
    except Exception:
        return ""
    return render.counts_html(counts, current)


def card_page(card, is_answer, conf):
    """The overlay page for a card, rendered like Anki's reviewer renders it."""
    from anki.sound import strip_av_refs

    html = card.answer() if is_answer else card.question()
    html = mw().col.media.escape_media_filenames(strip_av_refs(html))
    # the reviewer's filter, e.g. Better Markdown escapes HTML in fenced code here
    try:
        html = gui_hooks.card_will_show(html, card, "reviewAnswer" if is_answer else "reviewQuestion")
    except Exception as e:
        print("Omni-Overlay: card_will_show failed:", e)
    front, back = config.resolve_sizes(conf, deck_names_for_card(card))
    return render.build_page(
        render.mark_front_back(html, is_answer), mw().serverURL(),
        card_css=card.note().note_type()["css"], card_classes=f"card{card.ord + 1}",
        front_pct=front, back_pct=back,
        opacity_pct=config.number(conf.get("opacity"), 88, 0, 100),
        counter_html=_counter_html() if conf.get("show_counts", True) else "")


def refresh():
    """Re-render soon (coalesces bursts of hooks into one render)."""
    global _refresh_pending
    if overlay is None or _refresh_pending:
        return
    _refresh_pending = True
    QTimer.singleShot(60, _render)


def _render():
    global _refresh_pending
    _refresh_pending = False
    if overlay is None or mw() is None:
        return
    conf = config.get()
    m = mw()
    opacity = config.number(conf.get("opacity"), 88, 0, 100)
    if not m.col:
        overlay.set_page(render.status_page("Not reviewing", "about:blank", opacity), "about:blank")
        return
    base = m.serverURL()
    if m.state != "review" or not m.reviewer.card:
        text = "No cards due" if m.state == "overview" and due_count() == 0 else "Not reviewing"
        overlay.set_page(render.status_page(text, base, opacity), base)
        return
    card = m.reviewer.card
    overlay.set_page(card_page(card, m.reviewer.state == "answer", conf), base)


# --- actions ---------------------------------------------------------------------

def start_review():
    """Start reviewing the selected deck from the deck list or deck overview."""
    m = mw()
    if m.col and m.state in ("overview", "deckBrowser"):
        m.col.startTimebox()
        m.moveToState("review")


def toggle():
    if overlay is None:
        return
    if overlay.isVisible():
        overlay.hide()
        if mw().state == "review":
            mw().moveToState("overview")
        return
    if not mw().col:
        return  # no profile open
    overlay.show()
    start_review()
    refresh()


def _review_action(fn):
    """Wrap a reviewer action for a global hotkey."""
    def run():
        # Anki in front: its own shortcuts handle the key (pynput would answer twice)
        if QApplication.activeWindow() is not None:
            return
        m = mw()
        if overlay is not None and overlay.isVisible() and m.state == "review" and m.reviewer.card:
            fn()
    return run


def _show_answer():
    if mw().reviewer.state == "question":
        mw().reviewer._showAnswer()


def callbacks():
    """Hotkey action name -> function to call on Qt's main thread."""
    r = lambda: mw().reviewer  # noqa: E731
    actions = {
        "toggle": toggle,
        "show_answer": _review_action(_show_answer),
        "again": _review_action(lambda: r()._answerCard(1)),
        "hard": _review_action(lambda: r()._answerCard(2)),
        "good": _review_action(lambda: r()._answerCard(3)),
        "easy": _review_action(lambda: r()._answerCard(4)),
        "replay_audio": _review_action(lambda: r().replayAudio()),
        "undo": _review_action(lambda: mw().undo()),
    }
    # pynput calls back on its own thread; always hop to Qt's main thread
    return {name: (lambda f=f: mw().taskman.run_on_main(f)) for name, f in actions.items()}


def start_hotkeys():
    bad = hotkeys.start(config.get().get("hotkeys", {}), callbacks())
    if bad:
        names = ", ".join(hotkeys.ACTIONS[n] for n in bad)
        tooltip(f"Omni-Overlay: ignored hotkeys this system can't use: {names}. "
                "Check Tools → Add-ons → Omni-Overlay → Config.", period=8000)


# --- reminder ------------------------------------------------------------------

def restart_reminder():
    global _reminder
    if _reminder is None:
        _reminder = QTimer()  # kept alive by this module, not tied to a widget's lifetime
        _reminder.timeout.connect(on_reminder)
    _reminder.stop()
    minutes = config.number(config.get().get("reminder_minutes"), 0, 0, 24 * 60)
    if minutes > 0:
        _reminder.start(int(minutes * 60 * 1000))


def on_reminder():
    """Bring the overlay back when cards are due and you're in another app."""
    if overlay is None or overlay.isVisible() or not mw().col:
        return
    if mw().state not in ("overview", "deckBrowser"):
        return  # e.g. reviewing in Anki's own window
    if QApplication.activeWindow() is not None:
        return  # Anki is in front; don't interrupt
    if (due_count() or 0) > 0:
        toggle()


# --- lifecycle ------------------------------------------------------------------

def apply_settings():
    if overlay is not None:
        overlay.apply_settings()
    start_hotkeys()
    restart_reminder()
    refresh()


def on_config_edited(_new_conf):
    """Tools → Add-ons → Config was saved."""
    config.invalidate()
    apply_settings()


def _init_overlay():
    global overlay
    if not mw().col:
        return
    if overlay is None:
        overlay = OverlayWindow()
    else:
        overlay.apply_settings()
    if config.get().get("show_on_startup", True):
        overlay.show()
        refresh()
    else:
        overlay.hide()
    start_hotkeys()
    restart_reminder()


def _startup_notice():
    if hotkeys.IS_MAC:
        if not hotkeys.check_accessibility():
            tooltip("Omni-Overlay: allow Anki under System Settings → Privacy & Security → "
                    "Accessibility, then restart Anki, so hotkeys work in other apps.", period=10000)
        return
    text = hotkeys.platform_notice()
    if text:
        tooltip(text, period=10000)


def reset_position():
    """Back to the corner from the settings after the overlay was dragged."""
    conf = dict(config.get())
    conf.update(x=None, y=None, grow="down")
    config.save(conf)
    if overlay is not None:
        overlay.apply_settings()


def _open_settings():
    from .settings_dialog import SettingsDialog
    SettingsDialog(mw()).exec()


def on_profile_open():
    global _menu_added
    QTimer.singleShot(800, _init_overlay)
    QTimer.singleShot(1500, _startup_notice)
    if not _menu_added:  # profile_did_open fires again after switching profiles
        _menu_added = True
        toggle_action = QAction("Omni-Overlay: Show/Hide", mw())
        toggle_action.triggered.connect(toggle)
        mw().form.menuTools.addAction(toggle_action)
        settings_action = QAction("Omni-Overlay: Text Size…", mw())
        settings_action.triggered.connect(_open_settings)
        mw().form.menuTools.addAction(settings_action)
        reset_action = QAction("Omni-Overlay: Reset Position", mw())
        reset_action.triggered.connect(reset_position)
        mw().form.menuTools.addAction(reset_action)
        mw().addonManager.setConfigUpdatedAction(config.ADDON, on_config_edited)


def on_profile_close():
    if _reminder is not None:
        _reminder.stop()
    hotkeys.stop()
    if overlay is not None:
        overlay.hide()


def on_state_change(_new_state, _old_state):
    # e.g. the last card was answered: don't leave a stale card up
    if overlay is not None and overlay.isVisible():
        refresh()
