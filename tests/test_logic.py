"""Logic tests (no windows). Run with Anki's Python, see README."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from omni_overlay import config, hotkeys, render  # noqa: E402


class Config(unittest.TestCase):
    def test_merge_keeps_defaults_and_unknown_keys(self):
        conf = config.merge({"width": 600, "hotkeys": {"good": "g"}, "future": 1})
        self.assertEqual(conf["width"], 600)
        self.assertEqual(conf["hotkeys"]["good"], "g")
        self.assertEqual(conf["hotkeys"]["again"], "1")  # other hotkeys keep defaults
        self.assertEqual(conf["future"], 1)
        self.assertEqual(config.DEFAULTS["hotkeys"]["good"], "3")  # defaults untouched

    def test_merge_bad_input(self):
        self.assertEqual(config.merge(None), config.DEFAULTS)
        self.assertEqual(config.merge({"deck_sizes": "x"})["deck_sizes"], {})
        self.assertEqual(config.merge({"deck_sizes": {"A": 5, "B": {"front": 90}}})["deck_sizes"],
                         {"B": {"front": 90}})

    def test_number(self):
        self.assertEqual(config.number(150, 100, 0, 100), 100)
        self.assertEqual(config.number("x", 7), 7)
        self.assertEqual(config.number(True, 7), 7)
        self.assertEqual(config.number(None, None), None)

    def test_deck_chain(self):
        self.assertEqual(config.deck_chain("A::B::C"), ["A::B::C", "A::B", "A"])
        self.assertEqual(config.deck_chain("Solo"), ["Solo"])
        self.assertEqual(config.deck_chain(""), [])
        self.assertEqual(config.deck_chain(None), [])


class Sizes(unittest.TestCase):
    conf = config.merge({"front_size": 100, "back_size": 90, "deck_sizes": {
        "Lang": {"front": 70, "back": 0},
        "Lang::Spanish": {"front": 0, "back": 150},
        "Code": {"front": 120},
        "Bad": {"front": "big", "back": True},
    }})

    def test_global(self):
        self.assertEqual(config.resolve_sizes(self.conf, ["Other"]), (100, 90))

    def test_front_and_back_resolved_separately(self):
        self.assertEqual(config.resolve_sizes(self.conf, ["Lang::Spanish", "Lang"]), (70, 150))

    def test_parent_applies_to_subdeck(self):
        self.assertEqual(config.resolve_sizes(self.conf, ["Lang::German", "Lang"]), (70, 90))

    def test_missing_and_invalid_values(self):
        self.assertEqual(config.resolve_sizes(self.conf, ["Code"]), (120, 90))
        self.assertEqual(config.resolve_sizes(self.conf, ["Bad"]), (100, 90))

    def test_invalid_global_falls_back_to_100(self):
        conf = config.merge({"front_size": 0, "back_size": "x"})
        self.assertEqual(config.resolve_sizes(conf, []), (100, 100))


class FrontBackSplit(unittest.TestCase):
    mark = staticmethod(render.mark_front_back)

    def test_question(self):
        self.assertEqual(self.mark("Q", False), '<div class="omni-front">Q</div>')

    def test_answer_split(self):
        self.assertEqual(self.mark("<style>x</style>Q<hr id=answer>A", True),
                         '<div class="omni-front"><style>x</style>Q</div><hr id=answer>'
                         '<div class="omni-back">A</div>')

    def test_quotes_and_self_closing(self):
        self.assertEqual(self.mark("Q<br>x<hr id='answer'/>A <img src=a.png>", True),
                         "<div class=\"omni-front\">Q<br>x</div><hr id='answer'/>"
                         "<div class=\"omni-back\">A <img src=a.png></div>")

    def test_multiline(self):
        html = "<div>\nQ\n</div>\n<hr id=answer>\n<div>\nA\n</div>"
        out = self.mark(html, True)
        self.assertTrue(out.startswith('<div class="omni-front"><div>\nQ\n</div>\n</div><hr id=answer>'))
        self.assertTrue(out.endswith('<div class="omni-back">\n<div>\nA\n</div></div>'))

    def test_nested_divider_is_not_split(self):
        self.assertEqual(self.mark("<div>Q<hr id=answer>A</div>", True),
                         '<div class="omni-back"><div>Q<hr id=answer>A</div></div>')

    def test_script_contents_ignored(self):
        out = self.mark("<script>var s='<div>';</script>Q<hr id=answer>A", True)
        self.assertTrue(out.startswith('<div class="omni-front"><script>'))
        self.assertTrue(out.endswith('<div class="omni-back">A</div>'))


class Page(unittest.TestCase):
    def page(self, body="<div class='omni-front'>Q</div>", **kw):
        return render.build_page(body, "http://127.0.0.1:1234/", **kw)

    def test_sizes_classes_and_images(self):
        p = self.page(card_css=".card{font-family:x}", card_classes="card2", front_pct=130, back_pct=80)
        self.assertIn(".omni-front { zoom: 1.3; }", p)
        self.assertIn(".omni-back { zoom: 0.8; }", p)
        self.assertIn("body.omni img { max-width: 100%; height: auto; }", p)
        self.assertIn("<body class='card card2 nightMode night_mode omni'>", p)
        self.assertIn(".card{font-family:x}", p)
        self.assertIn("<base href='http://127.0.0.1:1234/'>", p)
        self.assertIn("mantine-Paper-root { zoom: 1.3; }", p)  # Better Markdown front

    def test_mathjax_only_when_needed(self):
        self.assertNotIn("mathjax", self.page())
        self.assertIn("/_anki/js/vendor/mathjax/tex-chtml-full.js", self.page(r"\(x^2\)"))
        self.assertNotIn("mathjax", self.page(r"let s = \(name)"))  # Swift interpolation

    def test_counter(self):
        html = render.counts_html([3, 1, 12], 2)
        self.assertEqual(html, "<div class='omni-counts'><span class='omni-new'>3</span> + "
                               "<span class='omni-learn'>1</span> + <span class='omni-review'><u>12</u></span></div>")
        self.assertIn(html, self.page(counter_html=html))

    def test_status_page_escapes(self):
        self.assertIn("&lt;b&gt;", render.status_page("<b>", "about:blank"))

    def test_height_title(self):
        self.assertEqual(render.parse_height_title("omni-h:123:4"), 123)
        self.assertIsNone(render.parse_height_title("omni-h:x:4"))
        self.assertIsNone(render.parse_height_title("Some card"))
        a, b = self.page(), self.page()
        self.assertNotEqual(a, b)  # unique page id in each reporter


class Hotkeys(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(hotkeys.normalize(" <Ctrl>+<Shift>+O "), "<ctrl>+<shift>+o")
        self.assertEqual(hotkeys.normalize("<meta>+k"), "<cmd>+k")
        self.assertEqual(hotkeys.normalize("<win>+k"), "<cmd>+k")
        for unset in (None, "", "None", 5):
            self.assertIsNone(hotkeys.normalize(unset))

    def test_duplicates_and_bind(self):
        keys = dict(config.DEFAULTS["hotkeys"])
        self.assertEqual(hotkeys.duplicates(keys), [])
        keys["easy"] = "3"
        self.assertEqual(hotkeys.duplicates(keys), ["good", "easy"])
        bound = hotkeys.bind(keys, {n: n for n in hotkeys.ACTIONS})
        self.assertEqual(bound["3"], "good")  # first action keeps a shared key
        keys["undo"] = ""
        self.assertNotIn("<delete>", hotkeys.bind(keys, {n: n for n in hotkeys.ACTIONS}))

    def test_default_hotkeys_valid_here(self):
        if hotkeys.backend() is None:
            self.skipTest("no hotkey backend here")
        self.assertEqual(hotkeys.invalid_keys(config.DEFAULTS["hotkeys"]), [])

    def test_documented_key_names_valid_here(self):
        b = hotkeys.backend()
        if b is None:
            self.skipTest("no hotkey backend here")
        names = ["<space>", "<enter>", "<esc>", "<tab>", "<backspace>", "<delete>", "<caps_lock>",
                 "<home>", "<end>", "<page_up>", "<page_down>", "<up>", "<down>", "<left>", "<right>",
                 "<ctrl>+<shift>+o", "<cmd>+k", "<alt>+3"] + [f"<f{i}>" for i in range(1, 21)]
        if not hotkeys.IS_MAC:
            names.append("<insert>")
        for n in names:
            with self.subTest(n=n):
                self.assertTrue(b.is_valid(n))
        self.assertFalse(b.is_valid("<nonsense>+k"))

    def test_split(self):
        s = hotkeys.split
        self.assertEqual(s("<Ctrl>+<Caps_Lock>"), (["<ctrl>"], "<caps_lock>"))
        self.assertEqual(s("<alt>+<shift>+d"), (["<alt>", "<shift>"], "d"))
        self.assertEqual(s("5"), ([], "5"))
        for bad in ("a+<caps_lock>", "y+<caps_lock>", "<altl>+<shift>+o", "<ctrl>+<ctrl>+o",
                    "<ctrl>", "<shift>+<ctrl>", "<ctrl>++o", "", None):
            with self.subTest(bad=bad):
                self.assertIsNone(s(bad))

    def test_modifier_caps_lock_config_valid_here(self):
        b = hotkeys.backend()
        if b is None:
            self.skipTest("no hotkey backend here")
        conf = {"again": "<ctrl>+<caps_lock>", "easy": "<cmd>+<caps_lock>", "good": "<shift>+<caps_lock>",
                "hard": "<alt>+<caps_lock>", "replay_audio": "5", "show_answer": "<caps_lock>",
                "toggle": "<alt>+<shift>+o", "undo": "<alt>+<shift>+d"}
        self.assertEqual(hotkeys.invalid_keys(conf), [])
        self.assertEqual(hotkeys.duplicates(conf), [])
        typos = {"easy": "a+<caps_lock>", "toggle": "<altl>+<shift>+o", "undo": "<alt>+<shift>+<d>"}
        self.assertEqual(hotkeys.invalid_keys(typos), ["toggle", "easy", "undo"])

    @unittest.skipIf(hotkeys.IS_MAC, "pynput isn't used on macOS")
    def test_pynput_listener_starts_and_stops(self):
        if hotkeys.keyboard is None:
            self.skipTest(hotkeys.PYNPUT_ERROR)
        bad = hotkeys.start(dict(config.DEFAULTS["hotkeys"], easy="a+<caps_lock>"),
                            {n: (lambda: None) for n in hotkeys.ACTIONS})
        try:
            self.assertEqual(bad, ["easy"])
            listener = hotkeys.backend()._listener
            self.assertTrue(listener.daemon)
            import time
            deadline = time.monotonic() + 10
            while not listener._ready and listener.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(listener._ready and listener.is_alive(), "pynput listener didn't start")
        finally:
            hotkeys.stop()
        self.assertIsNone(hotkeys.backend()._listener)

    @unittest.skipIf(hotkeys.IS_MAC, "pynput isn't used on macOS")
    def test_bundled_pynput_loaded(self):
        self.assertIsNotNone(hotkeys.keyboard, hotkeys.PYNPUT_ERROR)

    def test_platform_notice(self):
        n = hotkeys.platform_notice
        self.assertEqual(n(is_mac=True, has_hotkeys=False, platform="darwin", environ={}), "")
        self.assertEqual(n(is_mac=False, has_hotkeys=True, platform="win32", environ={}), "")
        self.assertEqual(n(is_mac=False, has_hotkeys=True, platform="linux", environ={"XDG_SESSION_TYPE": "x11"}), "")
        self.assertIn("Wayland", n(is_mac=False, has_hotkeys=True, platform="linux",
                                   environ={"WAYLAND_DISPLAY": "wayland-0"}))
        self.assertIn("unavailable", n(is_mac=False, has_hotkeys=False, platform="win32", environ={}))


def _pynput_keyboard():
    """pynput's keyboard module: the add-on's on Windows/Linux, the bundled
    copy loaded just for these tests on macOS."""
    if hotkeys.keyboard is not None:
        return hotkeys.keyboard
    vendor = os.path.join(os.path.dirname(__file__), "..", "omni_overlay", "vendor")
    if vendor not in sys.path:
        sys.path.append(vendor)
    try:
        from pynput import keyboard
        return keyboard
    except Exception:
        return None


class PynputMatching(unittest.TestCase):
    """The Windows/Linux matcher, fed pynput key objects (runs everywhere)."""

    def setUp(self):
        kb = _pynput_keyboard()
        if kb is None:
            self.skipTest("pynput can't be loaded here")
        self._old = hotkeys.keyboard
        hotkeys.keyboard = kb
        self.K, self.C = kb.Key, kb.KeyCode.from_char
        listener = kb.Listener()  # not started; only its canonical() is used
        self.m = hotkeys.PynputMatcher({
            "<caps_lock>": "flip", "<ctrl>+<caps_lock>": "again", "<shift>+<caps_lock>": "good",
            "<alt>+<caps_lock>": "hard", "<cmd>+<caps_lock>": "easy", "3": "three",
            "<alt>+<shift>+o": "toggle"}, listener.canonical)

    def tearDown(self):
        hotkeys.keyboard = self._old

    def chord(self, *keys):
        """Press keys in order, then release them; what the last press fired."""
        fired = [self.m.press(k) for k in keys][-1]
        for k in reversed(keys):
            self.m.release(k)
        return fired

    def test_exact_modifiers(self):
        K, C = self.K, self.C
        self.assertEqual(self.chord(K.caps_lock), "flip")
        self.assertEqual(self.chord(K.ctrl_l, K.caps_lock), "again")
        self.assertEqual(self.chord(K.ctrl_r, K.caps_lock), "again")
        self.assertEqual(self.chord(K.shift_r, K.caps_lock), "good")
        self.assertEqual(self.chord(K.alt_l, K.caps_lock), "hard")
        self.assertEqual(self.chord(K.cmd, K.caps_lock), "easy")
        self.assertIsNone(self.chord(K.ctrl_l, K.shift, K.caps_lock))
        self.assertEqual(self.chord(C("3")), "three")
        self.assertIsNone(self.chord(K.shift, C("3")))
        self.assertEqual(self.chord(K.alt_l, K.shift_l, C("O")), "toggle")

    def test_other_held_keys_and_repeat(self):
        K, C = self.K, self.C
        self.assertIsNone(self.m.press(C("w")))  # walking in a game
        self.assertEqual(self.m.press(C("3")), "three")
        self.assertIsNone(self.m.press(C("3")), "key repeat fired again")
        self.m.release(C("3"))
        self.assertEqual(self.m.press(C("3")), "three")
        self.m.release(C("3"))
        self.m.release(C("w"))
        self.m.press(K.ctrl_l)
        self.m.release(K.ctrl_l)
        self.assertEqual(self.chord(K.caps_lock), "flip", "a released modifier still counted")


@unittest.skipUnless(hotkeys.IS_MAC, "macOS only")
class MacMatching(unittest.TestCase):
    def event(self, chars, code, flags=0):
        import AppKit
        return AppKit.NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
            AppKit.NSEventTypeKeyDown, (0, 0), flags, 0, 0, None, chars, chars, False, code)

    def test_matching(self):
        import AppKit
        p, m = hotkeys.mac_parse, hotkeys.mac_matches
        C, S, F = (AppKit.NSEventModifierFlagControl, AppKit.NSEventModifierFlagShift,
                   AppKit.NSEventModifierFlagFunction)
        self.assertTrue(m(self.event("3", 20), p("3"), False))
        self.assertFalse(m(self.event("3", 20, C), p("3"), False))
        self.assertTrue(m(self.event("O", 31, C | S), p("<ctrl>+<shift>+o"), False))
        self.assertTrue(m(self.event("\x7f", 51), p("<delete>"), False))
        self.assertTrue(m(self.event("", 96, F), p("<f5>"), False))
        self.assertFalse(m(self.event("", 97, F), p("<f5>"), False))
        self.assertTrue(m(self.event("", 126, F), p("<up>"), False))

    def test_caps_lock_with_modifiers(self):
        import AppKit
        A = AppKit
        p, m = hotkeys.mac_parse, hotkeys.mac_matches

        def caps(flags):  # Caps Lock arrives as flagsChanged, with its own flag toggled
            return A.NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
                A.NSEventTypeFlagsChanged, (0, 0), flags | A.NSEventModifierFlagCapsLock, 0, 0, None, "", "", False, 57)
        cases = {"<caps_lock>": 0, "<ctrl>+<caps_lock>": A.NSEventModifierFlagControl,
                 "<shift>+<caps_lock>": A.NSEventModifierFlagShift,
                 "<alt>+<caps_lock>": A.NSEventModifierFlagOption,
                 "<cmd>+<caps_lock>": A.NSEventModifierFlagCommand}
        for hotkey in cases:
            for name, flags in cases.items():
                with self.subTest(hotkey=hotkey, pressed=name):
                    self.assertEqual(m(caps(flags), p(hotkey), True), hotkey == name)
        self.assertFalse(m(caps(0), p("<caps_lock>"), False))  # only as flagsChanged
        ctrl_down = A.NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
            A.NSEventTypeFlagsChanged, (0, 0), A.NSEventModifierFlagControl, 0, 0, None, "", "", False, 59)
        self.assertFalse(m(ctrl_down, p("<ctrl>+<caps_lock>"), True))  # Ctrl itself isn't Caps Lock

    def test_shift_digit_matches_digit(self):
        import AppKit
        # Shift+1 produces "!", but the hotkey is written with the unshifted key
        ev = self.event("!", 18, AppKit.NSEventModifierFlagShift)
        self.assertTrue(hotkeys.mac_matches(ev, hotkeys.mac_parse("<shift>+1"), False))

    def test_parse_rejects(self):
        self.assertIsNone(hotkeys.mac_parse("<insert>"))
        self.assertIsNone(hotkeys.mac_parse("<hyper>+k"))
        self.assertIsNone(hotkeys.mac_parse("ab"))
        self.assertIsNone(hotkeys.mac_parse(None))


if __name__ == "__main__":
    unittest.main()
