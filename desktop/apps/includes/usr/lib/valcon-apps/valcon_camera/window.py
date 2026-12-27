"""The window: the camera's picture, and below it what takes a photo or records a video.

The picture is drawn with the processor, so it also shows where there is no 3D graphics.
"""
import contextlib
import errno
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QBuffer, QDateTime, QEvent, QRectF, QSize, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter
from PySide6.QtMultimedia import (QAudioInput, QCamera, QCameraDevice, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder, QVideoFrame,
                                  QVideoSink)
from PySide6.QtWidgets import QAbstractButton, QComboBox, QMainWindow, QStackedWidget, QWidget

import surface
from valcon_apps import ui
from valcon_apps.awake import Awake
from valcon_apps.ui import box, label

USB_LOCK = Path("/var/lib/valcon-security/state.json")
MAKER = Path("/sys/class/dmi/id/sys_vendor")
WAIT = 8000         # a camera that shows nothing for so many milliseconds does not work
SPARE = 100 << 20   # what a video leaves free. An MP4 gets its table of contents at the end, and nothing of it plays without that


def best(formats):
    """The largest picture up to Full HD that still moves well. Many cameras offer more, but only as a slide show."""
    def worth(f):
        size, speed = f.resolution(), f.maxFrameRate()
        return speed >= 14, size.width() <= 1920 and size.height() <= 1080, size.width() * size.height(), min(speed, 30)
    return max(formats, key=worth, default=None)


def file_for(place, ending):
    """A new file in the folder Camera of the user's pictures or videos, named by the time."""
    folder = Path(QStandardPaths.writableLocation(place)) / "Camera"
    folder.mkdir(parents=True, exist_ok=True)
    name = QDateTime.currentDateTime().toString("yyyy-MM-dd HH.mm.ss")
    return next(p for n in range(1, 1000) if not (p := folder / f"{name}{f' ({n})' if n > 1 else ''}.{ending}").exists())


def is_full(folder):
    """Whether the disk has no room for a video, or for more of it."""
    try:
        return shutil.disk_usage(folder).free < SPARE
    except OSError:
        return False


def nothing_found():
    """What to do when Linux sees no camera. In a virtual machine the camera first belongs to the other system."""
    try:
        maker = MAKER.read_text()
    except OSError:
        maker = ""
    if "VMware" in maker:
        return "In VMware's menu, open VM, Removable Devices and your camera, and choose Connect. Close the programs in Windows that use it first."
    if "innotek" in maker or "Oracle" in maker:
        return "In VirtualBox's menu, open Devices and USB, and choose your camera. Close the programs in Windows that use it first."
    with contextlib.suppress(OSError):
        if '"mode": true' in USB_LOCK.read_text():
            return "Security mode is on, and it blocks new USB devices. Turn it off for a moment, and plug the camera in again."
    return "Plug in a webcam. If your laptop has one, look for a switch or a key with a camera on it, or a cover over the lens."


class Picture(QWidget):
    """Shows what the camera sees, as large as fits, like a mirror if wanted."""

    def __init__(self):
        super().__init__()
        self.image, self.mirror, self.flash = QImage(), True, 0.
        self.setMinimumSize(320, 180)
        self.setAccessibleName("Picture of the camera")

    def show_image(self, image):
        self.image = image
        self.update()

    def blink(self):
        """A short white light says that the photo was taken."""
        self.flash = .7
        self.update()
        QTimer.singleShot(90, self.dim)

    def dim(self):
        self.flash = 0.
        self.update()

    def paintEvent(self, _event):
        p, area = QPainter(self), QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipPath(surface.outline(area))
        p.fillRect(area, Qt.GlobalColor.black)
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        where = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.save()
        if self.mirror:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        p.drawImage(where, self.image)
        p.restore()
        if self.flash:
            p.fillRect(area, surface.faint(Qt.GlobalColor.white, self.flash))


class Shutter(surface.Reached, QAbstractButton):
    """The large round button. It takes a photo, or starts and ends a video."""

    def __init__(self, action):
        super().__init__()
        self.video = self.running = False
        self.setFixedSize(64, 64)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda: action())
        self.say(False, False)

    def say(self, video, running):
        self.video, self.running = video, running
        name = "Stop recording" if running else "Record a video" if video else "Take a photo"
        self.setToolTip(f"{name} (Space)")
        self.setAccessibleName(name)
        self.update()

    def paintEvent(self, _event):
        p, tones = QPainter(self), surface.Tones(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.35)
        ring = p.pen()
        ring.setColor(tones.loud)
        ring.setWidthF(3)
        p.setPen(ring)
        p.drawEllipse(QRectF(3, 3, 58, 58))
        if self.reached():      # a second ring
            ring.setWidthF(1.5)
            p.setPen(ring)
            p.drawEllipse(QRectF(7, 7, 50, 50))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tones.accent)
        inner = 17 if self.isDown() else 14 if not self.running else 21
        round_ = 5 if self.running else 32
        p.drawRoundedRect(QRectF(self.rect()).adjusted(inner - 4, inner - 4, 4 - inner, 4 - inner), round_, round_)


class Last(surface.Reached, QAbstractButton):
    """A small picture of the last photo or video. It opens it."""

    def __init__(self, action):
        super().__init__()
        self.setFixedSize(QSize(80, 48))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda: action())
        self.image, self.video = QImage(), False
        self.setVisible(False)

    def show_file(self, image, video):
        self.image = image.scaled(self.size() * self.devicePixelRatioF(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        self.video = video
        name = "Open the video" if video else "Open the photo"
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setVisible(True)
        self.update()

    def paintEvent(self, _event):
        p, tones, area = QPainter(self), surface.Tones(self), QRectF(self.rect())
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shape = surface.outline(area.adjusted(1, 1, -1, -1), surface.SMALL, surface.SMALL_CUT)
        p.setClipPath(shape)
        size = QSize(self.image.size()).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
        p.drawImage(QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height()), self.image)
        if self.video:
            surface.line_icon(p, "player-play", QRectF(31, 15, 18, 18), QColor("white"))
        p.setClipping(False)
        p.strokePath(shape, tones.accent if self.reached() or self.underMouse() else tones.edge)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(ui.names.name("camera"))
        self.resize(960, 680)
        self.setMinimumSize(520, 400)
        self.camera, self.recorder, self.file, self.problem = None, None, "", ""
        self.leaving = self.hidden = self.saving = self.begun = False
        self.awake = Awake(ui.names.name("camera"))
        self.make()
        self.late = QTimer(self, singleShot=True, interval=WAIT, timeout=self.nothing_comes)
        self.clock = QTimer(self, interval=500, timeout=self.show_time)
        self.settle = QTimer(self, singleShot=True, interval=700, timeout=lambda: self.seen(self.windowHandle().isExposed()))
        self.session = self.sink = self.devices = None
        if any(Path("/dev").glob("video*")):
            self.show_state()
        else:
            self.fail("No camera found", nothing_found())

    def make(self):
        self.picture = Picture()
        self.icon, self.title, self.note = surface.Badge("video"), label("", "title"), label("", muted=True)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setFixedWidth(440)
        self.again = surface.Button("Try again", self.look, icon="refresh")
        words = [box(1, w, 1, across=True) for w in (self.icon, self.note, self.again)]
        self.message = ui.page(1, words[0], self.title, words[1], words[2], 1, gap=14, margins=24)
        self.stage = QStackedWidget()
        self.stage.addWidget(self.picture)
        self.stage.addWidget(self.message)

        self.which = QComboBox()
        self.which.setAccessibleDescription("Camera")
        self.which.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.which.setMinimumContentsLength(14)
        self.which.hide()       # until there is a choice
        self.which.activated.connect(lambda _i: self.open(self.which.currentData()))
        self.kind = surface.Segments((("photo", "Photo"), ("video", "Video")), room=28)
        self.kind.setAccessibleName("What to take")
        self.kind.show_value("photo")
        self.kind.chosen.connect(lambda _kind: self.show_state())
        self.mirror = surface.IconButton("rotate", "Show my picture like a mirror", self.turn)
        self.shutter = Shutter(self.press)
        self.last = Last(self.open_file)
        self.time = label("", "strong", wrap=False)
        left = ui.page(self.kind, self.which, 1, across=True, gap=10)
        right = ui.page(1, self.time, self.mirror, self.last, across=True, gap=10)
        bar = box(across=True, gap=12)
        bar.addWidget(left, 1)
        bar.addWidget(self.shutter)
        bar.addWidget(right, 1)
        below = box(bar, margins=(0, 12, 0, 0))
        page = ui.page(margins=16, gap=0)
        page.layout().addWidget(self.stage, 1)
        page.layout().addLayout(below)
        self.setCentralWidget(page)

    # --- The camera

    def begin(self):
        """Load what works with cameras. That takes a moment, so the window is on the screen first."""
        self.session, self.sink = QMediaCaptureSession(), QVideoSink()
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.frame)
        self.devices = QMediaDevices(self)
        self.devices.videoInputsChanged.connect(self.look)
        self.look()

    def look(self):
        """Find the cameras. Keep the one that is open if it is still there."""
        found = QMediaDevices.videoInputs()
        self.which.clear()
        for device in found:
            self.which.addItem(ui.plain(device.description(), 60), device)
        self.which.setVisible(len(found) > 1)
        if self.camera and not self.problem and self.camera.cameraDevice() in found:
            self.which.setCurrentIndex(found.index(self.camera.cameraDevice()))
        elif found:
            preferred = QMediaDevices.defaultVideoInput()
            self.which.setCurrentIndex(found.index(preferred) if preferred in found else 0)
            self.open(self.which.currentData())
        else:
            self.close_camera()
            self.fail("No camera found", nothing_found())

    def open(self, device):
        self.close_camera()
        self.problem = ""
        self.camera = QCamera(device if isinstance(device, QCameraDevice) else QMediaDevices.defaultVideoInput())
        if chosen := best(self.camera.cameraDevice().videoFormats()):
            self.camera.setCameraFormat(chosen)
        self.camera.errorOccurred.connect(self.broken)
        self.session.setCamera(self.camera)
        self.start_camera()
        self.show_state()

    def start_camera(self):
        """The camera, and its light, are only on while the window can be seen."""
        if self.camera and not self.hidden:
            self.camera.start()
            self.late.start()

    def close_camera(self):
        self.stop_recording()
        self.late.stop()
        if self.camera:
            self.camera.errorOccurred.disconnect(self.broken)
            self.camera.stop()
            self.session.setCamera(None)
            self.camera.deleteLater()
        self.camera = None
        self.picture.show_image(QImage())

    def broken(self, _error, text):
        self.camera_failed(text)

    def nothing_comes(self):
        self.camera_failed("")

    def camera_failed(self, _text):
        self.stop_recording()
        self.late.stop()
        self.camera.stop()
        self.fail("The camera shows no picture", "Another program may be using it. Close video calls and browser tabs that show your picture, and try again.")

    def fail(self, title, note):
        self.problem = title
        self.title.setText(title)
        self.note.setText(note)
        self.show_state()
        self.again.setFocus()

    def frame(self, frame):
        if not self.camera or not frame.isValid():
            return
        self.late.stop()
        image = QVideoFrame(frame).toImage()
        if image.isNull():
            return
        if self.picture.image.isNull() or self.problem:
            self.problem = ""
            self.picture.show_image(image)
            self.show_state()
        else:
            self.picture.show_image(image)

    # --- Photos and videos

    def recording(self):
        return self.recorder is not None

    def ready(self):
        return bool(self.camera) and not self.problem and not self.picture.image.isNull()

    def press(self):
        if self.recording():
            self.stop_recording()
        elif self.ready():
            self.record() if self.kind.value() == "video" else self.photo()

    def photo(self):
        image = self.picture.image.copy()
        try:
            path = file_for(QStandardPaths.StandardLocation.PicturesLocation, "jpg")
            photo = QBuffer()
            image.save(photo, "JPEG", 92)
            try:
                path.write_bytes(photo.data().data())   # Qt would not say when the last part does not fit on the disk
            except OSError:
                path.unlink(missing_ok=True)
                raise
        except OSError as e:
            ui.tell(self, "The photo was not saved", surface.reason(e))
            return
        self.picture.blink()
        self.keep(path, image, False)

    def record(self):
        kind = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        kind.setVideoCodec(QMediaFormat.VideoCodec.H264)
        kind.setAudioCodec(QMediaFormat.AudioCodec.AAC)
        kind.resolveForEncoding(QMediaFormat.ResolveFlags.RequiresVideo)
        try:
            path = file_for(QStandardPaths.StandardLocation.MoviesLocation, kind.mimeType().preferredSuffix() or "mp4")
            if not os.access(path.parent, os.W_OK):
                raise PermissionError(errno.EACCES, "Permission denied")
            if is_full(path.parent):
                raise OSError(errno.ENOSPC, "No space left on device")
        except OSError as e:
            ui.tell(self, "The video can't be saved", surface.reason(e))
            return
        # Without a microphone the video has no sound, which is better than no video
        microphone = QMediaDevices.defaultAudioInput()
        self.session.setAudioInput(QAudioInput(microphone, self) if not microphone.isNull() else None)
        self.recorder = QMediaRecorder(self)
        self.recorder.setMediaFormat(kind)
        self.recorder.setQuality(QMediaRecorder.Quality.HighQuality)
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(path)))
        self.recorder.errorOccurred.connect(self.not_recorded)
        self.recorder.recorderStateChanged.connect(self.recorded)
        self.session.setRecorder(self.recorder)
        self.first = self.picture.image.copy()
        self.trouble = ""
        self.awake.hold("Recording a video")
        self.recorder.record()
        if self.recording():        # it can fail at once
            self.clock.start()
            self.show_state()

    def stop_recording(self):
        """Ask for the end. Writing what is left can take a moment on a slow computer."""
        if self.recorder and not self.saving:
            self.saving = True
            self.clock.stop()
            self.time.setText("Saving…")
            self.show_state()
            self.recorder.stop()
            if self.recorder and self.recorder.recorderState() == QMediaRecorder.RecorderState.StoppedState:
                self.recorded(QMediaRecorder.RecorderState.StoppedState)    # it never began, so it does not say that it ended

    def not_recorded(self, _error, text):
        self.trouble = self.trouble or text or "The recording ended by itself."
        self.stop_recording()

    def recorded(self, state):
        """The file is complete when the recorder says that it stopped."""
        if state != QMediaRecorder.RecorderState.StoppedState or not self.recorder:
            return
        path = Path(self.recorder.actualLocation().toLocalFile())
        self.recorder.deleteLater()
        self.recorder, self.saving = None, False
        self.awake.let_go()
        self.clock.stop()
        self.time.setText("")
        if path.is_file() and path.stat().st_size:
            self.keep(path, self.first, True)
        else:       # ended before the first picture was written
            if path.is_file():
                path.unlink()
            self.trouble = self.trouble or "It was too short, so there is no video."
        if self.leaving:
            self.close()
            return
        self.show_state()
        self.settle.start()         # the window may have been minimized in the meantime
        if self.trouble:
            QTimer.singleShot(0, lambda: ui.tell(self, "The recording ended early", ui.plain(self.trouble)))

    def keep(self, path, image, video):
        self.file = str(path)
        self.last.show_file(image, video)

    def open_file(self):
        if os.path.exists(self.file):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.file))
        else:
            self.last.setVisible(False)

    # --- The window

    def turn(self):
        self.picture.mirror = not self.picture.mirror
        self.mirror.setToolTip("Show my picture as others see it" if self.picture.mirror else "Show my picture like a mirror")
        self.picture.update()

    def show_time(self):
        if self.recorder:
            s = self.recorder.duration() // 1000
            self.time.setText(f"{s // 60}:{s % 60:02}")
            if is_full(Path(self.recorder.outputLocation().toLocalFile()).parent):
                self.trouble = "The disk is almost full. The video until now is saved."
                self.stop_recording()

    def show_state(self):
        """Fit all controls to what is possible now."""
        self.stage.setCurrentWidget(self.message if self.problem else self.picture)
        self.shutter.say(self.kind.value() == "video", self.recording())
        self.shutter.setEnabled(not self.saving and (self.ready() or self.recording()))
        self.mirror.setEnabled(self.ready())
        for w in (self.kind, self.which):
            w.setEnabled(not self.recording())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self.press()
        else:
            super().keyPressEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.windowHandle().installEventFilter(self)

    def eventFilter(self, watched, event):
        """Wayland never says that a window is minimized, only that nobody sees it any more."""
        if event.type() == QEvent.Type.Expose:
            self.settle.start()     # it says so for a moment also when the window only changes
            if not self.begun:
                self.begun = True
                QTimer.singleShot(0, self, self.begin)      # after the window is drawn
        return super().eventFilter(watched, event)

    def seen(self, visible):
        """Turn the camera off while nobody sees the window, unless it records."""
        if visible == (not self.hidden) or self.recording():
            return
        self.hidden = not visible
        if self.hidden and self.camera:
            self.late.stop()
            self.camera.stop()
        elif not self.problem:
            self.start_camera()

    def come(self, _page="", token=""):
        ui.to_front(self, token)

    def closeEvent(self, event):
        if self.recording():        # first finish the file
            self.leaving = True
            self.stop_recording()
            if self.recording():
                event.ignore()
                return
        self.close_camera()
        event.accept()
