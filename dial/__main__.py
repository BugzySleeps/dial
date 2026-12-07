import os
import sys

from PySide6.QtCore import Property, QObject, QProcess, QUrl, Signal, Slot
from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
from PySide6.QtQml import QQmlApplicationEngine

from .paths import ASSETS, QML, ROOT
from .radio import Radio


class Wm(QObject):
    """Small window-manager helpers for QML, and the tray icon (only when the desktop has a tray)."""
    trayChanged = Signal()

    def __init__(self, radio, icon):
        super().__init__()
        self.radio, self.window, self.tray = radio, None, None
        if QSystemTrayIcon.isSystemTrayAvailable() and not icon.isNull():
            self.tray = QSystemTrayIcon(icon)
            self.tray.setToolTip("Dial")
            menu = QMenu()
            self._show = menu.addAction("Hide Dial", self.toggleShown)
            self._power = menu.addAction("Turn off", radio.togglePower)
            menu.addAction("Next station", lambda: radio._on_mpris("next", 0))
            menu.addSeparator()
            menu.addAction("Quit", self.quit)
            menu.aboutToShow.connect(self._refresh_menu)
            self._menu = menu
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda r: self.toggleShown() if r == QSystemTrayIcon.Trigger else None)
            radio.changed.connect(self._tooltip)
            radio.audio.titleChanged.connect(self._tooltip)
            self.tray.show()

    def _refresh_menu(self):
        self._show.setText("Hide Dial" if self.window and self.window.isVisible() else "Show Dial")
        self._power.setText("Turn off" if self.radio.power else "Turn on")

    def _tooltip(self):
        st = self.radio.station
        self.tray.setToolTip("\n".join(x for x in ("Dial", st.get("name", ""), self.radio.audio.title) if x))

    @Property(bool, notify=trayChanged)
    def hasTray(self):
        return self.tray is not None

    @Slot()
    def toggleShown(self):
        if not self.window:
            return
        if self.window.isVisible():
            self.window.hide()
        else:
            self.window.show()
            self.window.raise_()
            self.window.requestActivate()

    @Slot()
    def quit(self):
        QGuiApplication.quit()


def run_test_keys(window, spec):
    """Debug: DIAL_TEST_KEYS="wait:2000;key:Space;key:shift+1" replays keys through Qt's real input path."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    delay = 0
    for step in filter(None, spec.split(";")):
        kind, _, arg = step.partition(":")
        if kind == "wait":
            delay += int(arg)
            continue
        if kind == "click":   # click:x,y in window coordinates
            from PySide6.QtCore import QPoint
            x, y = (int(v) for v in arg.split(","))
            QTimer.singleShot(delay, lambda x=x, y=y: QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)))
            delay += 150
            continue
        if kind == "type":   # one key per character (keyClicks only takes QWidgets)
            for ch in arg:
                code = {".": Qt.Key_Period, " ": Qt.Key_Space, "-": Qt.Key_Minus}.get(ch) or getattr(Qt, f"Key_{ch.upper()}")
                mods = Qt.ShiftModifier if ch.isupper() else Qt.NoModifier
                QTimer.singleShot(delay, lambda code=code, mods=mods: QTest.keyClick(window, code, mods))
                delay += 70
            continue
        mods = Qt.NoModifier
        if arg.startswith("shift+"):
            mods, arg = Qt.ShiftModifier, arg[6:]
        key = getattr(Qt, f"Key_{arg}")
        QTimer.singleShot(delay, lambda key=key, mods=mods: QTest.keyClick(window, key, mods))
        delay += 120


def main():
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QApplication(sys.argv)   # widgets only for the tray icon's menu
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("dial")          # QSettings file ~/.config/dial/dial.conf (shared with QML Settings)
    app.setApplicationDisplayName("Dial")
    app.setOrganizationName("dial")
    app.setDesktopFileName("dial")  # Wayland app id -> Hyprland class "dial"
    icon = ROOT / "packaging" / "dial.svg"
    app_icon = QIcon(str(icon)) if icon.exists() else QIcon()
    if icon.exists():
        app.setWindowIcon(app_icon)
    for f in (ASSETS / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))

    radio = Radio(mute=bool(os.environ.get("DIAL_MUTE")))
    wm = Wm(radio, app_icon)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("radio", radio)
    engine.rootContext().setContextProperty("wm", wm)
    # debug: DIAL_TUNE="lat,lon" spins to a place on start; DIAL_YAW / DIAL_PITCH set the globe without tuning
    engine.rootContext().setContextProperty("debugTune", os.environ.get("DIAL_TUNE", ""))
    engine.rootContext().setContextProperty("debugView", os.environ.get("DIAL_VIEW", ""))
    engine.rootContext().setContextProperty("debugGenre", os.environ.get("DIAL_GENRE", ""))  # open a genre in the log
    engine.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    wm.window = engine.rootObjects()[0]
    if os.environ.get("DIAL_TEST_KEYS"):
        run_test_keys(engine.rootObjects()[0], os.environ["DIAL_TEST_KEYS"])
    code = app.exec()
    radio.shutdown()
    sys.exit(code)


if __name__ == "__main__":
    main()
