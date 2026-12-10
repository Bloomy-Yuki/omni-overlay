"""The floating overlay window."""
import sys

from aqt.qt import QGuiApplication, QUrl, QVBoxLayout, Qt, QWidget

try:
    from aqt.qt import QWebEngineView
except ImportError:  # older aqt.qt doesn't re-export it
    from PyQt6.QtWebEngineWidgets import QWebEngineView

from . import config, render

IS_MAC = sys.platform == "darwin"
MIN_HEIGHT = 48


class OverlayWindow(QWidget):
    """Frameless, always-on-top window that never takes focus from the app in
    front (WS_EX_NOACTIVATE on Windows, "no input" hint on X11, a
    non-activating floating panel on macOS)."""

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
        x, y = conf.get("x"), conf.get("y")
        if config.number(x, None) is not None and config.number(y, None) is not None:
            return int(x), int(y)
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

    def fit(self):
        """Resize to the content (up to max_height) and keep the chosen corner."""
        w, h = self.target_size()
        self.setFixedSize(w, h)
        self.move(*self.target_position(w, h))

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
        self._mac_pin()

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
            win.setLevel_(AppKit.NSStatusWindowLevel)
            win.setCollectionBehavior_(
                AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                | AppKit.NSWindowCollectionBehaviorStationary
                | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
            win.orderFrontRegardless()
        except Exception as e:
            print("Omni-Overlay: could not pin the window:", e)
