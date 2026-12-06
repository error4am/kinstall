"""Obsidian Precision minimal dark PyQt6 GUI for Kali Universal Installer (kinstall)."""

from __future__ import annotations

import html
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .detector import format_size
from .installers import InstallOptions, UniversalInstaller
from .registry import InstalledRecord

# Obsidian Precision palette (generated via Stitch)
OBSIDIAN_QSS = """
QMainWindow, QWidget {
    background-color: #121316;
    color: #e3e2e6;
    font-family: "Inter", "Cantarell", "DejaVu Sans", sans-serif;
    font-size: 13px;
}

/* Header bar */
QFrame#HeaderBar {
    background-color: #1b1b1f;
    border-bottom: 1px solid #262a31;
}
QLabel#Wordmark {
    background: transparent;
    color: #e3e2e6;
    font-size: 15px;
    font-weight: 600;
}
QLabel#VersionPill {
    background-color: #292a2d;
    border: 1px solid #353a42;
    border-radius: 6px;
    color: #9faab4;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    padding: 2px 7px;
}

/* Segmented navigation */
QFrame#NavPillContainer {
    background-color: #121316;
    border: 1px solid #282c34;
    border-radius: 9px;
}
QPushButton#NavTab {
    background-color: transparent;
    border: none;
    border-radius: 6px;
    color: #9aa4ad;
    font-size: 13px;
    font-weight: 500;
    padding: 5px 15px;
}
QPushButton#NavTab:hover {
    background-color: #22242a;
    color: #e3e2e6;
}
QPushButton#NavTab[active="true"] {
    background-color: #292a2d;
    color: #8ed5ff;
    font-weight: 600;
}

/* Status pill & icon button */
QFrame#StatusPill {
    background-color: #1f1f23;
    border: 1px solid #2c3139;
    border-radius: 7px;
}
QLabel#StatusText {
    background: transparent;
    color: #bdc8d1;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}
QPushButton#IconBtn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    color: #9aa4ad;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 8px;
}
QPushButton#IconBtn:hover {
    background-color: #292a2d;
    border-color: #353a42;
    color: #e3e2e6;
}
QPushButton#IconBtn[active="true"] {
    background-color: #292a2d;
    border-color: #353a42;
    color: #8ed5ff;
}

/* DropZone */
QFrame#DropZone {
    background-color: #15161a;
    border: 1px dashed #343b44;
    border-radius: 12px;
}
QFrame#DropZone[hover="true"] {
    background-color: #181a20;
    border: 1px dashed #5ba7cf;
}
QFrame#DropZone[dragActive="true"] {
    background-color: #172028;
    border: 1px solid #38bdf8;
}
QLabel#DropTitle {
    background: transparent;
    color: #e3e2e6;
    font-size: 15px;
    font-weight: 600;
}
QLabel#DropFormats {
    background: transparent;
    color: #87929a;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}

/* Cards */
QFrame#PackageCard, QFrame#DetailCard {
    background-color: #1b1b1f;
    border: 1px solid #292e35;
    border-radius: 10px;
}
QLabel#PkgFilename {
    background: transparent;
    color: #e3e2e6;
    font-size: 13px;
    font-weight: 600;
}
QLabel#PkgSize {
    background: transparent;
    color: #87929a;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}
QLabel#FormatBadge {
    background-color: #292a2d;
    border: 1px solid #373d46;
    border-radius: 4px;
    color: #8ed5ff;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 6px;
}
QLabel#MutedLabel {
    background: transparent;
    color: #9aa4ad;
    font-size: 12px;
    font-weight: 500;
}
QFrame#VDivider {
    background-color: #2c3138;
    max-width: 1px;
    min-width: 1px;
}

/* Inputs */
QLineEdit {
    background-color: #1f1f23;
    border: 1px solid #313740;
    border-radius: 7px;
    color: #e3e2e6;
    padding: 5px 10px;
    font-size: 13px;
    selection-background-color: #214b61;
    selection-color: #c4e7ff;
}
QLineEdit:focus {
    border-color: #38bdf8;
    background-color: #191b20;
}
QLineEdit::placeholder {
    color: #6b747e;
}

/* Buttons */
QPushButton#GhostBtn {
    background-color: #1f1f23;
    border: 1px solid #333942;
    border-radius: 7px;
    color: #e3e2e6;
    font-size: 13px;
    font-weight: 500;
    padding: 6px 14px;
}
QPushButton#GhostBtn:hover {
    background-color: #292a2d;
    border-color: #424a56;
}
QPushButton#GhostBtn:disabled {
    background-color: #18191d;
    border-color: #252930;
    color: #555d66;
}

QPushButton#BrowseBtn {
    background-color: #292a2d;
    border: 1px solid #3a404a;
    border-radius: 7px;
    color: #e3e2e6;
    font-size: 13px;
    font-weight: 500;
    padding: 7px 18px;
}
QPushButton#BrowseBtn:hover {
    background-color: #343538;
    border-color: #4b5360;
}

QPushButton#PrimaryBtn {
    background-color: #38bdf8;
    border: 1px solid #38bdf8;
    border-radius: 7px;
    color: #002838;
    font-size: 13px;
    font-weight: 600;
    padding: 6px 18px;
}
QPushButton#PrimaryBtn:hover {
    background-color: #5bcafb;
    border-color: #5bcafb;
}
QPushButton#PrimaryBtn:pressed {
    background-color: #22a8e6;
}
QPushButton#PrimaryBtn:disabled {
    background-color: #232830;
    border-color: #2b313a;
    color: #5c6672;
}

QPushButton#DangerBtn {
    background-color: #261619;
    border: 1px solid #59262c;
    border-radius: 7px;
    color: #ffb4ab;
    font-size: 13px;
    font-weight: 500;
    padding: 6px 14px;
}
QPushButton#DangerBtn:hover {
    background-color: #381c20;
    border-color: #7d323b;
    color: #ffdad6;
}
QPushButton#DangerBtn:disabled {
    background-color: #18191d;
    border-color: #252930;
    color: #555d66;
}

/* Console drawer */
QFrame#ConsolePanel {
    background-color: #0d0e11;
    border-top: 1px solid #252930;
}
QFrame#ConsoleHeader {
    background-color: #0d0e11;
    border-bottom: 1px solid #1c1f25;
}
QLabel#ConsoleTitle {
    background: transparent;
    color: #87929a;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1px;
}
QPushButton#ClearBtn {
    background: transparent;
    border: none;
    color: #87929a;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    padding: 2px 6px;
}
QPushButton#ClearBtn:hover {
    color: #e3e2e6;
}
QTextEdit#ConsoleLogs {
    background-color: #0d0e11;
    border: none;
    color: #bdc8d1;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    selection-background-color: #214b61;
}

/* Installed Apps Table */
QTableWidget#AppsTable {
    background-color: #15161a;
    alternate-background-color: #18191e;
    border: 1px solid #262b32;
    border-radius: 10px;
    gridline-color: #1e2229;
    outline: none;
    selection-background-color: #1f2d38;
    selection-color: #e3e2e6;
}
QTableWidget#AppsTable::item {
    padding: 8px 12px;
    border-bottom: 1px solid #1e2228;
}
QTableWidget#AppsTable::item:selected {
    background-color: #1e2d3a;
    color: #e3e2e6;
}
QHeaderView::section {
    background-color: #1b1b1f;
    color: #87929a;
    border: none;
    border-bottom: 1px solid #262b32;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    font-weight: 500;
    padding: 8px 12px;
    text-align: left;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2c313a;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #3d4450;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


class CubeIconWidget(QWidget):
    """Minimal geometric cube icon matching Stitch's Obsidian Precision brand mark."""

    def __init__(self, size: int = 26, box_bg: str = "#292a2d", stroke: str = "#8ed5ff", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = size
        self._box_bg = QColor(box_bg)
        self._stroke = QColor(stroke)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Rounded container
        rect = QRectF(0.5, 0.5, self._size - 1.0, self._size - 1.0)
        p.setBrush(self._box_bg)
        p.setPen(QPen(QColor("#363c45"), 1.0))
        p.drawRoundedRect(rect, 7.0, 7.0)

        # Isometric hexagon/cube
        cx = self._size / 2.0
        cy = self._size / 2.0
        r = self._size * 0.27
        dx = r * 0.866
        dy = r * 0.5

        top = QPointF(cx, cy - r)
        tr = QPointF(cx + dx, cy - dy)
        br = QPointF(cx + dx, cy + dy)
        bot = QPointF(cx, cy + r)
        bl = QPointF(cx - dx, cy + dy)
        tl = QPointF(cx - dx, cy - dy)
        center = QPointF(cx, cy)

        pen = QPen(self._stroke, 1.35)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        path = QPainterPath()
        path.moveTo(top)
        path.lineTo(tr)
        path.lineTo(br)
        path.lineTo(bot)
        path.lineTo(bl)
        path.lineTo(tl)
        path.closeSubpath()
        p.drawPath(path)

        inner_pen = QPen(self._stroke, 1.15)
        inner_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(inner_pen)
        p.drawLine(center, tr)
        p.drawLine(center, tl)
        p.drawLine(center, bot)


class DropBoxGlyph(QWidget):
    """Thin-stroke archive/box glyph inside a 44x44 minimal rounded badge."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._active = False
        self.setFixedSize(44, 44)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, 43.0, 43.0)
        p.setBrush(QColor("#1f1f23"))
        border = QColor("#38bdf8") if self._active else QColor("#323841")
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, 10.0, 10.0)

        stroke = QColor("#8ed5ff") if self._active else QColor("#9aa4ad")
        pen = QPen(stroke, 1.45)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Lid
        p.drawRoundedRect(QRectF(14.0, 14.5, 16.0, 3.8), 1.0, 1.0)
        # Body
        p.drawRoundedRect(QRectF(15.2, 18.3, 13.6, 11.2), 1.5, 1.5)
        # Handle slot
        p.drawLine(QPointF(19.5, 22.3), QPointF(24.5, 22.3))


class StatusDot(QWidget):
    """Minimal 7px semantic status dot."""

    def __init__(self, color: str = "#38bdf8", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(8, 8)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QRectF(1.0, 1.0, 6.0, 6.0))


class PillToggle(QAbstractButton):
    """Minimal Obsidian Precision pill toggle switch with inline label."""

    def __init__(self, label: str, checked: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setText(label)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._track_w = 28
        self._track_h = 16
        self._gap = 8
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self.font())
        w = self._track_w + self._gap + fm.horizontalAdvance(self.text()) + 4
        return QSize(w, max(22, fm.height() + 4))

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cy = self.height() / 2.0
        track_rect = QRectF(0.5, cy - self._track_h / 2.0, self._track_w, self._track_h)

        if self.isChecked():
            track_color = QColor("#38bdf8")
            thumb_color = QColor("#002d3e")
            thumb_x = track_rect.right() - self._track_h + 2.0
        else:
            track_color = QColor("#31343b")
            thumb_color = QColor("#9aa4ad")
            thumb_x = track_rect.left() + 2.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(track_rect, self._track_h / 2.0, self._track_h / 2.0)

        thumb_d = self._track_h - 4.0
        p.setBrush(thumb_color)
        p.drawEllipse(QRectF(thumb_x, track_rect.top() + 2.0, thumb_d, thumb_d))

        # Label text
        label_color = QColor("#d0d7df") if self.underMouse() or self.isChecked() else QColor("#8f9aa4")
        p.setPen(label_color)
        font = QFont(self.font())
        font.setPointSize(9)
        font.setWeight(QFont.Weight.Medium)
        p.setFont(font)
        text_rect = QRectF(self._track_w + self._gap, 0, self.width() - self._track_w - self._gap, self.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class DropZone(QFrame):
    """Spacious minimal dashed dropzone supporting drag-and-drop and click-to-browse."""

    fileDropped = pyqtSignal(str)
    browseClicked = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumHeight(230)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)
        layout.setContentsMargins(24, 28, 24, 28)

        self.glyph = DropBoxGlyph()
        layout.addWidget(self.glyph, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(4)

        self.title_label = QLabel("Drop a package to install")
        self.title_label.setObjectName("DropTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_label)

        self.formats_label = QLabel(".deb  ·  .tar.gz  ·  .trz  ·  .zip  ·  .AppImage  ·  .rpm  ·  ELF")
        self.formats_label.setObjectName("DropFormats")
        self.formats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.formats_label)

        layout.addSpacing(6)
        self.browse_btn = QPushButton("Browse files")
        self.browse_btn.setObjectName("BrowseBtn")
        self.browse_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.browse_btn.clicked.connect(self.browseClicked.emit)
        layout.addWidget(self.browse_btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def _refresh_style(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.setProperty("hover", True)
        self.glyph.set_active(True)
        self._refresh_style()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("hover", False)
        self.glyph.set_active(False)
        self._refresh_style()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.browseClicked.emit()
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.glyph.set_active(True)
            self._refresh_style()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dragActive", False)
        self.glyph.set_active(False)
        self._refresh_style()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self.setProperty("dragActive", False)
        self.glyph.set_active(False)
        self._refresh_style()
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.fileDropped.emit(local)


class InstallWorker(QThread):
    """Background worker to run install without freezing the GUI."""

    logLine = pyqtSignal(str)
    finishedOk = pyqtSignal(object)
    finishedErr = pyqtSignal(str)

    def __init__(self, installer: UniversalInstaller, file_path: str, options: InstallOptions) -> None:
        super().__init__()
        self.installer = installer
        self.file_path = file_path
        self.options = options

    def run(self) -> None:
        try:
            rec = self.installer.install(self.file_path, options=self.options, log=self.logLine.emit)
            self.finishedOk.emit(rec)
        except Exception as exc:
            self.finishedErr.emit(str(exc))


class UninstallWorker(QThread):
    """Background worker to run uninstall cleanly."""

    logLine = pyqtSignal(str)
    finishedOk = pyqtSignal(object)
    finishedErr = pyqtSignal(str)

    def __init__(self, installer: UniversalInstaller, app_id: str) -> None:
        super().__init__()
        self.installer = installer
        self.app_id = app_id

    def run(self) -> None:
        try:
            rec = self.installer.uninstall(self.app_id, log=self.logLine.emit, use_pkexec=True)
            self.finishedOk.emit(rec)
        except Exception as exc:
            self.finishedErr.emit(str(exc))


class MainWindow(QMainWindow):
    """Minimal dark Obsidian Precision desktop window for kinstall."""

    def __init__(self, initial_file: Optional[str] = None) -> None:
        super().__init__()
        self.installer = UniversalInstaller()
        self.current_file: Optional[str] = None
        self.current_format: Optional[str] = None
        self.worker: Optional[QThread] = None
        self.records: list[InstalledRecord] = []

        self.setWindowTitle(f"kinstall — Universal Package Installer")
        self.resize(960, 680)
        self.setMinimumSize(820, 560)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 1) Minimal Header Bar
        outer.addWidget(self._build_header())

        # 2) Stacked Main Views (Install | Installed)
        self.stack = QStackedWidget()
        self.install_page = self._build_install_page()
        self.installed_page = self._build_installed_page()
        self.stack.addWidget(self.install_page)
        self.stack.addWidget(self.installed_page)
        outer.addWidget(self.stack, stretch=1)

        # 3) Collapsible Console Drawer
        self.console_panel = self._build_console_panel()
        outer.addWidget(self.console_panel)

        self.refresh_installed_table()
        self._set_nav_index(0)

        if initial_file:
            self.load_file(initial_file)
        else:
            self._log("kinstall", "Ready. Drop a .deb, archive, AppImage, binary, or script above.")

    # ── Builders ──────────────────────────────────────────────────────────────

    def _build_header(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(54)

        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(12)

        # Left: Cube icon + wordmark + version pill
        left = QHBoxLayout()
        left.setSpacing(9)
        left.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        left.addWidget(CubeIconWidget(size=26), alignment=Qt.AlignmentFlag.AlignVCenter)
        wordmark = QLabel("kinstall")
        wordmark.setObjectName("Wordmark")
        left.addWidget(wordmark, alignment=Qt.AlignmentFlag.AlignVCenter)
        ver = QLabel(f"v{__version__.rsplit('.', 1)[0]}")
        ver.setObjectName("VersionPill")
        ver.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        left.addWidget(ver, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(left)

        row.addStretch()

        # Center: Segmented pill switcher
        nav_frame = QFrame()
        nav_frame.setObjectName("NavPillContainer")
        nav_frame.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        nav_layout = QHBoxLayout(nav_frame)
        nav_layout.setContentsMargins(4, 3, 4, 3)
        nav_layout.setSpacing(4)

        self.nav_install_btn = QPushButton("Install")
        self.nav_install_btn.setObjectName("NavTab")
        self.nav_install_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.nav_install_btn.clicked.connect(lambda: self._set_nav_index(0))

        self.nav_installed_btn = QPushButton("Installed")
        self.nav_installed_btn.setObjectName("NavTab")
        self.nav_installed_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.nav_installed_btn.clicked.connect(lambda: self._set_nav_index(1))

        nav_layout.addWidget(self.nav_install_btn)
        nav_layout.addWidget(self.nav_installed_btn)
        row.addWidget(nav_frame, alignment=Qt.AlignmentFlag.AlignVCenter)

        row.addStretch()

        # Right: Status pill + Console toggle
        right = QHBoxLayout()
        right.setSpacing(8)
        right.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        status_pill = QFrame()
        status_pill.setObjectName("StatusPill")
        status_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        sp_layout = QHBoxLayout(status_pill)
        sp_layout.setContentsMargins(10, 5, 10, 5)
        sp_layout.setSpacing(7)
        self.status_dot = StatusDot("#38bdf8")
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("StatusText")
        sp_layout.addWidget(self.status_dot, alignment=Qt.AlignmentFlag.AlignVCenter)
        sp_layout.addWidget(self.status_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        right.addWidget(status_pill, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.console_toggle_btn = QPushButton(">_")
        self.console_toggle_btn.setObjectName("IconBtn")
        self.console_toggle_btn.setToolTip("Toggle Console Drawer")
        self.console_toggle_btn.setProperty("active", True)
        self.console_toggle_btn.setFixedHeight(28)
        self.console_toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.console_toggle_btn.clicked.connect(self._toggle_console)
        right.addWidget(self.console_toggle_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        row.addLayout(right)
        return bar

    def _build_install_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(16)

        # Dropzone
        self.drop_zone = DropZone()
        self.drop_zone.fileDropped.connect(self.load_file)
        self.drop_zone.browseClicked.connect(self._browse_file)
        layout.addWidget(self.drop_zone, stretch=1)

        # Single-card horizontal package details bar (exact Stitch structure)
        card = QFrame()
        card.setObjectName("PackageCard")
        card_row = QHBoxLayout(card)
        card_row.setContentsMargins(16, 13, 16, 13)
        card_row.setSpacing(14)

        # Left: package icon + filename + format badge + size
        card_row.addWidget(CubeIconWidget(size=36, box_bg="#1f1f23", stroke="#8ed5ff"))

        meta_col = QVBoxLayout()
        meta_col.setSpacing(2)
        top_meta = QHBoxLayout()
        top_meta.setSpacing(8)
        self.file_label = QLabel("No file selected")
        self.file_label.setObjectName("PkgFilename")
        self.file_label.setMaximumWidth(150)
        self.format_badge = QLabel("NONE")
        self.format_badge.setObjectName("FormatBadge")
        self.format_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.format_badge.setVisible(False)
        top_meta.addWidget(self.file_label)
        top_meta.addWidget(self.format_badge)
        top_meta.addStretch()

        self.size_label = QLabel("Drop or browse above")
        self.size_label.setObjectName("PkgSize")

        meta_col.addLayout(top_meta)
        meta_col.addWidget(self.size_label)
        card_row.addLayout(meta_col, stretch=1)

        # Middle: App Name input + divider + 2 pill switches
        name_lbl = QLabel("App Name")
        name_lbl.setObjectName("MutedLabel")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("auto")
        self.name_input.setFixedWidth(104)

        card_row.addWidget(name_lbl)
        card_row.addWidget(self.name_input)

        divider = QFrame()
        divider.setObjectName("VDivider")
        divider.setFixedHeight(22)
        card_row.addWidget(divider)

        self.desktop_cb = PillToggle("Desktop shortcut", checked=True)
        self.bin_cb = PillToggle("Link to PATH", checked=True)
        card_row.addWidget(self.desktop_cb)
        card_row.addWidget(self.bin_cb)

        # Right: Inspect (ghost) + Install (primary cyan)
        self.inspect_btn = QPushButton("Inspect")
        self.inspect_btn.setObjectName("GhostBtn")
        self.inspect_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.inspect_btn.setEnabled(False)
        self.inspect_btn.clicked.connect(self._inspect_current)

        self.install_btn = QPushButton("Install")
        self.install_btn.setObjectName("PrimaryBtn")
        self.install_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self._start_install)

        card_row.addWidget(self.inspect_btn)
        card_row.addWidget(self.install_btn)

        layout.addWidget(card)
        return page

    def _build_installed_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Search + Refresh
        top = QHBoxLayout()
        top.setSpacing(10)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter installed apps by name, format, or command...")
        self.search_input.textChanged.connect(self._filter_table)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("GhostBtn")
        refresh_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        refresh_btn.clicked.connect(self.refresh_installed_table)

        top.addWidget(self.search_input, stretch=1)
        top.addWidget(refresh_btn)
        layout.addLayout(top)

        # Table
        self.table = QTableWidget(0, 5)
        self.table.setObjectName("AppsTable")
        self.table.setHorizontalHeaderLabels(["APP", "FORMAT", "COMMAND / PKG", "LOCATION", "INSTALLED"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)

        hdr = self.table.horizontalHeader()
        hdr.setHighlightSections(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        layout.addWidget(self.table, stretch=1)

        # Bottom detail & action bar
        detail_card = QFrame()
        detail_card.setObjectName("DetailCard")
        drow = QHBoxLayout(detail_card)
        drow.setContentsMargins(16, 12, 16, 12)
        drow.setSpacing(12)

        self.detail_summary = QLabel("Select an installed app to inspect details or remove cleanly.")
        self.detail_summary.setObjectName("PkgSize")
        self.detail_summary.setWordWrap(True)
        drow.addWidget(self.detail_summary, stretch=1)

        self.open_folder_btn = QPushButton("Open Folder")
        self.open_folder_btn.setObjectName("GhostBtn")
        self.open_folder_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.open_folder_btn.setEnabled(False)
        self.open_folder_btn.clicked.connect(self._open_selected_folder)

        self.uninstall_btn = QPushButton("Uninstall")
        self.uninstall_btn.setObjectName("DangerBtn")
        self.uninstall_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.uninstall_btn.setEnabled(False)
        self.uninstall_btn.clicked.connect(self._uninstall_selected)

        drow.addWidget(self.open_folder_btn)
        drow.addWidget(self.uninstall_btn)
        layout.addWidget(detail_card)

        return page

    def _build_console_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("ConsolePanel")
        panel.setFixedHeight(158)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        hdr = QFrame()
        hdr.setObjectName("ConsoleHeader")
        hdr.setFixedHeight(30)
        hrow = QHBoxLayout(hdr)
        hrow.setContentsMargins(18, 0, 14, 0)

        title = QLabel("CONSOLE")
        title.setObjectName("ConsoleTitle")
        hrow.addWidget(title)
        hrow.addStretch()

        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("ClearBtn")
        clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        clear_btn.clicked.connect(lambda: self.log_console.clear())
        hrow.addWidget(clear_btn)
        layout.addWidget(hdr)

        self.log_console = QTextEdit()
        self.log_console.setObjectName("ConsoleLogs")
        self.log_console.setReadOnly(True)
        self.log_console.document().setDocumentMargin(10)
        layout.addWidget(self.log_console, stretch=1)

        return panel

    # ── Navigation & Status ───────────────────────────────────────────────────

    def _set_nav_index(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self.nav_install_btn.setProperty("active", idx == 0)
        self.nav_installed_btn.setProperty("active", idx == 1)
        for btn in (self.nav_install_btn, self.nav_installed_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _toggle_console(self) -> None:
        visible = not self.console_panel.isVisible()
        self.console_panel.setVisible(visible)
        self.console_toggle_btn.setProperty("active", visible)
        self.console_toggle_btn.style().unpolish(self.console_toggle_btn)
        self.console_toggle_btn.style().polish(self.console_toggle_btn)

    def _set_status(self, text: str, color: str = "#38bdf8") -> None:
        self.status_label.setText(text)
        self.status_dot.set_color(color)

    # ── Structured Minimal Console Logging ────────────────────────────────────

    def _log(self, tag: str, message: str, color: str = "#bdc8d1", tag_color: str = "#8ed5ff") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        safe_tag = html.escape(tag)
        safe_msg = html.escape(message)
        line = (
            f'<div style="line-height:1.45; margin-bottom:2px;">'
            f'<span style="color:#6c7680;">[{ts}]</span>&nbsp;&nbsp;'
            f'<span style="color:{tag_color}; font-weight:500;">{safe_tag}</span>&nbsp;&nbsp;'
            f'<span style="color:{color};">{safe_msg}</span>'
            f"</div>"
        )
        self.log_console.append(line)
        sb = self.log_console.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _append_worker_log(self, text: str) -> None:
        low = text.lower()
        if low.startswith("error:") or "failed" in low:
            self._log("error", text, color="#ffb4ab", tag_color="#ffb4ab")
        elif low.startswith("successfully") or low.startswith("uninstalled"):
            self._log("done", text, color="#e3e2e6", tag_color="#34d399")
        elif low.startswith("$ "):
            self._log("exec", text[2:], color="#9aa4ad", tag_color="#8ed5ff")
        elif low.startswith("linked ") or low.startswith("created "):
            self._log("target", text, color="#e3e2e6", tag_color="#8ed5ff")
        else:
            self._log("kinstall", text)

    # ── File Loading & Inspection ─────────────────────────────────────────────

    def _browse_file(self) -> None:
        start_dir = str(Path.home() / "Downloads") if (Path.home() / "Downloads").exists() else str(Path.home())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select package, archive, AppImage, or installer",
            start_dir,
            "All Supported (*.deb *.tar.gz *.tgz *.tar.xz *.txz *.tar.bz2 *.tbz2 *.tar.zst *.trz *.tar *.zip *.7z *.AppImage *.rpm *.flatpak *.flatpakref *.whl *.sh *.run *.bin);;All Files (*)",
        )
        if file_path:
            self.load_file(file_path)

    def load_file(self, file_path: str) -> None:
        try:
            res = self.installer.inspect(file_path)
        except Exception as exc:
            self._log("error", str(exc), color="#ffb4ab", tag_color="#ffb4ab")
            QMessageBox.critical(self, "Cannot Open File", str(exc))
            return

        pkg = res.package
        self.current_file = str(pkg.path)
        self.current_format = pkg.format_type

        fm = QFontMetrics(self.file_label.font())
        elided = fm.elidedText(pkg.path.name, Qt.TextElideMode.ElideRight, 118)
        self.file_label.setText(elided)
        self.file_label.setToolTip(str(pkg.path))

        badge_text = pkg.subtype.upper() if pkg.subtype else pkg.format_type.upper()
        self.format_badge.setText(badge_text)
        self.format_badge.setVisible(True)
        self.size_label.setText(format_size(pkg.size_bytes))

        self.name_input.setText(pkg.suggested_name)
        self.inspect_btn.setEnabled(True)
        self.install_btn.setEnabled(pkg.format_type != "unknown")
        self._set_nav_index(0)

        self.log_console.clear()
        self._log("kinstall", f"Loaded package: {pkg.path.name} ({format_size(pkg.size_bytes)})", color="#e3e2e6")
        self._log("detect", f"Format: {pkg.format_type} ({pkg.subtype})  ·  App ID: {pkg.suggested_name}")
        for line in res.details[3:]:
            self._log("inspect", line.replace("\n  ", "  ·  "))

        if pkg.format_type == "unknown":
            self._set_status("Unsupported", "#ffb4ab")
            self._log("error", "Unsupported file format.", color="#ffb4ab", tag_color="#ffb4ab")
        else:
            self._set_status("Ready", "#38bdf8")
            self._log("status", "Ready to install.", color="#e3e2e6", tag_color="#34d399")

    def _inspect_current(self) -> None:
        if self.current_file:
            if not self.console_panel.isVisible():
                self._toggle_console()
            self.load_file(self.current_file)

    # ── Install & Uninstall Actions ───────────────────────────────────────────

    def _set_busy(self, busy: bool) -> None:
        self.install_btn.setEnabled((not busy) and bool(self.current_file) and self.current_format != "unknown")
        self.inspect_btn.setEnabled((not busy) and bool(self.current_file))
        self.uninstall_btn.setEnabled((not busy) and self._selected_record() is not None)

    def _start_install(self) -> None:
        if not self.current_file:
            return

        allow_scripts = False
        if self.current_format == "script":
            reply = QMessageBox.warning(
                self,
                "Confirm Script Execution",
                f"You are about to execute an installer script:\n\n{self.current_file}\n\n"
                "Installer scripts run arbitrary commands on your machine. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._log("status", "Script installation cancelled by user.", color="#9aa4ad")
                return
            allow_scripts = True

        opts = InstallOptions(
            name=self.name_input.text().strip() or None,
            system_wide=False,
            create_desktop=self.desktop_cb.isChecked(),
            create_bin_links=self.bin_cb.isChecked(),
            allow_scripts=allow_scripts,
            use_pkexec=True,
        )

        if not self.console_panel.isVisible():
            self._toggle_console()
        self._set_busy(True)
        self._set_status("Installing...", "#f59e0b")
        self._log("install", f"Starting installation of {Path(self.current_file).name}...", color="#e3e2e6")

        worker = InstallWorker(self.installer, self.current_file, opts)
        worker.logLine.connect(self._append_worker_log)
        worker.finishedOk.connect(self._on_install_done)
        worker.finishedErr.connect(self._on_install_error)
        self.worker = worker
        worker.start()

    def _on_install_done(self, record: InstalledRecord) -> None:
        self._set_busy(False)
        self._set_status("Installed", "#34d399")
        self.refresh_installed_table()
        QMessageBox.information(
            self,
            "Installation Complete",
            f"Installed '{record.name}' successfully.\n\n"
            + (f"CLI command(s): {', '.join(Path(s).name for s in record.symlinks)}\n" if record.symlinks else "")
            + ("Desktop menu shortcut created.\n" if record.desktop_files else "")
            + (f"APT package: {record.deb_package}\n" if record.deb_package else ""),
        )

    def _on_install_error(self, err: str) -> None:
        self._set_busy(False)
        self._set_status("Failed", "#ffb4ab")
        self._log("error", err, color="#ffb4ab", tag_color="#ffb4ab")
        QMessageBox.critical(self, "Installation Failed", err)

    # ── Installed Apps Manager ────────────────────────────────────────────────

    def refresh_installed_table(self) -> None:
        self.records = self.installer.registry.list_all()
        self._populate_table(self.records)
        count = len(self.records)
        self.nav_installed_btn.setText(f"Installed · {count}" if count else "Installed")

    def _populate_table(self, records: list[InstalledRecord]) -> None:
        self.table.setRowCount(len(records))
        mono = QFont("Fira Code", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)

        for row_idx, rec in enumerate(records):
            cmds = ", ".join(Path(s).name for s in rec.symlinks) if rec.symlinks else (rec.deb_package or "—")
            loc = rec.install_dir or (f"apt:{rec.deb_package}" if rec.deb_package else "—")

            app_item = QTableWidgetItem(rec.app_id)
            app_item.setData(Qt.ItemDataRole.UserRole, rec.app_id)
            app_item.setForeground(QColor("#e3e2e6"))

            fmt_item = QTableWidgetItem(rec.subtype.upper())
            fmt_item.setFont(mono)
            fmt_item.setForeground(QColor("#8ed5ff"))

            cmd_item = QTableWidgetItem(cmds)
            cmd_item.setFont(mono)
            cmd_item.setForeground(QColor("#bdc8d1"))

            loc_item = QTableWidgetItem(loc)
            loc_item.setFont(mono)
            loc_item.setForeground(QColor("#87929a"))

            date_item = QTableWidgetItem(rec.installed_at[:10])
            date_item.setFont(mono)
            date_item.setForeground(QColor("#87929a"))

            for col, item in enumerate((app_item, fmt_item, cmd_item, loc_item, date_item)):
                self.table.setItem(row_idx, col, item)

        self._on_row_selected()

    def _filter_table(self, query: str) -> None:
        q = query.strip().lower()
        if not q:
            self._populate_table(self.records)
            return
        filtered = [
            r
            for r in self.records
            if q in r.app_id.lower()
            or q in r.name.lower()
            or q in r.format_type.lower()
            or q in r.subtype.lower()
            or any(q in s.lower() for s in r.symlinks)
            or (r.deb_package and q in r.deb_package.lower())
        ]
        self._populate_table(filtered)

    def _selected_record(self) -> Optional[InstalledRecord]:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if not item:
            return None
        app_id = item.data(Qt.ItemDataRole.UserRole)
        return self.installer.registry.get(app_id)

    def _on_row_selected(self) -> None:
        rec = self._selected_record()
        if not rec:
            self.detail_summary.setText("Select an installed app to inspect details or remove cleanly.")
            self.uninstall_btn.setEnabled(False)
            self.open_folder_btn.setEnabled(False)
            return

        parts = [f"{rec.app_id} ({rec.format_type}/{rec.subtype})"]
        if rec.symlinks:
            parts.append("CLI: " + ", ".join(Path(s).name for s in rec.symlinks))
        if rec.desktop_files:
            parts.append("Desktop launcher: yes")
        if rec.deb_package:
            parts.append(f"APT: {rec.deb_package}")
        if rec.install_dir:
            parts.append(rec.install_dir)
        self.detail_summary.setText("  ·  ".join(parts))

        self.uninstall_btn.setEnabled(True)
        self.open_folder_btn.setEnabled(bool(rec.install_dir and Path(rec.install_dir).exists()))

    def _open_selected_folder(self) -> None:
        rec = self._selected_record()
        if rec and rec.install_dir and Path(rec.install_dir).exists():
            subprocess.Popen(["xdg-open", rec.install_dir], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _uninstall_selected(self) -> None:
        rec = self._selected_record()
        if not rec:
            return
        reply = QMessageBox.question(
            self,
            "Confirm Uninstall",
            f"Remove '{rec.name}' ({rec.app_id})?\n\n"
            "This deletes its managed files, CLI symlinks, desktop menu entry, and APT/Flatpak package if applicable.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if not self.console_panel.isVisible():
            self._toggle_console()
        self._set_busy(True)
        self._set_status("Removing...", "#f59e0b")
        self._log("remove", f"Uninstalling {rec.app_id}...", color="#e3e2e6")

        worker = UninstallWorker(self.installer, rec.app_id)
        worker.logLine.connect(self._append_worker_log)
        worker.finishedOk.connect(self._on_uninstall_done)
        worker.finishedErr.connect(self._on_uninstall_error)
        self.worker = worker
        worker.start()

    def _on_uninstall_done(self, rec: InstalledRecord) -> None:
        self._set_busy(False)
        self._set_status("Ready", "#38bdf8")
        self.refresh_installed_table()
        QMessageBox.information(self, "Uninstalled", f"Successfully removed '{rec.name}'.")

    def _on_uninstall_error(self, err: str) -> None:
        self._set_busy(False)
        self._set_status("Error", "#ffb4ab")
        self._log("error", err, color="#ffb4ab", tag_color="#ffb4ab")
        QMessageBox.critical(self, "Uninstall Failed", err)


def launch_gui(initial_file: Optional[str] = None) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("kinstall")
    app.setStyleSheet(OBSIDIAN_QSS)
    win = MainWindow(initial_file=initial_file)
    win.show()
    return app.exec()


if __name__ == "__main__":
    arg_file = sys.argv[1] if len(sys.argv) > 1 else None
    raise SystemExit(launch_gui(initial_file=arg_file))
