"""The floating overlay window."""
import copy
import sys

from aqt.qt import (QApplication, QEvent, QGuiApplication, QMouseEvent, QPoint, QPointF, QUrl,
                    QVBoxLayout, Qt, QWidget)

try:
    from aqt.qt import QWebEngineView
except ImportError:  # older aqt.qt doesn't re-export it
    from PyQt6.QtWebEngineWidgets import QWebEngineView

from . import config, render

IS_MAC = sys.platform == "darwin"
MIN_HEIGHT = 48
# macOS window level: NSPopUpMenuWindowLevel (101). Full-screen games made
# with GLFW/LWJGL (e.g. Java games) sit at NSMainMenuWindowLevel + 1 (25),
# the same as NSStatusWindowLevel; at equal levels the game wins.
MAC_WINDOW_LEVEL = 101


def is_wayland():
    return QGuiApplication.platformName().startswith("wayland")


class OverlayWindow(QWidget):
    """Frameless, always-on-top window that never takes focus from the app in
    front (WS_EX_NOACTIVATE on Windows, "no input" hint on X11, a
    non-activating floating panel on macOS). Drag it anywhere on the card."""

    def __init__(self):
        super().__init__(None)
        self.setWindowTitle("Omni-Overlay")
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if IS_MAC:
            # Qt "Tool" windows are NSPanels that macOS hides when Anki isn't active
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = QWebEngineView(self)
        self.web.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self.web.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self.web)
        self._content_height = 120
        self._press = None     # (global press point, window position) of a left press
        self._dragging = None  # same, while the window follows the mouse
        # Chromium's widget inside the view receives the mouse events; it is
        # created (and may be replaced) later, so watch the view's children.
        self.web.installEventFilter(self)
        self._watch_children()
        # The page reports its body height via document.title (see
        # render._height_reporter); Qt's contentsSize never drops below the
        # viewport, so it couldn't shrink the window for a shorter card.
        self.web.titleChanged.connect(self._on_title)
        self.apply_settings()

    # --- content -------------------------------------------------------------

    def set_page(self, page_html, base_url):
        self.web.setHtml(page_html, QUrl(base_url))

    def _on_title(self, title):
        height = render.parse_height_title(title)
        if height is not None:
            self._content_height = height
            self.fit()

    # --- geometry --------------------------------------------------------------

    def target_size(self):
        conf = config.get()
        width = int(config.number(conf.get("width"), 460, 160, 4000))
        max_h = int(config.number(conf.get("max_height"), 420, MIN_HEIGHT, 4000))
        return width, max(MIN_HEIGHT, min(max_h, self._content_height))

    def target_position(self, width, height):
        conf = config.get()
        x, y = config.number(conf.get("x"), None), config.number(conf.get("y"), None)
        if x is not None and y is not None:
            # a saved position: y is the top edge, or the bottom edge when the
            # overlay grows upwards; kept on a screen if that screen is gone
            top = int(y) - height if conf.get("grow") == "up" else int(y)
            return self.clamp_to_screen(int(x), top, width, height)
        screen = self.screen() or QGuiApplication.primaryScreen()
        g = screen.availableGeometry()
        margin = int(config.number(conf.get("margin"), 24, 0, 1000))
        corner = conf.get("corner") if conf.get("corner") in config.CORNERS else "top-right"
        left = g.x() + margin
        right = g.x() + g.width() - width - margin
        top = g.y() + margin
        bottom = g.y() + g.height() - height - margin
        return (right if corner.endswith("right") else left,
                bottom if corner.startswith("bottom") else top)

    @staticmethod
    def screen_for(x, y, width, height):
        """The screen showing the middle of the rectangle, else the nearest one."""
        middle = QPoint(x + width // 2, y + height // 2)
        screen = QGuiApplication.screenAt(middle)
        if screen is not None:
            return screen

        def distance(s):
            g = s.availableGeometry()
            dx = max(g.left() - middle.x(), 0, middle.x() - g.right())
            dy = max(g.top() - middle.y(), 0, middle.y() - g.bottom())
            return dx * dx + dy * dy
        return min(QGuiApplication.screens(), key=distance, default=QGuiApplication.primaryScreen())

    @classmethod
    def clamp_to_screen(cls, x, y, width, height):
        """Move a window rectangle fully onto a screen (as far as it fits)."""
        g = cls.screen_for(x, y, width, height).availableGeometry()
        x = max(g.x(), min(x, g.x() + g.width() - width))
        y = max(g.y(), min(y, g.y() + g.height() - height))
        return x, y

    def fit(self):
        """Resize to the content (up to max_height) and keep the chosen place."""
        w, h = self.target_size()
        self.setFixedSize(w, h)
        if self._dragging is None:  # mid-drag the mouse decides where it is
            self.move(*self.target_position(w, h))

    # --- dragging ----------------------------------------------------------------

    def _watch_children(self):
        for child in self.web.findChildren(QWidget):
            child.installEventFilter(self)  # installing twice keeps one filter

    def eventFilter(self, obj, event):
        t = event.type()
        if obj is self.web:
            if t == QEvent.Type.ChildPolished:
                self._watch_children()
            return False
        if t == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press = (event.globalPosition().toPoint(), self.pos())
        elif t == QEvent.Type.MouseMove and self._dragging is not None:
            start_global, start_pos = self._dragging
            self.move(start_pos + event.globalPosition().toPoint() - start_global)
            return True
        elif t == QEvent.Type.MouseMove and self._press is not None:
            if not event.buttons() & Qt.MouseButton.LeftButton:
                self._press = None  # the release went elsewhere
            elif ((event.globalPosition().toPoint() - self._press[0]).manhattanLength()
                    >= QApplication.startDragDistance()):
                self._begin_drag(obj, event)
                return True
        elif t == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if self._dragging is not None:
                self.end_drag()
                return True
            self._press = None
        return False

    def _begin_drag(self, target, event):
        press, self._press = self._press, None
        # Finish Chromium's click away from the card, so whatever was pressed
        # (a link, a template's button) isn't clicked when the drag ends.
        away = QPointF(-10000, -10000)
        QApplication.sendEvent(target, QMouseEvent(
            QEvent.Type.MouseButtonRelease, away, away, Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton, event.modifiers()))
        if is_wayland():
            # apps can't place windows on Wayland; the compositor moves it, and
            # its position can't be read back to be saved
            handle = self.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            return
        self._dragging = press
        self.move(press[1] + event.globalPosition().toPoint() - press[0])

    def end_drag(self):
        if self._dragging is None:
            return
        self._dragging = None
        self.save_position()

    def save_position(self):
        """Remember where the window is. In the lower half of a screen it grows
        upwards, so a longer card doesn't run off the bottom."""
        x, top, h = self.x(), self.y(), self.height()
        g = self.screen_for(x, top, self.width(), h).availableGeometry()
        grow_up = top + h / 2 > g.y() + g.height() / 2
        conf = copy.deepcopy(config.get())
        conf.update(x=x, y=top + h if grow_up else top, grow="up" if grow_up else "down")
        config.save(conf)
        self.fit()

    def hideEvent(self, event):
        self._press = None
        self.end_drag()  # hidden by a hotkey mid-drag: keep where it got to
        super().hideEvent(event)

    # --- settings --------------------------------------------------------------

    def apply_settings(self):
        self._set_click_through(bool(config.get().get("click_through")))
        self.fit()

    def _set_click_through(self, on):
        flag = Qt.WindowType.WindowTransparentForInput
        if bool(self.windowFlags() & flag) == on:
            return
        was_visible = self.isVisible()
        self.setWindowFlag(flag, on)  # may recreate the native window, which hides it
        if was_visible:
            self.show()
            self._mac_pin()

    # --- macOS -----------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        self._watch_children()
        self._mac_pin()
        self.fit()  # changing the panel's style on macOS can shift it near a screen's top

    def _mac_pin(self):
        """Float above other apps' windows, on every Space, incl. full-screen ones."""
        if not IS_MAC or QGuiApplication.platformName() != "cocoa":
            return  # winId() is only an NSView on the native macOS platform
        try:
            import AppKit
            import objc
            win = objc.objc_object(c_void_p=int(self.winId())).window()
            if win is None:
                return
            win.setHidesOnDeactivate_(False)
            if win.isKindOfClass_(AppKit.NSPanel):
                # only non-activating panels may appear over another app's
                # full-screen Space; the window-server flag needs setting too
                win.setStyleMask_(win.styleMask() | AppKit.NSWindowStyleMaskNonactivatingPanel)
                if win.respondsToSelector_(b"_setPreventsActivation:"):
                    win._setPreventsActivation_(True)
                win.setFloatingPanel_(True)
            win.setLevel_(MAC_WINDOW_LEVEL)
            win.setCollectionBehavior_(
                AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                | AppKit.NSWindowCollectionBehaviorStationary
                | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
            win.orderFrontRegardless()
        except Exception as e:
            print("Omni-Overlay: could not pin the window:", e)
