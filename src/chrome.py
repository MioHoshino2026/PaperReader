"""Scalable window controls and a draggable title bar."""
import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QPushButton, QHBoxLayout, QLabel


class CaptionButton(QPushButton):
    def __init__(self, kind, title, action):
        super().__init__()
        self.kind = kind
        self.setFixedSize(46, 40)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setStyleSheet('QPushButton { border: none; border-radius: 0; padding: 0; background: transparent; }')
        self.clicked.connect(action)

    def paintEvent(self, event):
        painter = QPainter(self)
        hover = self.underMouse()
        background = '#c42b1c' if self.kind == 'close' else '#dce3eb'
        if hover or self.isDown():
            painter.fillRect(self.rect(), QColor(background))
        painter.setPen(QPen(QColor('white' if hover and self.kind == 'close' else '#243448'), 1.2))
        x, y = self.width() // 2 - 5, self.height() // 2 - 5
        if self.kind == 'minimize':
            painter.drawLine(x, y + 5, x + 10, y + 5)
        elif self.kind == 'close':
            painter.drawLine(x, y, x + 10, y + 10)
            painter.drawLine(x + 10, y, x, y + 10)
        elif self.window().isMaximized() or self.window().isFullScreen():
            painter.drawLine(x + 3, y, x + 10, y)
            painter.drawLine(x + 10, y, x + 10, y + 7)
            painter.drawLine(x + 8, y + 7, x + 10, y + 7)
            painter.drawRect(x, y + 3, 7, 7)
        else:
            painter.drawRect(x, y, 10, 10)
        if self.hasFocus():
            painter.drawRect(self.rect().adjusted(3, 3, -4, -4))


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setFixedHeight(40)
        self.setObjectName('windowTitleBar')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet('QWidget#windowTitleBar { background: #edf2f7; }')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 0, 0)
        layout.setSpacing(0)
        title = QLabel(window.windowTitle())
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title)
        layout.addStretch()
        self.minimize = CaptionButton('minimize', '最小化', window.showMinimized)
        self.maximize = CaptionButton('maximize', '最大化', self.toggle_maximize)
        self.close_button = CaptionButton('close', '关闭', window.close)
        for control in (self.minimize, self.maximize, self.close_button):
            layout.addWidget(control)

    def toggle_maximize(self):
        window = self.window()
        if window.isMaximized() or window.isFullScreen():
            window.showNormal()
        else:
            window.showMaximized()

    def update_state(self):
        title = '还原' if self.window().isMaximized() or self.window().isFullScreen() else '最大化'
        self.maximize.setToolTip(title)
        self.maximize.setAccessibleName(title)
        self.maximize.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.window().isFullScreen():
            self.window().windowHandle().startSystemMove()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximize()
            event.accept()


def resize_hit_test(window, message):
    """Keep native edge resizing for a Windows window without native chrome."""
    if sys.platform != 'win32' or window.isMaximized() or window.isFullScreen():
        return None
    from ctypes import wintypes
    msg = wintypes.MSG.from_address(int(message))
    if msg.message != 0x0084:  # WM_NCHITTEST
        return None
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(window.winId())), ctypes.byref(rect))
    x = ctypes.c_short(msg.lParam & 0xffff).value
    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
    border = round(5 * window.devicePixelRatioF())
    left, right = x < rect.left + border, x >= rect.right - border
    top, bottom = y < rect.top + border, y >= rect.bottom - border
    if top:
        return 13 if left else 14 if right else 12
    if bottom:
        return 16 if left else 17 if right else 15
    if left or right:
        return 10 if left else 11
    return None
