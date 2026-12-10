"""Global hotkeys.

macOS: an NSEvent global monitor on the main thread. (pynput's listener
thread calls a keyboard-layout API that macOS only allows on the main thread
and crashes Anki.) Needs Anki to be allowed under Accessibility.

Windows / Linux (X11): pynput, bundled in ./vendor with python-xlib and six,
so the add-on never runs pip inside Anki.

Hotkey strings use pynput's format: "<ctrl>+<shift>+o", "3", "<f5>".
"""
import os
import sys

IS_MAC = sys.platform == "darwin"

# name -> label shown in messages, in the order actions are registered
ACTIONS = {
    "toggle": "Show/hide",
    "show_answer": "Show answer",
    "again": "Again",
    "hard": "Hard",
    "good": "Good",
    "easy": "Easy",
    "replay_audio": "Replay audio",
    "undo": "Undo",
}


def normalize(key):
    """Canonical hotkey string, or None if unset."""
    if not key or not isinstance(key, str) or key.strip().lower() == "none":
        return None
    # pynput calls the Windows/Super key <cmd>; accept <meta>/<win>/<super> too
    key = key.strip().lower()
    for alias in ("<meta>", "<win>", "<super>"):
        key = key.replace(alias, "<cmd>")
    return key


MODIFIERS = ("<ctrl>", "<shift>", "<alt>", "<cmd>")


def split(key):
    """(modifiers, key) for "<mod>+…+key", or None if it isn't of that form:
    any number of different modifiers, then exactly one key that isn't one."""
    k = normalize(key)
    parts = k.split("+") if k else []
    if not parts or "" in parts:
        return None
    *mods, last = parts
    if any(m not in MODIFIERS for m in mods) or len(set(mods)) != len(mods) or last in MODIFIERS:
        return None
    return mods, last


def duplicates(hotkeys):
    """Action names whose hotkey is also used by another action."""
    seen, dups = {}, []
    for name in ACTIONS:
        k = normalize(hotkeys.get(name))
        if not k:
            continue
        if k in seen:
            dups += [n for n in (seen[k], name) if n not in dups]
        else:
            seen[k] = name
    return dups


def bind(hotkeys, callbacks):
    """{normalized key: callback} for every action with a key. If two actions
    share a key, the first in ACTIONS order keeps it."""
    bound = {}
    for name in ACTIONS:
        k = normalize(hotkeys.get(name))
        if k and k not in bound and name in callbacks:
            bound[k] = callbacks[name]
    return bound


# --- macOS --------------------------------------------------------------------

if IS_MAC:
    import AppKit

    _MODS = {
        "<ctrl>": AppKit.NSEventModifierFlagControl,
        "<shift>": AppKit.NSEventModifierFlagShift,
        "<alt>": AppKit.NSEventModifierFlagOption,
        "<cmd>": AppKit.NSEventModifierFlagCommand,
    }
    _MOD_MASK = 0
    for _flag in _MODS.values():
        _MOD_MASK |= _flag
    # macOS virtual key codes (Carbon kVK_*) for keys without a printable character
    _KEYCODES = {
        "<delete>": (51, 117), "<backspace>": (51,), "<enter>": (36, 76), "<esc>": (53,),
        "<space>": (49,), "<tab>": (48,), "<caps_lock>": (57,),
        "<home>": (115,), "<end>": (119,), "<page_up>": (116,), "<page_down>": (121,),
        "<left>": (123,), "<right>": (124,), "<down>": (125,), "<up>": (126,),
    }
    for _i, _code in enumerate((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111,
                                105, 107, 113, 106, 64, 79, 80, 90), start=1):  # F1 … F20
        _KEYCODES[f"<f{_i}>"] = (_code,)

    def mac_parse(hotkey):
        """(modifier flags, key) or None if the hotkey can't be used on macOS."""
        parts = split(hotkey)
        if parts is None:
            return None
        mods = 0
        for p in parts[0]:
            mods |= _MODS[p]
        key = parts[1]
        if key.startswith("<") and key not in _KEYCODES:
            return None
        if not key.startswith("<") and len(key) != 1:
            return None
        return mods, key

    def _base_characters(event):
        """The key's character without Shift/Option applied (Shift+1 -> '1')."""
        try:
            chars = event.charactersByApplyingModifiers_(0)
            if chars:
                return chars
        except Exception:
            pass
        return event.charactersIgnoringModifiers() or ""

    def mac_matches(event, spec, is_flags_changed):
        mods, key = spec
        if key == "<caps_lock>":
            # Caps Lock only arrives as a flagsChanged event; its own flag
            # isn't in _MOD_MASK, so this compares the other modifiers held
            return (is_flags_changed and event.keyCode() == 57
                    and (event.modifierFlags() & _MOD_MASK) == mods)
        if is_flags_changed:
            return False
        if (event.modifierFlags() & _MOD_MASK) != mods:
            return False
        if key in _KEYCODES:
            return event.keyCode() in _KEYCODES[key]
        return _base_characters(event).lower() == key

    class _MacBackend:
        def __init__(self):
            self._monitor = None
            self._handler = None  # keep the Python callback alive

        def start(self, bound):
            self.stop()
            specs = [(mac_parse(k), cb) for k, cb in bound.items()]
            specs = [(s, cb) for s, cb in specs if s]

            def handler(event):
                try:
                    is_flags = event.type() == AppKit.NSEventTypeFlagsChanged
                    if not is_flags and event.isARepeat():
                        return
                    for spec, cb in specs:
                        if mac_matches(event, spec, is_flags):
                            cb()
                            return
                except Exception as e:
                    print("Omni-Overlay hotkey error:", e)

            self._handler = handler
            self._monitor = AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                AppKit.NSEventMaskKeyDown | AppKit.NSEventMaskFlagsChanged, handler)

        def stop(self):
            if self._monitor is not None:
                AppKit.NSEvent.removeMonitor_(self._monitor)
            self._monitor = None
            self._handler = None

        @staticmethod
        def is_valid(key):
            return mac_parse(key) is not None

    def check_accessibility():
        """Ask macOS for Accessibility access (shows the system prompt once).
        Returns True if granted."""
        try:
            from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
            return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}))
        except Exception:
            return True


# --- Windows / Linux ----------------------------------------------------------

PYNPUT_ERROR = ""
keyboard = None
if not IS_MAC:
    _VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
    # at the END of sys.path: a copy already installed in Anki's environment wins
    if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
        sys.path.append(_VENDOR)
    try:
        from pynput import keyboard
    except Exception as e:  # e.g. no X server for the xorg backend
        keyboard = None
        PYNPUT_ERROR = str(e)
        print("Omni-Overlay: global hotkeys unavailable:", e)


class PynputMatcher:
    """Decides which hotkey a pynput key event triggers, like the macOS
    backend: a hotkey fires when its key is pressed while exactly its
    modifiers are held. (pynput's own GlobalHotKeys also fires "3" for
    Shift+3 and "<caps_lock>" for Ctrl+Caps Lock.) Other keys held at the same
    time, e.g. W while walking in a game, don't matter; holding a key down
    fires once.

    canonical is the listener's canonical(): it turns left/right modifiers
    into one and keys into the unshifted character, as HotKey.parse does."""

    def __init__(self, bound, canonical):
        self._canonical = canonical
        self._modifiers = {keyboard.Key.ctrl, keyboard.Key.shift, keyboard.Key.alt, keyboard.Key.cmd}
        self._hotkeys = []
        for k, cb in bound.items():
            *mods, key = keyboard.HotKey.parse(k)
            self._hotkeys.append((frozenset(mods), key, cb))
        self._held = set()

    def press(self, key):
        """The callback to run for this key press, or None."""
        k = self._canonical(key)
        if k in self._held:
            return None  # key repeat while held
        self._held.add(k)
        held_mods = self._held & self._modifiers
        for mods, hotkey_key, cb in self._hotkeys:
            if hotkey_key == k and mods == held_mods:
                return cb
        return None

    def release(self, key):
        self._held.discard(self._canonical(key))


class _PynputBackend:
    def __init__(self):
        self._listener = None

    @staticmethod
    def is_valid(key):
        if split(key) is None:
            return False
        try:
            keyboard.HotKey.parse(key)
            return True
        except Exception:
            return False

    def start(self, bound):
        self.stop()
        valid = {k: cb for k, cb in bound.items() if self.is_valid(k)}
        matcher = None

        # pynput calls back on its own thread; the callbacks hop to Qt's main
        # thread themselves (the controller uses mw.taskman.run_on_main). An
        # exception here would stop pynput's listener, so none may escape.
        def on_press(key, injected):
            try:
                cb = None if injected else matcher.press(key)
                if cb is not None:
                    cb()
            except Exception as e:
                print("Omni-Overlay hotkey error:", e)

        def on_release(key, injected):
            try:
                matcher.release(key)
            except Exception as e:
                print("Omni-Overlay hotkey error:", e)

        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        matcher = PynputMatcher(valid, listener.canonical)
        listener.daemon = True
        listener.start()
        self._listener = listener

    def stop(self):
        if self._listener is not None:
            self._listener.stop()
        self._listener = None


def available():
    return IS_MAC or keyboard is not None


_backend = None


def backend():
    global _backend
    if _backend is None and available():
        _backend = _MacBackend() if IS_MAC else _PynputBackend()
    return _backend


def invalid_keys(hotkeys):
    """Action names whose hotkey can't be used on this system."""
    b = backend()
    if b is None:
        return []
    return [name for name in ACTIONS
            if normalize(hotkeys.get(name)) and not b.is_valid(normalize(hotkeys.get(name)))]


def start(hotkeys, callbacks):
    """(Re)start listening. Returns the names of actions whose key was skipped."""
    b = backend()
    if b is None:
        return []
    bad = invalid_keys(hotkeys)
    usable = {name: hotkeys.get(name) for name in ACTIONS if name not in bad}
    try:
        b.start(bind(usable, callbacks))
    except Exception as e:
        print("Omni-Overlay: could not start the hotkey listener:", e)
    return bad


def stop():
    if _backend is not None:
        _backend.stop()


def platform_notice(is_mac=None, has_hotkeys=None, platform=None, environ=None):
    """Warning text if global hotkeys won't fully work on this system, else ''."""
    is_mac = IS_MAC if is_mac is None else is_mac
    has_hotkeys = available() if has_hotkeys is None else has_hotkeys
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    if is_mac:
        return ""
    if not has_hotkeys:
        return ("Omni-Overlay: global hotkeys are unavailable"
                + (f" ({PYNPUT_ERROR})" if PYNPUT_ERROR else "")
                + ". Use Tools → Omni-Overlay: Show/Hide instead.")
    if platform.startswith("linux") and (environ.get("XDG_SESSION_TYPE") == "wayland"
                                         or environ.get("WAYLAND_DISPLAY")):
        return ("Omni-Overlay: on Wayland, global hotkeys only work while an X11 (XWayland) app is "
                "in front, and some desktops (e.g. GNOME) don't keep the overlay on top.")
    return ""
