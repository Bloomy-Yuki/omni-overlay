"""Settings. Defaults are in config.json; Anki stores the user's changes."""
import copy

import aqt

ADDON = __name__.split(".")[0]

DEFAULTS = {
    "front_size": 100,
    "back_size": 100,
    "deck_sizes": {},
    "width": 460,
    "max_height": 420,
    "corner": "top-right",
    "margin": 24,
    "x": None,
    "y": None,
    "grow": "down",
    "opacity": 88,
    "show_counts": True,
    "click_through": False,
    "show_on_startup": True,
    "reminder_minutes": 0,
    "hotkeys": {
        "toggle": "<ctrl>+<shift>+o",
        "show_answer": "<caps_lock>",
        "again": "1",
        "hard": "2",
        "good": "3",
        "easy": "4",
        "replay_audio": "5",
        "undo": "<delete>",
    },
}

CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")

_cache = None


def merge(stored):
    """DEFAULTS overlaid with a stored config; unknown keys are kept."""
    conf = copy.deepcopy(DEFAULTS)
    if not isinstance(stored, dict):
        return conf
    for key, value in stored.items():
        if key == "hotkeys" and isinstance(value, dict):
            conf["hotkeys"].update(value)
        elif key == "deck_sizes":
            conf["deck_sizes"] = {str(d): dict(s) for d, s in (value or {}).items() if isinstance(s, dict)} \
                if isinstance(value, dict) else {}
        else:
            conf[key] = value
    return conf


def get():
    global _cache
    if _cache is None:
        stored = None
        try:
            stored = aqt.mw.addonManager.getConfig(ADDON)
        except Exception:
            pass
        _cache = merge(stored)
    return _cache


def save(conf):
    aqt.mw.addonManager.writeConfig(ADDON, conf)
    invalidate()


def invalidate():
    global _cache
    _cache = None


# --- value helpers -----------------------------------------------------------

def is_positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def number(value, default, low=None, high=None):
    """value as a number within [low, high], or default if it isn't a number."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return default
    if low is not None:
        value = max(low, value)
    if high is not None:
        value = min(high, value)
    return value


def deck_chain(name):
    """'A::B::C' -> ['A::B::C', 'A::B', 'A'], most specific first."""
    parts = (name or "").split("::")
    if not parts[0]:
        return []
    return ["::".join(parts[:i]) for i in range(len(parts), 0, -1)]


def resolve_sizes(conf, deck_names):
    """(front %, back %) for a card whose decks are deck_names (most specific
    first). Each value comes from the first deck that sets it, else the global
    setting. Front and back are resolved independently."""
    result = {}
    for side in ("front", "back"):
        value = None
        for name in deck_names:
            entry = conf.get("deck_sizes", {}).get(name) or {}
            if is_positive_number(entry.get(side)):
                value = entry[side]
                break
        if value is None:
            value = conf.get(f"{side}_size")
            if not is_positive_number(value):
                value = 100
        result[side] = value
    return result["front"], result["back"]
