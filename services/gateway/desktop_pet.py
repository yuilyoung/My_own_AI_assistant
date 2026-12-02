"""A transparent, movable desktop window backed by a private loopback Gateway."""

import secrets
import socket
import sys
import time
from contextlib import contextmanager
from dataclasses import replace
from threading import Thread
from urllib.parse import urlencode

import uvicorn
from PySide6.QtCore import QFile, QIODevice, QObject, QPoint, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import (
    QBitmap,
    QColor,
    QCursor,
    QGuiApplication,
    QImage,
    QKeySequence,
    QRegion,
    QShortcut,
)
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEnginePermission,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMessageBox

from .api import create_app
from .config import Settings


@contextmanager
def pet_gateway(settings: Settings):
    if settings.public_origin or settings.host != "127.0.0.1":
        raise ValueError("Desktop pet requires a local Gateway")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        settings = replace(settings, port=port, token=secrets.token_urlsafe(32))
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings),
                host=settings.host,
                port=port,
                access_log=False,
                timeout_graceful_shutdown=5,
            )
        )
        worker = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not worker.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Desktop pet Gateway could not start")
                time.sleep(0.025)
            yield settings
        finally:
            server.should_exit = True
            worker.join(timeout=8)


def local_url(url: QUrl, port: int) -> bool:
    return (
        url.scheme() == "http"
        and url.host() == "127.0.0.1"
        and url.port() == port
        and not url.userInfo()
    )


class LocalRequests(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent, port: int):
        super().__init__(parent)
        self.port = port

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() == "blob":
            url = QUrl(url.toString()[len("blob:") :])
        info.block(not local_url(url, self.port))


class PetPage(QWebEnginePage):
    def __init__(self, profile, parent, port: int):
        super().__init__(profile, parent)
        self.port = port
        self.permissionRequested.connect(self.request_permission)

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return (
            is_main_frame
            and local_url(url, self.port)
            and url.path() == "/"
            and url.query() == "pet=1"
        )

    def request_permission(self, permission):
        if (
            local_url(permission.origin(), self.port)
            and permission.permissionType() == QWebEnginePermission.PermissionType.MediaAudioCapture
            and QMessageBox.question(
                self.parent(), "My Companion", "이 대화에 마이크를 사용하시겠어요?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            permission.grant()
        else:
            permission.deny()


class WindowControls(QObject):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.direction = -1
        self.closed = False
        self.timer = QTimer(self)
        self.timer.setInterval(65)
        self.timer.timeout.connect(self.step)
        self.drag_offset = QPoint()
        self.drag_timer = QTimer(self)
        self.drag_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.drag_timer.setInterval(16)
        self.drag_timer.timeout.connect(self.follow_pointer)

    def shutdown(self):
        self.closed = True
        self.timer.stop()
        self.drag_timer.stop()

    @Slot()
    def drag(self):
        if self.closed:
            return
        self.drag_offset = QCursor.pos() - self.view.pos()
        self.drag_timer.start()

    def follow_pointer(self):
        if self.closed:
            return
        if sys.platform == "win32":
            from ctypes import windll

            # The Chromium child may hold the OS mouse capture instead of Qt.
            pressed = bool(windll.user32.GetAsyncKeyState(0x01) & 0x8000)
        else:
            pressed = bool(QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton)
        if pressed:
            self.view.move(QCursor.pos() - self.drag_offset)
        else:
            self.drag_timer.stop()

    @Slot()
    def close(self):
        QTimer.singleShot(0, self.view.close)

    @Slot(bool)
    def setRoaming(self, enabled):
        if enabled and not self.closed:
            self.timer.start()
        else:
            self.timer.stop()

    def step(self):
        if (
            self.closed
            or self.drag_timer.isActive()
            or self.view.frameGeometry().contains(QCursor.pos())
            or QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton
            or QApplication.activeModalWidget()
        ):
            return
        bounds = self.view.screen().availableGeometry()
        x = self.view.x()
        if x <= bounds.left():
            self.direction = 1
        elif x + self.view.width() >= bounds.right() + 1:
            self.direction = -1
        self.move_by(self.direction * 2, 0)

    def move_by(self, dx, dy):
        bounds = self.view.screen().availableGeometry()
        x = min(self.view.x() + dx, bounds.right() + 1 - self.view.width())
        y = min(self.view.y() + dy, bounds.bottom() + 1 - self.view.height())
        self.view.move(max(bounds.left(), x), max(bounds.top(), y))


class PetWindow(QWebEngineView):
    # White is transparent in a Qt bitmap mask. Preserve even soft painted shadows.
    _alpha_colors = [0xFFFFFFFF] + [0xFF000000] * 255

    def __init__(self, settings: Settings):
        super().__init__()
        self.setWindowTitle("My Companion · 바탕화면 펫")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        bounds = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(360, bounds.width()), min(500, bounds.height()))
        self.move(
            bounds.topLeft()
            + QPoint(
                max(0, bounds.width() - self.width() - 16),
                max(0, bounds.height() - self.height() - 16),
            )
        )

        # The unnamed profile is off-the-record, including the initial pairing fragment.
        self.profile = QWebEngineProfile(QApplication.instance())
        self.destroyed.connect(self.profile.deleteLater)
        self.requests = LocalRequests(self.profile, settings.port)
        self.profile.setUrlRequestInterceptor(self.requests)
        self.profile.setPersistentPermissionsPolicy(
            QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime
        )
        page = PetPage(self.profile, self, settings.port)
        self.setPage(page)
        page.setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        page.settings().setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False
        )

        # Qt WebEngine can use a composited HWND that hit-tests transparent pixels.
        # QWidget.grab() renders the entire widget ignoring its native window mask.
        if sys.platform == "win32":
            self.input_mask_timer = QTimer(self)
            self.input_mask_timer.setInterval(48)
            self.input_mask_timer.timeout.connect(self.refresh_input_mask)
            self.input_mask_timer.start()

        self.controls = WindowControls(self)
        self.channel = QWebChannel(page)
        self.channel.registerObject("controls", self.controls)
        page.setWebChannel(self.channel)
        library = QFile(":/qtwebchannel/qwebchannel.js")
        if not library.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError("Qt WebChannel library is unavailable")
        script = QWebEngineScript()
        script.setName("Desktop pet window controls")
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setSourceCode(
            bytes(library.readAll()).decode("utf-8")
            + """
            new QWebChannel(qt.webChannelTransport, channel => {
              const controls = channel.objects.controls;
              window.desktopPet = Object.freeze({
                close: () => controls.close(),
                drag: () => controls.drag(),
                setRoaming: enabled => controls.setRoaming(enabled === true),
              });
              window.dispatchEvent(new Event('desktop-pet-ready'));
            });
        """
        )
        page.scripts().insert(script)
        for key, dx, dy in (("Left", -12, 0), ("Right", 12, 0), ("Up", 0, -12), ("Down", 0, 12)):
            shortcut = QShortcut(QKeySequence(f"Alt+{key}"), self)
            shortcut.activated.connect(lambda dx=dx, dy=dy: self.controls.move_by(dx, dy))
        query = urlencode({"token": settings.token})
        self.setUrl(QUrl(f"http://127.0.0.1:{settings.port}/?pet=1#{query}"))

    def closeEvent(self, event):
        super().closeEvent(event)
        if event.isAccepted():
            # Closing a QWidget can merely hide it; stop the native timers even
            # if the application event loop remains active.
            self.controls.shutdown()
            if sys.platform == "win32":
                self.input_mask_timer.stop()

    def refresh_input_mask(self):
        if self.controls.closed or not self.isVisible() or self.controls.drag_timer.isActive():
            return
        image = self.grab().toImage()
        if image.isNull() or not image.hasAlphaChannel():
            return
        if image.size() != self.size():
            image = image.scaled(self.size())
        image.setDevicePixelRatio(1.0)
        alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
        alpha.reinterpretAsFormat(QImage.Format.Format_Indexed8)
        alpha.setColorTable(self._alpha_colors)
        mask = QRegion(QBitmap.fromImage(alpha, Qt.ImageConversionFlag.ThresholdDither))
        if mask.isEmpty():
            return
        # Allow for antialiased edges and motion between paint frames.
        padded = mask | mask.translated(-3, 0) | mask.translated(3, 0)
        padded = padded | padded.translated(0, -3) | padded.translated(0, 3)
        if padded != self.mask():
            self.setMask(padded)


def main():
    app = QApplication(sys.argv[:1])
    app.setApplicationName("My Companion")
    with pet_gateway(Settings.from_env()) as settings:
        window = PetWindow(settings)
        window.show()
        app.exec()


if __name__ == "__main__":
    main()
