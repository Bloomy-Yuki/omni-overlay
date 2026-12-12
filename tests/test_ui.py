"""Window, controller and settings-dialog tests with real Qt widgets.

Needs a display: run normally on macOS/Windows, under xvfb-run on Linux.
(On macOS, QtWebEngine crashes with QT_QPA_PLATFORM=offscreen, so these
tests are skipped there.)
"""
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import aqt  # noqa: E402
from omni_overlay import config, controller, hotkeys, render  # noqa: E402  (loads QtWebEngine first)
from omni_overlay.settings_dialog import SettingsDialog  # noqa: E402
from omni_overlay.window import OverlayWindow  # noqa: E402

from PyQt6.QtCore import QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QMouseEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

APP = QApplication.instance() or QApplication(["omni-overlay-tests"])
SKIP = sys.platform == "darwin" and QApplication.platformName() == "offscreen"


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(pred, timeout=8000, step=50):
    waited = 0
    while not pred() and waited < timeout:
        wait(step)
        waited += step
    return pred()


def js(view, code, timeout=5000):
    out = {}
    loop = QEventLoop()
    view.page().runJavaScript(code, lambda r: (out.update(r=r), loop.quit()))
    QTimer.singleShot(timeout, loop.quit)
    loop.exec()
    return out.get("r")


class StubMW(QWidget):
    """Just enough of Anki's main window for the controller and dialog."""

    def __init__(self, stored_config=None):
        super().__init__()
        self.app = APP  # aqt.utils.tooltip() uses mw.app
        self.calls = []
        self.written = None
        self.stored = stored_config
        self.state = "deckBrowser"
        self.reviewer = types.SimpleNamespace(card=None, state="question")
        self.col = types.SimpleNamespace(
            startTimebox=lambda: self.calls.append("timebox"),
            sched=types.SimpleNamespace(counts=lambda: (0, 0, 0)),
            decks=types.SimpleNamespace(all_names_and_ids=lambda: [
                types.SimpleNamespace(name=n) for n in ("Default", "Lang", "Lang::Spanish")]),
        )
        self.addonManager = types.SimpleNamespace(
            getConfig=lambda name: self.stored,
            writeConfig=lambda name, conf: setattr(self, "written", conf) or setattr(self, "stored", conf),
        )
        self.taskman = types.SimpleNamespace(run_on_main=lambda fn: fn())

    def serverURL(self):
        return "about:blank"

    def moveToState(self, state):
        self.calls.append(("moveToState", state))
        self.state = state

    def undo(self):
        self.calls.append("undo")


class Base(unittest.TestCase):
    def setUp(self):
        if SKIP:
            self.skipTest("QtWebEngine doesn't run on macOS's offscreen platform")
        self.mw = StubMW(config.merge({}))
        self._old_mw = aqt.mw
        aqt.mw = self.mw
        config.invalidate()
        # Anki's tooltip() needs its full main window; record messages instead
        import omni_overlay.settings_dialog as sd
        self.tooltips = []
        self._old_tooltips = (sd.tooltip, controller.tooltip)
        sd.tooltip = controller.tooltip = lambda text, **kw: self.tooltips.append(text)

    def tearDown(self):
        import omni_overlay.settings_dialog as sd
        sd.tooltip, controller.tooltip = self._old_tooltips
        if controller.overlay is not None:
            controller.overlay.hide()
        controller.overlay = None
        hotkeys.stop()
        aqt.mw = self._old_mw
        config.invalidate()


@unittest.skipIf(SKIP, "QtWebEngine doesn't run on macOS's offscreen platform")
class Window(Base):
    def make(self, **conf):
        self.mw.stored = config.merge(conf)
        config.invalidate()
        w = OverlayWindow()
        w.show()
        return w

    def load(self, w, body, **kw):
        w.set_page(render.build_page(body, "about:blank", **kw), "about:blank")

    def test_flags(self):
        w = self.make()
        W = Qt.WindowType
        for flag in (W.WindowStaysOnTopHint, W.FramelessWindowHint, W.Tool, W.WindowDoesNotAcceptFocus):
            self.assertTrue(w.windowFlags() & flag, flag)
        self.assertTrue(w.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
        self.assertFalse(w.windowFlags() & W.WindowTransparentForInput)
        w.hide()

    @unittest.skipUnless(sys.platform == "darwin", "macOS only")
    def test_mac_level_above_fullscreen_games(self):
        if QApplication.platformName() != "cocoa":
            self.skipTest("needs the native macOS platform")
        import objc
        w = self.make()
        win = objc.objc_object(c_void_p=int(w.winId())).window()
        # GLFW full-screen windows are at NSMainMenuWindowLevel + 1 = 25
        self.assertGreater(win.level(), 25)
        w.hide()

    def test_click_through(self):
        w = self.make()
        self.mw.stored["click_through"] = True
        config.invalidate()
        w.apply_settings()
        self.assertTrue(w.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertTrue(w.isVisible())
        self.assertTrue(w.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        w.hide()

    def test_height_follows_content_and_max(self):
        w = self.make(width=300, max_height=400)
        self.load(w, "<div style='height:150px'>short</div>")
        self.assertTrue(wait_until(lambda: abs(w.height() - 176) <= 3), w.height())  # 150 + padding/border
        self.load(w, "<div style='height:900px'>tall</div>")
        self.assertTrue(wait_until(lambda: w.height() == 400), w.height())
        self.load(w, "<div style='height:60px'>shrinks again</div>")
        self.assertTrue(wait_until(lambda: w.height() < 120), w.height())
        self.assertEqual(w.width(), 300)
        w.hide()

    def test_corner_placement(self):
        w = self.make(width=300, corner="bottom-right", margin=10)
        self.load(w, "<div style='height:100px'></div>")
        # 100px content + 12px padding top/bottom + 1px border each side
        self.assertTrue(wait_until(lambda: w.height() == 126), w.height())
        g = w.screen().availableGeometry()
        self.assertEqual(w.x(), g.x() + g.width() - 300 - 10)
        self.assertEqual(w.y(), g.y() + g.height() - w.height() - 10)
        self.mw.stored.update(x=40, y=50)
        config.invalidate()
        w.apply_settings()
        self.assertEqual((w.x(), w.y()), (40, 50))
        w.hide()

    # --- dragging ---------------------------------------------------------------

    BUTTON_PAGE = ("<button id=b onclick='window.clicks=(window.clicks||0)+1' "
                   "style='display:block;width:220px;height:60px'>B</button>")

    def ready(self, w, body):
        """Load body and return Chromium's widget, which gets the mouse events."""
        self.load(w, body)
        self.assertTrue(wait_until(lambda: js(w.web, "!!document.getElementById('b')") is True))
        target = w.web.focusProxy()
        self.assertIsNotNone(target, "QWebEngineView has no render widget")
        return target

    def mouse(self, target, kind, global_pos, held=True):
        T = QEvent.Type
        left = Qt.MouseButton.LeftButton
        button = Qt.MouseButton.NoButton if kind == T.MouseMove else left
        buttons = left if held else Qt.MouseButton.NoButton
        local = QPointF(target.mapFromGlobal(global_pos))
        QApplication.sendEvent(target, QMouseEvent(kind, local, QPointF(global_pos), button, buttons,
                                                   Qt.KeyboardModifier.NoModifier))

    def drag(self, target, start, delta, release=True):
        T = QEvent.Type
        self.mouse(target, T.MouseButtonPress, start)
        self.mouse(target, T.MouseMove, start + QPoint(2, 1))  # below the drag distance
        self.mouse(target, T.MouseMove, start + delta / 2)
        self.mouse(target, T.MouseMove, start + delta)
        if release:
            self.mouse(target, T.MouseButtonRelease, start + delta, held=False)

    def test_drag_moves_window_and_saves_position(self):
        w = self.make(width=300, corner="top-left", margin=40)
        target = self.ready(w, self.BUTTON_PAGE)
        x0, y0 = w.x(), w.y()
        start = target.mapToGlobal(QPoint(40, 30))  # on the button
        T = QEvent.Type
        self.mouse(target, T.MouseButtonPress, start)
        self.mouse(target, T.MouseMove, start + QPoint(2, 1))
        self.assertEqual((w.x(), w.y()), (x0, y0), "moved before the drag distance")
        self.mouse(target, T.MouseMove, start + QPoint(120, 70))
        self.assertEqual((w.x(), w.y()), (x0 + 120, y0 + 70))
        self.mouse(target, T.MouseButtonRelease, start + QPoint(120, 70), held=False)
        saved = self.mw.written
        self.assertEqual((saved["x"], saved["y"], saved["grow"]), (x0 + 120, y0 + 70, "down"))
        self.assertEqual(saved["hotkeys"], config.DEFAULTS["hotkeys"])  # rest of the config kept
        wait(300)
        self.assertIsNone(js(w.web, "window.clicks"), "the dragged button was clicked")
        # the saved position holds when the card changes
        self.load(w, "<div style='height:200px'></div>")
        self.assertTrue(wait_until(lambda: w.height() > 200), w.height())
        self.assertEqual((w.x(), w.y()), (x0 + 120, y0 + 70))
        w.hide()

    def test_click_without_moving_still_clicks(self):
        w = self.make()
        target = self.ready(w, self.BUTTON_PAGE)
        start = target.mapToGlobal(QPoint(40, 30))
        self.mouse(target, QEvent.Type.MouseButtonPress, start)
        self.mouse(target, QEvent.Type.MouseButtonRelease, start, held=False)
        self.assertTrue(wait_until(lambda: js(w.web, "window.clicks") == 1))
        self.assertIsNone(self.mw.written, "a click saved a position")
        w.hide()

    def test_drop_in_lower_half_grows_upwards(self):
        w = self.make(width=300, corner="bottom-left", margin=40)
        target = self.ready(w, self.BUTTON_PAGE + "<div style='height:40px'></div>")
        self.assertTrue(wait_until(lambda: w.height() > 100))
        self.drag(target, target.mapToGlobal(QPoint(40, 30)), QPoint(30, -20))
        bottom = w.y() + w.height()
        saved = self.mw.written
        self.assertEqual((saved["x"], saved["y"], saved["grow"]), (w.x(), bottom, "up"))
        self.load(w, "<div style='height:300px'></div>")  # taller card
        self.assertTrue(wait_until(lambda: w.height() > 300), w.height())
        self.assertEqual(w.y() + w.height(), bottom, "bottom edge moved")
        w.hide()

    def test_off_screen_position_comes_back(self):
        w = self.make(width=300, x=-50000, y=-50000)

        def on_screen():
            g = OverlayWindow.screen_for(w.x(), w.y(), w.width(), w.height()).availableGeometry()
            return g.contains(w.geometry())
        # (macOS settles the window's place within one pass of the event loop)
        self.assertTrue(wait_until(on_screen, timeout=1000), w.geometry())
        w.hide()

    def test_hidden_mid_drag_keeps_position(self):
        w = self.make(width=300, corner="top-left", margin=40)
        target = self.ready(w, self.BUTTON_PAGE)
        self.drag(target, target.mapToGlobal(QPoint(40, 30)), QPoint(50, 40), release=False)
        x, y = w.x(), w.y()
        w.hide()
        self.assertEqual((self.mw.written["x"], self.mw.written["y"]), (x, y))
        self.assertIsNone(w._dragging)

    def test_image_displays_and_scales(self):
        tmp = tempfile.mkdtemp()
        img = QImage(1200, 300, QImage.Format.Format_RGB32)
        img.fill(QColor("red"))
        img.save(os.path.join(tmp, "wide.png"))
        w = self.make(width=320)
        base = QUrl.fromLocalFile(tmp + os.sep).toString()
        page = render.build_page('<div class="omni-back"><img src="wide.png"></div>', base, back_pct=100)
        w.set_page(page, base)
        ok = wait_until(lambda: js(w.web, "(function(){var i=document.images[0];"
                                          "return i&&i.complete&&i.naturalWidth>0})()") is True)
        self.assertTrue(ok, "image did not load")
        width = js(w.web, "document.images[0].getBoundingClientRect().width")
        self.assertLessEqual(width, 320)  # scaled to fit instead of overflowing
        self.assertGreater(width, 200)
        w.hide()

    def test_front_back_sizes_applied(self):
        w = self.make()
        self.load(w, render.mark_front_back("Q<hr id=answer>A", True), front_pct=60, back_pct=150)
        wait_until(lambda: js(w.web, "!!document.querySelector('.omni-back')") is True)
        self.assertEqual(js(w.web, "getComputedStyle(document.querySelector('.omni-front')).zoom"), "0.6")
        self.assertEqual(js(w.web, "getComputedStyle(document.querySelector('.omni-back')).zoom"), "1.5")
        w.hide()


@unittest.skipIf(SKIP, "QtWebEngine doesn't run on macOS's offscreen platform")
class Controller(Base):
    def setUp(self):
        super().setUp()
        controller.overlay = OverlayWindow()
        self.answered = []
        self.mw.reviewer = types.SimpleNamespace(
            card=object(), state="answer", _answerCard=lambda e: self.answered.append(e),
            _showAnswer=lambda: self.answered.append("flip"), replayAudio=lambda: None)

    def test_toggle_from_deck_list_starts_review(self):
        self.mw.state = "deckBrowser"
        controller.toggle()
        self.assertTrue(controller.overlay.isVisible())
        self.assertIn(("moveToState", "review"), self.mw.calls)
        controller.toggle()
        self.assertFalse(controller.overlay.isVisible())
        self.assertIn(("moveToState", "overview"), self.mw.calls)

    def test_toggle_needs_a_profile(self):
        self.mw.col = None
        controller.toggle()
        self.assertFalse(controller.overlay.isVisible())

    def test_review_keys_only_when_shown_and_anki_not_in_front(self):
        cb = controller.callbacks()
        self.mw.state = "review"
        cb["good"]()
        self.assertEqual(self.answered, [], "acted while hidden")
        controller.overlay.show()
        front = QWidget()
        orig = QApplication.activeWindow
        try:
            QApplication.activeWindow = staticmethod(lambda: front)
            cb["good"]()
            self.assertEqual(self.answered, [], "acted while Anki was in front")
            QApplication.activeWindow = staticmethod(lambda: None)
            cb["good"]()
            cb["again"]()
            self.mw.reviewer.state = "question"
            cb["show_answer"]()
            cb["undo"]()
        finally:
            QApplication.activeWindow = orig
        self.assertEqual(self.answered, [3, 1, "flip"])
        self.assertIn("undo", self.mw.calls)

    def test_reminder(self):
        orig = QApplication.activeWindow
        QApplication.activeWindow = staticmethod(lambda: None)
        try:
            self.mw.state = "overview"
            self.mw.col.sched.counts = lambda: (0, 0, 0)
            controller.on_reminder()
            self.assertFalse(controller.overlay.isVisible(), "nothing due")
            self.mw.col.sched.counts = lambda: (2, 0, 3)
            controller.on_reminder()
            self.assertTrue(controller.overlay.isVisible(), "cards due")
            controller.overlay.hide()
            self.mw.state = "review"
            controller.on_reminder()
            self.assertFalse(controller.overlay.isVisible(), "reviewing in Anki")
        finally:
            QApplication.activeWindow = orig
        self.mw.stored["reminder_minutes"] = 3
        config.invalidate()
        controller.restart_reminder()
        self.assertTrue(controller._reminder.isActive())
        self.assertEqual(controller._reminder.interval(), 180000)
        self.mw.stored["reminder_minutes"] = 0
        config.invalidate()
        controller.restart_reminder()
        self.assertFalse(controller._reminder.isActive())

    def test_reset_position(self):
        self.mw.stored.update(x=40, y=500, grow="up", corner="top-left", margin=30, opacity=55)
        config.invalidate()
        controller.overlay.apply_settings()
        controller.reset_position()
        saved = self.mw.written
        self.assertEqual((saved["x"], saved["y"], saved["grow"]), (None, None, "down"))
        self.assertEqual((saved["corner"], saved["opacity"]), ("top-left", 55))  # rest kept
        g = controller.overlay.screen().availableGeometry()
        self.assertEqual((controller.overlay.x(), controller.overlay.y()), (g.x() + 30, g.y() + 30))

    def test_status_messages(self):
        controller.overlay.show()
        self.mw.state = "overview"
        self.mw.reviewer.card = None
        controller._render()
        self.assertTrue(wait_until(lambda: "No cards due" in (js(controller.overlay.web, "document.body.innerText") or "")))
        self.mw.col.sched.counts = lambda: (1, 0, 0)
        controller._render()
        self.assertTrue(wait_until(lambda: "Not reviewing" in (js(controller.overlay.web, "document.body.innerText") or "")))


@unittest.skipIf(SKIP, "QtWebEngine doesn't run on macOS's offscreen platform")
class Settings(Base):
    def test_load_and_save(self):
        self.mw.stored = config.merge({"front_size": 110, "deck_sizes": {
            "Lang": {"front": 70, "back": 0}, "Old deck": {"front": 0, "back": 130}}, "future": 1})
        config.invalidate()
        d = SettingsDialog(self.mw)
        self.assertEqual(d.front.value(), 110)
        self.assertEqual(d.table.rowCount(), 2)
        self.assertEqual(d.table.cellWidget(1, 0).currentText(), "Old deck")  # kept although missing
        self.assertEqual(d.table.cellWidget(0, 2).text(), "Default")
        d.back.setValue(90)
        row = d.add_row()
        d.table.cellWidget(row, 0).setCurrentText("Lang::Spanish")
        d.table.cellWidget(row, 2).setValue(150)
        d.add_row("Default")  # left at Default/Default -> not saved
        d.add_row()           # no deck selected -> ignored
        d.save()
        saved = self.mw.written
        self.assertEqual((saved["front_size"], saved["back_size"]), (110, 90))
        self.assertEqual(saved["deck_sizes"], {"Lang": {"front": 70, "back": 0},
                                               "Old deck": {"front": 0, "back": 130},
                                               "Lang::Spanish": {"front": 0, "back": 150}})
        self.assertEqual(saved["future"], 1)
        self.assertEqual(saved["hotkeys"], config.DEFAULTS["hotkeys"])
        self.assertEqual(config.get()["back_size"], 90)  # cache refreshed

    def test_duplicate_decks_refused(self):
        warnings = []
        import omni_overlay.settings_dialog as sd
        orig = sd.showWarning
        sd.showWarning = lambda text, **kw: warnings.append(text)
        try:
            d = SettingsDialog(self.mw)
            for _ in range(2):
                r = d.add_row("Lang")
                d.table.cellWidget(r, 1).setValue(80)
            d.save()
        finally:
            sd.showWarning = orig
        self.assertTrue(warnings and "Lang" in warnings[0])
        self.assertIsNone(self.mw.written)

    def test_remove_selected(self):
        d = SettingsDialog(self.mw)
        d.add_row("Lang")
        d.add_row("Default")
        d.table.selectRow(0)
        d.remove_selected()
        self.assertEqual(d.table.rowCount(), 1)
        self.assertEqual(d.table.cellWidget(0, 0).currentText(), "Default")


if __name__ == "__main__":
    unittest.main()
