# -*- coding: utf-8 -*-
"""SYSTEM CONTROL 纯 Qt 客户端 · 原生视觉组件库

用 QPainter 自绘补齐 Web 版里由 CSS/SVG/Canvas 完成的视觉表达：
切角发光卡片、六边形品牌、图标导航、环形仪表、迷你曲线、多系列图表、
风扇曲线、旋转风扇、进程条、活动柱图、Toast 提示、主题强调色。
零 HTML、零 CSS 文件、零 QWebEngineView。
"""
import math

from PySide6.QtCore import (Qt, QTimer, QPointF, QRectF, QPropertyAnimation,
                            QEasingCurve, Property)
from PySide6.QtGui import (QColor, QPainter, QPen, QBrush, QFont,
                           QLinearGradient, QRadialGradient, QPainterPath,
                           QPolygonF)
from PySide6.QtWidgets import (QWidget, QFrame, QPushButton, QLabel,
                               QVBoxLayout, QHBoxLayout, QGraphicsOpacityEffect)

import native_brand as brandmod

ACCENTS = [
    ('#ff3b30', '烈焰红'), ('#21d4fd', '冰晶蓝'), ('#b16cff', '幻影紫'),
    ('#35e08a', '幽影绿'), ('#ffb020', '琥珀金'),
]
BG = '#08090c'
PANEL = '#101218'
PANEL2 = '#151821'
LINE = '#272b36'
TEXT = '#e9ecf4'
MUTED = '#8992a6'
FONT_UI = '"Bahnschrift", "Microsoft YaHei UI", "Segoe UI", sans-serif'
FONT_MONO = '"Consolas", "Cascadia Mono", monospace'
FONT_FAMILY = 'Microsoft YaHei UI'      # QFont 只接受单一字体名
FONT_MONO_FAMILY = 'Consolas'


def rgb(hex_color):
    c = QColor(hex_color)
    return c.red(), c.green(), c.blue()


def alpha(hex_color, a):
    r, g, b = rgb(hex_color)
    return QColor(r, g, b, a)


# ---------------------------------------------------------------------------
# 样式表（主题色可动态切换）
# ---------------------------------------------------------------------------
QSS_TEMPLATE = """
* { font-family: __FONT__; color: __TEXT__; }
QWidget#root { background: transparent; border: 1px solid #272b36; }
QWidget#titlebar { background: rgba(10,12,17,.94); border-bottom: 1px solid #272b36; }
QLabel#brandText { color: #08090c; font-weight: 800; }
QLabel#appname { color: #e9ecf4; font-size: 13px; font-weight: 700; letter-spacing: 2px; }
QLabel#crumb { color: #8992a6; font-size: 11px; letter-spacing: 2px; }
QLabel#crumbB { color: #e9ecf4; font-weight: 700; }
QLabel#pageTitle { font-size: 19px; font-weight: 800; color: #eef1f7; letter-spacing: 1px; }
QLabel#pageSub { color: #7b8499; font-size: 11px; letter-spacing: 1px; }
QLabel#clock { font-family: __MONO__; font-size: 14px; color: #c9d0df; letter-spacing: 1px; }
QLabel#hostchip { font-family: __MONO__; font-size: 11px; color: #7b8499;
                  border-left: 1px solid #272b36; padding-left: 12px; }
QLabel#status { color: #8992a6; font-size: 11px; border: 1px solid #272b36;
                border-radius: 11px; padding: 3px 11px; background: #0c0e13; }
QLabel#status[state="on"] { color: #35e08a; border-color: rgba(53,224,138,.45);
                background: rgba(53,224,138,.06); }
QLabel#status[state="off"] { color: #ffb020; border-color: rgba(255,176,32,.35); }
QPushButton#winbtn { background: transparent; border: none; color: #8992a6;
                     font-size: 14px; min-width: 34px; max-width: 34px;
                     min-height: 30px; max-height: 30px; border-radius: 5px; }
QPushButton#winbtn:hover { background: rgba(255,255,255,.07); color: #e9ecf4; }
QPushButton#winbtn[role="close"]:hover { background: __ACCENT__; color: #fff; }
QWidget#nav { background: transparent; border-right: 1px solid #1e222c; }
QPushButton#navbtn[active="true"] { background: rgba(__ACCENT_RGB__,.10);
                border-left: 3px solid __ACCENT__; color: #fff; font-weight: 700; }
QWidget#pageBody { background: transparent; }
QFrame#card { background: transparent; border: none; }
QLabel#cardTitle { font-size: 12px; font-weight: 700; color: #dbe2f0;
                   letter-spacing: 1px; border-left: 2px solid __ACCENT__;
                   padding-left: 8px; }
QLabel#dim { color: #8992a6; font-size: 11px; }
QLabel#hint { color: #6f788c; font-size: 11px; }
QLabel#metricName { color: #8992a6; font-size: 11px; }
QLabel#metricVal { color: #f2f5fb; font-size: 21px; font-weight: 800;
                   font-family: __MONO__; }
QLabel#metricUnit { color: #6f788c; font-size: 10px; }
QFrame#metric { background: #0e1117; border: 1px solid #212632; border-radius: 8px; }
QFrame#metric[warn="true"] { border-color: rgba(255,59,48,.55); }
QFrame#metric[crit="true"] { border-color: __ACCENT__; background: #1a0f12; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 __ACCENT__, stop:1 __ACCENT_HI__);
                      color: #fff; border: none; border-radius: 6px;
                      padding: 8px 18px; font-weight: 700; font-size: 12px; }
QPushButton#primary:hover { background: __ACCENT_HI__; }
QPushButton#primary:pressed { background: __ACCENT__; }
QPushButton#primary:disabled { background: #232936; color: #7b8499; }
QPushButton#ghost { background: #1a1e28; color: #dfe4ee; border: 1px solid #2b3040;
                    border-radius: 6px; padding: 7px 15px; font-size: 12px; }
QPushButton#ghost:hover { background: #232936; border-color: #3a4152; }
QPushButton#ghost[active="true"] { background: __ACCENT__; color: #fff;
                    border-color: __ACCENT_HI__; font-weight: 700; }
QPushButton#preset { background: #151922; border: 1px solid #262b37; border-radius: 8px;
                     padding: 10px; text-align: left; font-size: 12px; }
QPushButton#preset:hover { border-color: __ACCENT__; }
QPushButton#preset[active="true"] { border-color: __ACCENT__;
                     border-left: 3px solid __ACCENT__; background: #1d1820; }
QPushButton#colorBtn { border: 1px solid #2b3040; border-radius: 5px; min-height: 26px; }
/* 关于页捐赠收款码：白底让二维码保持最高对比度 */
QPushButton#donateBtn { background: #ffffff; border: 1px solid #2b3040;
                        border-radius: 8px; padding: 0; }
QPushButton#donateBtn:hover { border-color: __ACCENT__; }
QPushButton#donateBtn:disabled { background: #141821; color: #7b8499; }
QLabel#updNew { color: #21d4fd; font-size: 11px; font-weight: 700; }
QLabel#updIdle { color: #6f788c; font-size: 11px; }
QPushButton#chip { background: rgba(255,255,255,.035); color: #aab3c5;
                   border: 1px solid #2b3040; border-radius: 5px;
                   padding: 4px 10px; font-size: 11px; }
QPushButton#chip[active="true"] { background: __ACCENT__; color: #fff;
                   border-color: __ACCENT_HI__; font-weight: 700; }
QPushButton#chip:hover { border-color: __ACCENT__; color: #e9ecf4; }
QPushButton#sceneCard { background: #141821; border: 1px solid #262b37;
                        border-radius: 9px; padding: 12px; text-align: left; font-size: 12px; }
QPushButton#sceneCard:hover { border-color: __ACCENT__; }
QPushButton#sceneCard[active="true"] { border-color: __ACCENT__;
                        border-left: 3px solid __ACCENT__; background: #1d1820; }
QSlider::groove:horizontal { height: 5px; background: #262b37; border-radius: 3px; }
QSlider::sub-page:horizontal { background: __ACCENT__; border-radius: 3px; }
QSlider::handle:horizontal { width: 13px; margin: -5px 0; border-radius: 7px;
                             background: #e9ecf4; border: 1px solid __ACCENT__; }
QCheckBox { font-size: 12px; spacing: 7px; }
QCheckBox::indicator { width: 15px; height: 15px; border-radius: 4px;
                       border: 1px solid #3a4152; background: #0e1117; }
QCheckBox::indicator:checked { background: __ACCENT__; border-color: __ACCENT__; }
QComboBox, QSpinBox, QLineEdit { background: #12161e; border: 1px solid #2b3040;
                                 border-radius: 6px; padding: 5px 9px;
                                 font-size: 12px; min-height: 20px; }
QComboBox:hover, QSpinBox:hover, QLineEdit:hover { border-color: #3a4152; }
QComboBox:focus, QSpinBox:focus, QLineEdit:focus { border-color: __ACCENT__; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: #12161e; border: 1px solid #2b3040;
                              selection-background-color: __ACCENT__; }
QTableWidget { background: #0e1117; border: 1px solid #212632; border-radius: 8px;
               gridline-color: #1e222c; font-size: 11px; }
QHeaderView::section { background: #161a22; color: #8992a6; border: none;
                       padding: 6px 8px; font-size: 11px; }
QListWidget { background: #0e1117; border: 1px solid #212632; border-radius: 8px;
              font-size: 11px; }
QListWidget::item { padding: 4px 6px; border-bottom: 1px solid #1a1e28; }
QListWidget::item:hover { background: rgba(255,255,255,.045); }
QTableWidget::item:hover { background: rgba(__ACCENT_RGB__,.10); }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: rgba(255,255,255,.12); border-radius: 3px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: __ACCENT__; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSizeGrip { background: transparent; }
QMenu { background: #12161e; border: 1px solid #2b3040; border-radius: 6px; padding: 5px; }
QMenu::item { padding: 7px 22px; border-radius: 4px; font-size: 12px; }
QMenu::item:selected { background: __ACCENT__; color: #fff; }
/* ---- 通用按钮兜底：没有 objectName 的按钮不再回落到系统浅灰外观 ---- */
QPushButton { background: #1a1e28; color: #dfe4ee; border: 1px solid #2b3040;
              border-radius: 6px; padding: 6px 14px; font-size: 12px; min-height: 16px; }
QPushButton:hover { background: #232936; border-color: #3a4152; }
QPushButton:pressed { background: #151922; }
QPushButton:disabled { background: #161a22; color: #6f788c; border-color: #232936; }
QPushButton:default { border-color: __ACCENT__; }
/* ---- 左侧导航按钮是自绘控件（图标 + 文字）：必须显式锁死尺寸，
       否则会被上面的通用按钮兜底按 padding/min-height 重新算出 30px 高，
       图标下方的中文文字直接被裁到控件外，看起来就是"功能栏没字" ---- */
QPushButton#navbtn { background: transparent; border: none; padding: 0;
                     min-width: 90px; max-width: 90px;
                     min-height: 60px; max-height: 60px; }
QPushButton#navbtn:hover { background: #161a22; }
QPushButton#navbtn[active="true"] { background: rgba(__ACCENT_RGB__,.10); }
/* ---- 独立顶层窗口（弹窗 / 消息框 / 文件框）也要跟主题一致 ---- */
QDialog, QMessageBox, QFileDialog, QInputDialog { background: #0d1016; color: #e9ecf4; }
QMessageBox { background: #0d1016; }
QMessageBox QLabel { color: #dfe4ee; font-size: 12px; }
QMessageBox QLabel#qt_msgbox_label { color: #dfe4ee; }
QMessageBox QLabel#qt_msgbox_informativelabel { color: #9aa3b5; font-size: 11px; }
QMessageBox QPushButton { min-width: 78px; }
QDialog QPlainTextEdit, QDialog QTextEdit { background: #0b0e14; border: 1px solid #212632;
              border-radius: 6px; color: #dfe4ee; font-size: 11px; }
QToolTip { background: #12161e; color: #e9ecf4; border: 1px solid #2b3040; padding: 4px 7px; }
"""


def qss(accent='#ff3b30'):
    r, g, b = rgb(accent)
    hi = QColor(accent).lighter(118).name()
    return (QSS_TEMPLATE
            .replace('__ACCENT__', accent)
            .replace('__ACCENT_HI__', hi)
            .replace('__ACCENT_RGB__', '%d,%d,%d' % (r, g, b))
            .replace('__TEXT__', TEXT)
            .replace('__FONT__', FONT_UI)
            .replace('__MONO__', FONT_MONO))


def apply_dark_titlebar(widget, dark=True):
    """把 Windows 原生标题栏切成深色。

    Qt 不会跟随自绘深色主题去改标题栏，弹窗默认是白条 + 系统边框，
    跟深色内容拼在一起就是“色对不上”，这里用 DWM 属性强制深色。
    """
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = int(widget.winId())
        if not hwnd:
            return False
        val = ctypes.c_int(1 if dark else 0)
        dwm = ctypes.windll.dwmapi
        for attr in (20, 19):          # 20: Win10 1809+ / 19: 早期预览版编号
            try:
                hr = dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr,
                                               ctypes.byref(val), ctypes.sizeof(val))
                if hr == 0:
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def style_top_level(widget, accent='#ff3b30', qss_text=None):
    """给弹窗类独立顶层窗口补齐主题：深色调色板 + 深色标题栏 (+ 可选样式表)。

    主窗口的 QSS 不会传播到 QDialog / QMessageBox 这类顶层窗口，
    只设样式表仍会露出系统默认浅色调色板（图标区、滚动条、原生控件），
    所以这里连 QPalette 一起换掉。
    """
    try:
        from PySide6.QtGui import QPalette
        pal = QPalette(widget.palette())
        for role, color in ((QPalette.ColorRole.Window, '#0d1016'),
                            (QPalette.ColorRole.WindowText, TEXT),
                            (QPalette.ColorRole.Base, '#0e1117'),
                            (QPalette.ColorRole.AlternateBase, '#12161e'),
                            (QPalette.ColorRole.Text, TEXT),
                            (QPalette.ColorRole.Button, '#1a1e28'),
                            (QPalette.ColorRole.ButtonText, TEXT),
                            (QPalette.ColorRole.ToolTipBase, '#12161e'),
                            (QPalette.ColorRole.ToolTipText, TEXT),
                            (QPalette.ColorRole.Highlight, accent),
                            (QPalette.ColorRole.HighlightedText, '#ffffff')):
            try:
                pal.setColor(role, QColor(color))
            except Exception:
                pass
        widget.setPalette(pal)
    except Exception:
        pass
    if qss_text:
        try:
            widget.setStyleSheet(qss_text)
        except Exception:
            pass
    apply_dark_titlebar(widget)
    localize_buttons(widget)      # Yes/No/OK → 是/否/确定
    return widget


_CN_BUTTON = {
    'Yes': '是', 'No': '否', 'Ok': '确定', 'Cancel': '取消',
    'Close': '关闭', 'Save': '保存', 'SaveAll': '全部保存',
    'Discard': '不保存', 'Apply': '应用', 'Reset': '重置',
    'RestoreDefaults': '恢复默认', 'Retry': '重试', 'Ignore': '忽略',
    'Abort': '中止', 'Open': '打开', 'Help': '帮助',
    'YesToAll': '全部是', 'NoToAll': '全部否',
    # Qt 内置取色 / 文件对话框在没装翻译时露出来的英文文案
    'OK': '确定',
    'Pick Screen Color': '拾取屏幕颜色',
    'Add to Custom Colors': '添加到自定义颜色',
    'Custom Colors': '自定义颜色',
    'Basic colors': '基本颜色',
    'Hue': '色相', 'Sat': '饱和', 'Val': '明度',
    'Red': '红', 'Green': '绿', 'Blue': '蓝', 'Alpha': '透明度',
}


def localize_buttons(widget):
    """把对话框里的英文标准按钮改成中文。

    主窗口没有加载 Qt 中文翻译包（qtbase_zh_CN.qm），QMessageBox 的标准
    按钮会直接显示 Yes / No / OK。这里按标准按钮枚举手工覆盖文案，
    不依赖打包时是否带上了翻译文件，换机器也不会退回英文。
    """
    try:
        from PySide6.QtWidgets import QMessageBox, QDialogButtonBox
        if isinstance(widget, QMessageBox):
            for b in widget.buttons():
                std = widget.standardButton(b)
                cn = _CN_BUTTON.get(getattr(std, 'name', ''))
                if cn:
                    b.setText(cn)
            return widget
        for box in widget.findChildren(QDialogButtonBox):
            for b in box.buttons():
                std = box.standardButton(b)
                cn = _CN_BUTTON.get(getattr(std, 'name', ''))
                if cn:
                    b.setText(cn)
    except Exception:
        pass
    return widget


def localize_deep(widget):
    """把对话框里所有英文按钮 / 内置文案换成中文（含 QColorDialog 内部按钮）。

    没有加载 Qt 中文翻译包时，QColorDialog 会露出
    Pick Screen Color / Add to Custom Colors / OK / Cancel，
    QMessageBox 会露出 Yes / No。这里逐个子控件兜底改名。
    """
    try:
        from PySide6.QtWidgets import QPushButton, QLabel
        localize_buttons(widget)
        for b in widget.findChildren(QPushButton):
            cn = _CN_BUTTON.get((b.text() or '').replace('&', '').strip())
            if cn:
                b.setText(cn)
        for lab in widget.findChildren(QLabel):
            cn = _CN_BUTTON.get((lab.text() or '').replace('&', '').strip())
            if cn:
                lab.setText(cn)
    except Exception:
        pass
    return widget


def chip(text, active=False):
    b = QPushButton(text)
    b.setObjectName('chip')
    b.setProperty('active', 'true' if active else 'false')
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def tag(text):
    l = QLabel(text)
    l.setObjectName('chip')
    l.setStyleSheet('background: rgba(255,255,255,.03); color: #8992a6;'
                    'border: 1px solid #2b3040; border-radius: 4px;'
                    'padding: 2px 7px; font-size: 10px;')
    return l


# ---------------------------------------------------------------------------
# 背景 / 卡片 / 品牌 / 导航
# ---------------------------------------------------------------------------
class Backdrop(QWidget):
    """Web 版 body 的渐变光晕 + 斜纹，用 QPainter 原生实现。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.setObjectName('root')
        self.accent = accent

    def set_accent(self, c):
        self.accent = c
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor('#0a0c10'))
        # 右上强调色光晕
        g = QRadialGradient(QPointF(w * 0.80, -h * 0.08), max(w, h) * 0.78)
        g.setColorAt(0, alpha(self.accent, 26))
        g.setColorAt(0.55, alpha(self.accent, 8))
        g.setColorAt(1, alpha(self.accent, 0))
        p.fillRect(0, 0, w, h, g)
        # 左下冷色光晕
        g2 = QRadialGradient(QPointF(w * 0.03, h * 1.06), max(w, h) * 0.72)
        g2.setColorAt(0, QColor(70, 110, 255, 20))
        g2.setColorAt(1, QColor(70, 110, 255, 0))
        p.fillRect(0, 0, w, h, g2)
        # 斜纹
        p.setPen(QPen(QColor(255, 255, 255, 4), 1))
        for x in range(-h, w + h, 12):
            p.drawLine(x, 0, x + h, h)
        p.end()


class GlowCard(QFrame):
    """Web 版 .card：切角 + 渐变填充 + 左上角发光边条。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.setObjectName('card')
        self.accent = accent
        self._cut = 14

    def set_accent(self, c):
        self.accent = c
        self.update()

    def _path(self):
        w, h, c = self.width(), self.height(), self._cut
        poly = QPolygonF([
            QPointF(0, 0), QPointF(w - c, 0), QPointF(w, c), QPointF(w, h),
            QPointF(c, h), QPointF(0, h - c), QPointF(0, 0)])
        path = QPainterPath()
        path.addPolygon(poly)
        return path

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        path = self._path()
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0, QColor(PANEL2))
        grad.setColorAt(1, QColor(PANEL))
        p.fillPath(path, QBrush(grad))
        p.setPen(QPen(QColor(LINE), 1))
        p.drawPath(path)
        # 内侧细描边，卡片层次更立体
        p.setPen(QPen(alpha(self.accent, 26), 1))
        p.drawPath(path)
        # 顶部装饰线 + 右下角微光 + 切角标记
        p.save()
        p.setClipPath(path)
        rg = QRadialGradient(QPointF(w, h), max(w, h) * 0.55)
        rg.setColorAt(0, alpha(self.accent, 16))
        rg.setColorAt(1, alpha(self.accent, 0))
        p.fillRect(QRectF(0, 0, w, h), QBrush(rg))
        glow = QLinearGradient(0, 0, 150, 0)
        glow.setColorAt(0, alpha(self.accent, 70))
        glow.setColorAt(1, alpha(self.accent, 0))
        p.fillRect(QRectF(0, 0, 150, 10), QBrush(glow))
        p.fillRect(QRectF(0, 0, 62, 2), QBrush(QColor(self.accent)))
        p.setPen(QPen(alpha(self.accent, 150), 1.4))
        p.drawLine(QPointF(w - 15, 2), QPointF(w - 2, 15))
        p.restore()
        p.end()


def draw_icon(p, idx, x, y, size, color):
    """在 24x24 坐标系里画 stroke 风格导航图标（对应 Web 版 SVG）。"""
    p.save()
    p.translate(x, y)
    s = size / 24.0
    p.scale(s, s)
    pen = QPen(QColor(color))
    pen.setWidthF(1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if idx == 0:                       # 总览：四方格
        for cx, cy in ((3, 3), (14, 3), (3, 14), (14, 14)):
            p.drawRoundedRect(cx, cy, 7, 7, 1, 1)
    elif idx == 1:                     # 硬件：芯片
        p.drawRoundedRect(6, 6, 12, 12, 1, 1)
        for i in (9, 12, 15):
            p.drawLine(i, 2, i, 6)
            p.drawLine(i, 18, i, 22)
            p.drawLine(2, i, 6, i)
            p.drawLine(18, i, 22, i)
    elif idx == 2:                     # 散热：风扇
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawEllipse(QPointF(12, 12), 2.2, 2.2)
        for a in range(0, 360, 45):
            r = math.radians(a)
            p.drawLine(12 + math.cos(r) * 3, 12 + math.sin(r) * 3,
                       12 + math.cos(r) * 9, 12 + math.sin(r) * 9)
    elif idx == 3:                     # 灯效：星芒
        poly = QPolygonF([QPointF(12, 2), QPointF(14.2, 9.2), QPointF(21, 11),
                          QPointF(14.2, 12.8), QPointF(12, 20), QPointF(9.8, 12.8),
                          QPointF(3, 11), QPointF(9.8, 9.2)])
        path = QPainterPath(); path.addPolygon(poly); path.closeSubpath()
        p.drawPath(path)
        p.drawLine(19, 18, 21.5, 20.5)
    elif idx == 4:                     # 动态特效：波形
        pts = [QPointF(2, 12), QPointF(5, 6), QPointF(8, 18), QPointF(11, 8),
               QPointF(14, 16), QPointF(17, 10), QPointF(22, 12)]
        path = QPainterPath(); path.addPolygon(QPolygonF(pts))
        p.drawPath(path)
    elif idx == 5:                     # 场景：网格 + 加号
        for cx, cy in ((3, 3), (14, 3), (3, 14)):
            p.drawRoundedRect(cx, cy, 7, 7, 1, 1)
        p.drawRoundedRect(14, 14, 7, 7, 1, 1)
        p.drawLine(17.5, 16, 17.5, 19)
        p.drawLine(16, 17.5, 19, 17.5)
    elif idx == 6:                     # 外设：键盘
        p.drawRoundedRect(2, 5, 20, 13, 2, 2)
        for r in (9, 12):
            for c in (6, 10, 14, 18):
                p.drawPoint(c, r)
        p.drawLine(8, 15, 16, 15)
    elif idx == 7:                     # 历史：时钟
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawLine(12, 7, 12, 12)
        p.drawLine(12, 12, 16, 14)
        p.drawLine(3, 4, 3, 8)
        p.drawLine(3, 4, 7, 4)
    elif idx == 8:                     # 系统：服务器
        for y in (5, 10, 15):
            p.drawRoundedRect(3, y, 18, 3.4, 1, 1)
        p.drawLine(12, 18.4, 12, 21)
        p.drawLine(8, 21, 16, 21)
    else:                              # 设置：齿轮
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        for a in range(0, 360, 45):
            r = math.radians(a)
            p.drawLine(12 + math.cos(r) * 8.5, 12 + math.sin(r) * 8.5,
                       12 + math.cos(r) * 11, 12 + math.sin(r) * 11)
    p.restore()


class NavButton(QPushButton):
    """Web 版 .nav-item：图标 + 文字，激活时左侧发光竖条与横向渐变。"""

    def __init__(self, idx, text, accent='#ff3b30', parent=None):
        super().__init__(text, parent)
        self.setObjectName('navbtn')
        self.idx = idx
        self.accent = accent
        self._active = False
        self.setFixedHeight(60)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_accent(self, c):
        self.accent = c
        self.update()

    def set_active(self, on):
        self._active = bool(on)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        if self._active:
            grad = QLinearGradient(0, 0, w, 0)
            grad.setColorAt(0, alpha(self.accent, 46))
            grad.setColorAt(1, alpha(self.accent, 0))
            p.fillRect(0, 6, w, h - 12, QBrush(grad))
            # 左侧竖条 + 光晕
            for i, a in enumerate((30, 14, 5)):
                p.fillRect(QRectF(0, 8 + i, 3 + i * 2, h - 16 - i * 2),
                           alpha(self.accent, a))
            p.fillRect(QRectF(0, 8, 3, h - 16), QColor(self.accent))
        elif self.underMouse():
            p.fillRect(0, 6, w, h - 12, QColor(255, 255, 255, 8))
        col = QColor(self.accent if self._active else MUTED)
        draw_icon(p, self.idx, (w - 23) / 2, 9, 23, col)
        p.setPen(QPen(col))
        f = QFont(FONT_FAMILY); f.setPixelSize(11); f.setBold(self._active)
        p.setFont(f)
        p.drawText(QRectF(0, 35, w, 20), Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class HexBrand(QWidget):
    """侧边栏 X99 电竞风徽标（与窗口 / 托盘 / 安装包图标同源）。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.setFixedSize(54, 54)

    def set_accent(self, c):
        self.accent = c
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        # 显式铺深色底：避免离屏 grab / 部分主题下透明区出现浅色残影
        p.fillRect(self.rect(), QColor('#0d1118'))
        s = min(self.width(), self.height())
        brandmod.draw_brand(p, s, self.accent, compact=False)
        p.end()


# ---------------------------------------------------------------------------
# 图表 / 仪表
# ---------------------------------------------------------------------------
class Gauge(QWidget):
    """环形仪表：数字滚动动画 + 发光端点。"""

    def __init__(self, label='', color='#ff3b30', parent=None):
        super().__init__(parent)
        self.label = label
        self.color = QColor(color)
        self._target = 0.0
        self._shown = 0.0
        self.setMinimumHeight(100)
        self._t = QTimer(self)
        self._t.timeout.connect(self._step)
        self._t.start(35)

    def set_value(self, v):
        try:
            self._target = max(0.0, min(100.0, float(v)))
        except Exception:
            pass

    def _step(self):
        if abs(self._target - self._shown) > 0.15:
            self._shown += (self._target - self._shown) * 0.22
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = min(w, h) / 2 - 16
        cx, cy = w / 2, h / 2 - 4
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        pen = QPen(QColor('#20242f')); pen.setWidthF(9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, -360 * 16)
        if self._shown > 0.2:
            pen = QPen(self.color); pen.setWidthF(9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, -int(self._shown / 100 * 360 * 16))
            ang = math.radians(90 - self._shown / 100 * 360)
            ex, ey = cx + math.cos(ang) * r, cy - math.sin(ang) * r
            for k, a in ((13, 28), (9, 55), (5, 120)):
                p.setBrush(alpha(self.color.name(), a))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(ex, ey), k, k)
            p.setBrush(self.color)
            p.drawEllipse(QPointF(ex, ey), 3.6, 3.6)
        p.setPen(QPen(QColor(TEXT)))
        f = QFont(FONT_MONO_FAMILY); f.setPixelSize(30); f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(cx - r, cy - 24, r * 2, 40),
                   Qt.AlignmentFlag.AlignCenter, '%d' % round(self._shown))
        p.setPen(QPen(QColor(MUTED)))
        f2 = QFont(FONT_FAMILY); f2.setPixelSize(10)
        p.setFont(f2)
        p.drawText(QRectF(0, h - 18, w, 16), Qt.AlignmentFlag.AlignCenter, self.label)
        p.end()


class Sparkline(QWidget):
    """迷你折线 + 渐变填充。"""

    def __init__(self, color='#ff3b30', parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.data = []
        self.setFixedHeight(38)

    def set_data(self, data):
        self.data = [float(x) for x in (data or []) if isinstance(x, (int, float))][-60:]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        d = self.data
        if len(d) < 2:
            p.setPen(QPen(QColor('#20242f')))
            p.drawLine(0, h - 2, w, h - 2)
            p.end()
            return
        lo, hi = min(d), max(d)
        rng = (hi - lo) or 1
        pts = [QPointF(i / (len(d) - 1) * w, h - 4 - (v - lo) / rng * (h - 10))
               for i, v in enumerate(d)]
        path = QPainterPath(); path.addPolygon(QPolygonF(pts))
        fill = QPainterPath(path)
        fill.lineTo(w, h); fill.lineTo(0, h); fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, alpha(self.color.name(), 70))
        g.setColorAt(1, alpha(self.color.name(), 0))
        p.fillPath(fill, QBrush(g))
        p.setPen(QPen(self.color, 1.8))
        p.drawPath(path)
        p.end()


class MultiChart(QWidget):
    """多系列折线：网格、图例、发光曲线。series = {名称: (颜色, [数值])}"""

    def __init__(self, parent=None, y_min=0, y_max=100, unit='%'):
        super().__init__(parent)
        self.series = {}
        self.y_min, self.y_max, self.unit = y_min, y_max, unit
        self.setMinimumHeight(112)

    def set_series(self, series):
        self.series = series or {}
        self.update()

    def set_range(self, lo, hi):
        self.y_min, self.y_max = lo, hi
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        left, top, bottom = 38, 12, 24
        cw, ch = w - left - 12, h - top - bottom
        p.setPen(QPen(QColor('#1b2029')))
        for i in range(5):
            y = top + ch * i / 4
            p.drawLine(left, y, left + cw, y)
            p.setPen(QPen(QColor('#5a6275')))
            f = QFont(FONT_MONO_FAMILY); f.setPixelSize(9); p.setFont(f)
            val = self.y_max - (self.y_max - self.y_min) * i / 4
            p.drawText(QRectF(0, y - 8, left - 5, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       '%g' % val)
            p.setPen(QPen(QColor('#1b2029')))
        p.setPen(QPen(QColor(LINE)))
        p.drawLine(left, top, left, top + ch)
        p.drawLine(left, top + ch, left + cw, top + ch)
        lx = left + 6
        for name, (color, data) in self.series.items():
            vals = [float(x) for x in (data or []) if isinstance(x, (int, float))]
            if len(vals) < 2:
                continue
            c = QColor(color)
            pts = []
            for i, v in enumerate(vals):
                x = left + i / (len(vals) - 1) * cw
                y = top + ch - max(0, min(1, (v - self.y_min) /
                                          ((self.y_max - self.y_min) or 1))) * ch
                pts.append(QPointF(x, y))
            path = QPainterPath(); path.addPolygon(QPolygonF(pts))
            p.setPen(QPen(alpha(c.name(), 45), 5))
            p.drawPath(path)
            p.setPen(QPen(c, 1.9))
            p.drawPath(path)
            p.setPen(QPen(c))
            f = QFont(FONT_FAMILY); f.setPixelSize(10); p.setFont(f)
            p.drawText(QRectF(lx, h - bottom + 4, 90, 16),
                       Qt.AlignmentFlag.AlignLeft, '■ ' + name)
            lx += 90
        p.end()


class CurveChart(QWidget):
    """温度 → 占空比风扇曲线，含当前温度竖线与目标点。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.points = []
        self.cur_temp = None
        self.cur_duty = None
        self.setMinimumHeight(100)

    def set_points(self, points):
        self.points = sorted([(float(a), float(b)) for a, b in (points or [])])
        self.update()

    def set_current(self, temp, duty):
        self.cur_temp, self.cur_duty = temp, duty
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        left, top, bottom = 38, 12, 24
        cw, ch = w - left - 12, h - top - bottom
        t0, t1 = 30, 90
        X = lambda t: left + (t - t0) / (t1 - t0) * cw
        Y = lambda d: top + ch - d / 100 * ch
        p.setFont(QFont(FONT_MONO_FAMILY, 9))
        for i in range(5):
            y = top + ch * i / 4
            p.setPen(QPen(QColor('#1b2029')))
            p.drawLine(left, y, left + cw, y)
            p.setPen(QPen(QColor('#5a6275')))
            p.drawText(QRectF(0, y - 8, left - 5, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       '%d' % (100 - i * 25))
        for t in range(30, 91, 15):
            x = X(t)
            p.setPen(QPen(QColor('#1b2029')))
            p.drawLine(x, top, x, top + ch)
            p.setPen(QPen(QColor('#5a6275')))
            p.drawText(QRectF(x - 18, top + ch + 3, 36, 16),
                       Qt.AlignmentFlag.AlignCenter, '%d°' % t)
        p.setPen(QPen(QColor(LINE)))
        p.drawLine(left, top, left, top + ch)
        p.drawLine(left, top + ch, left + cw, top + ch)
        pts = [QPointF(X(t), Y(d)) for t, d in self.points]
        if len(pts) >= 2:
            path = QPainterPath(); path.addPolygon(QPolygonF(pts))
            p.setPen(QPen(alpha(self.accent, 50), 6))
            p.drawPath(path)
            p.setPen(QPen(QColor(self.accent), 2.2))
            p.drawPath(path)
        for pt in pts:
            p.setBrush(QColor(PANEL)); p.setPen(QPen(QColor(self.accent), 2))
            p.drawEllipse(pt, 3.6, 3.6)
        if isinstance(self.cur_temp, (int, float)):
            x = X(max(t0, min(t1, self.cur_temp)))
            p.setPen(QPen(alpha('#35e08a', 150), 1, Qt.PenStyle.DashLine))
            p.drawLine(x, top, x, top + ch)
            if isinstance(self.cur_duty, (int, float)):
                y = Y(self.cur_duty)
                p.setBrush(QColor('#35e08a')); p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(x, y), 5, 5)
        p.end()


class FanVisual(QWidget):
    """旋转风扇叶片，速度随占空比变化。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.angle = 0
        self.speed = 0.6
        self.setFixedHeight(108)
        self._t = QTimer(self)
        self._t.timeout.connect(self._spin)
        self._t.start(40)

    def set_duty(self, v):
        try:
            self.speed = 0.25 + max(0, min(100, float(v))) / 100 * 2.2
        except Exception:
            pass

    def set_accent(self, c):
        self.accent = c
        self.update()

    def _spin(self):
        self.angle = (self.angle + self.speed * 3) % 360
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = min(w, h) / 2 - 8
        cx, cy = w / 2, h / 2
        p.setPen(QPen(QColor('#232936'), 2))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(QPen(QColor('#1a1e28'), 1))
        p.drawEllipse(QPointF(cx, cy), r * .80, r * .80)
        p.save()
        p.translate(cx, cy)
        p.rotate(self.angle)
        for i in range(4):
            p.save()
            p.rotate(i * 90)
            path = QPainterPath()
            path.moveTo(0, -r * .14)
            path.cubicTo(r * .22, -r * .78, r * .72, -r * .70, r * .74, -r * .30)
            path.cubicTo(r * .62, -r * .02, r * .26, r * .06, 0, -r * .14)
            path.closeSubpath()
            g = QLinearGradient(0, -r, r, 0)
            g.setColorAt(0, alpha(self.accent, 105))
            g.setColorAt(1, alpha(self.accent, 22))
            p.fillPath(path, QBrush(g))
            p.setPen(QPen(alpha(self.accent, 130), 1))
            p.drawPath(path)
            p.restore()
        p.setBrush(QColor('#12161e'))
        p.setPen(QPen(QColor(self.accent), 2))
        p.drawEllipse(QPointF(0, 0), r * .16, r * .16)
        p.restore()
        p.end()


class ProcessBars(QWidget):
    """内存占用前五：名称 + 横向发光条 + 数值。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.items = []
        self.setMinimumHeight(90)

    def set_items(self, items):
        self.items = [(str(n), float(v)) for n, v in (items or [])][:5]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        if not self.items:
            p.setPen(QPen(QColor(MUTED)))
            p.setFont(QFont(FONT_FAMILY, 10))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, '等待采集…')
            p.end(); return
        mx = max(v for _, v in self.items) or 1
        rh = h / len(self.items)
        for i, (name, val) in enumerate(self.items):
            y = i * rh
            p.setPen(QPen(QColor('#c9d0df')))
            p.setFont(QFont(FONT_FAMILY, 10))
            p.drawText(QRectF(0, y, w * .46, rh),
                       Qt.AlignmentFlag.AlignVCenter, name)
            p.setPen(QPen(QColor(MUTED)))
            p.setFont(QFont(FONT_MONO_FAMILY, 9))
            p.drawText(QRectF(w * .80, y, w * .20, rh),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       '%d MB' % round(val))
            bx, bw, by = w * .46, w * .32, y + rh * .38
            p.fillRect(QRectF(bx, by, bw, 6), QColor('#20242f'))
            g = QLinearGradient(bx, 0, bx + bw, 0)
            g.setColorAt(0, alpha(self.accent, 90))
            g.setColorAt(1, QColor(self.accent))
            p.fillRect(QRectF(bx, by, max(2, bw * val / mx), 6), QBrush(g))
        p.end()


class ActivityChart(QWidget):
    """外设活动双色柱图（按键 / 点击）。"""

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.data = []
        self.setMinimumHeight(70)

    def set_data(self, rows):
        self.data = [(r.get('keys', 0), r.get('clicks', 0)) for r in (rows or [])][-30:]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        if not self.data:
            p.setPen(QPen(QColor('#20242f')))
            p.drawLine(0, h - 2, w, h - 2)
            p.end(); return
        mx = max(max(k, c) for k, c in self.data) or 1
        n = len(self.data)
        slot = w / n
        for i, (k, c) in enumerate(self.data):
            x = i * slot + slot * .18
            bw = slot * .28
            for j, (v, col) in enumerate(((k, self.accent), (c, '#21d4fd'))):
                bh = (h - 12) * float(v) / mx
                p.fillRect(QRectF(x + j * bw * 1.15, h - 6 - bh, bw, bh),
                           alpha(col, 210))
        p.setPen(QPen(QColor(LINE)))
        p.drawLine(0, h - 6, w, h - 6)
        p.end()


class NetChart(QWidget):
    """网络上下行面积图。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rx, self.tx = [], []
        self.setMinimumHeight(86)

    def push(self, rx, tx):
        self.rx.append(float(rx or 0)); self.tx.append(float(tx or 0))
        self.rx, self.tx = self.rx[-40:], self.tx[-40:]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(LINE)))
        p.drawLine(0, h - 4, w, h - 4)
        if len(self.rx) < 2:
            p.end(); return
        mx = max(max(self.rx + self.tx), 1)
        for data, col in ((self.rx, '#21d4fd'), (self.tx, '#b16cff')):
            pts = [QPointF(i / (len(data) - 1) * w, h - 4 - v / mx * (h - 14))
                   for i, v in enumerate(data)]
            path = QPainterPath(); path.addPolygon(QPolygonF(pts))
            fill = QPainterPath(path); fill.lineTo(w, h - 4)
            fill.lineTo(0, h - 4); fill.closeSubpath()
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0, alpha(col, 55)); g.setColorAt(1, alpha(col, 0))
            p.fillPath(fill, QBrush(g))
            p.setPen(QPen(QColor(col), 1.6))
            p.drawPath(path)
        p.end()


class Toast(QLabel):
    """Web 版右下 toast，带淡入淡出动画。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            'background: rgba(20,24,33,.96); color: #e9ecf4;'
            'border: 1px solid #3a4152; border-radius: 7px;'
            'padding: 10px 18px; font-size: 12px;')
        self._eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._eff)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade)
        self._anim = None
        self.hide()

    def show_message(self, text, ms=2400):
        self.setText(str(text))
        self.adjustSize()
        pw, ph = self.parent().width(), self.parent().height()
        self.move(max(8, (pw - self.width()) // 2), max(8, ph - self.height() - 26))
        self._eff.setOpacity(1.0)
        self.show(); self.raise_()
        self._timer.start(ms)

    def _fade(self):
        self._anim = QPropertyAnimation(self._eff, b'opacity')
        self._anim.setDuration(420)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.InQuad)
        self._anim.finished.connect(self.hide)
        self._anim.start()


# ---------------------------------------------------------------------------
# 无线设备电量卡片（Wireless-Device-Battery-Monitor 接入）
# ---------------------------------------------------------------------------
class BatteryCard(QFrame):
    """单台无线设备：类型 / 连接方式 / 电量 / 迷你电池 / 电量条 / 状态。

    颜色语义：≤15% 红、≤30% 橙、其余绿、充电中蓝、休眠 / 离线灰。
    demo=True 时整卡降低饱和度并标注「示例」，绝不冒充真实读数。
    """

    LOW, MID, OK, CHARGE, IDLE = '#ff3b30', '#ffb020', '#35e08a', '#21d4fd', '#6f788c'

    def __init__(self, parent=None, accent='#ff3b30'):
        super().__init__(parent)
        self.accent = accent
        self.data = {}
        self.setFixedHeight(72)
        self.setMinimumWidth(200)

    def set_accent(self, c):
        self.accent = c
        self.update()

    def set_data(self, d):
        self.data = d or {}
        self.update()

    @staticmethod
    def _f(px, bold=False):
        f = QFont(FONT_FAMILY)
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def paintEvent(self, _):
        d = self.data
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        pct = d.get('percent')
        charging = bool(d.get('charging'))
        asleep = bool(d.get('asleep'))
        offline = bool(d.get('offline'))
        demo = bool(d.get('demo'))

        if offline or asleep or pct is None:
            col = QColor(self.IDLE)
        elif charging:
            col = QColor(self.CHARGE)
        elif pct <= 15:
            col = QColor(self.LOW)
        elif pct <= 30:
            col = QColor(self.MID)
        else:
            col = QColor(self.OK)
        if demo:
            col = QColor(col.red(), col.green(), col.blue(), 135)

        # 卡片底 + 圆角描边
        path = QPainterPath()
        path.addRoundedRect(0.5, 0.5, float(w - 1), float(h - 1), 9.0, 9.0)
        p.fillPath(path, QColor(16, 20, 28))
        p.setClipPath(path)
        p.setPen(QPen(Qt.PenStyle.NoPen))
        p.fillRect(QRectF(1, 12, 3, float(h - 24)),
                   QColor(col.red(), col.green(), col.blue(), 190))
        p.setClipping(False)
        p.setPen(QPen(QColor(38, 44, 57), 1))
        p.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        p.drawPath(path)

        # 顶部：类型 · 连接方式
        p.setFont(self._f(9, True))
        p.setPen(col)
        kind = d.get('kindLabel') or '设备'
        p.drawText(15, 21, kind)
        kw = p.fontMetrics().horizontalAdvance(kind)
        p.setFont(self._f(9))
        p.setPen(QColor(123, 132, 153))
        via = d.get('via') or ''
        txt = ('  ·  ' + via) if via else ''
        txt = p.fontMetrics().elidedText(txt, Qt.TextElideMode.ElideRight, w - 30 - kw)
        p.drawText(15 + kw, 21, txt)

        # 主数值
        if pct is not None:
            p.setFont(self._f(27, True))
            p.setPen(QColor(238, 241, 247) if not demo else QColor(160, 168, 184))
            num = str(pct)
            p.drawText(14, 57, num)
            nw = p.fontMetrics().horizontalAdvance(num)
            p.setFont(self._f(11))
            p.setPen(QColor(123, 132, 153))
            p.drawText(16 + nw, 57, '%')
        else:
            p.setFont(self._f(16, True))
            p.setPen(QColor(160, 168, 184) if demo else QColor(200, 208, 222))
            p.drawText(14, 55, (d.get('levelText') or '未知')[:8])

        # 右上迷你电池
        bx, by, bw, bh = w - 44, 15, 26, 12
        p.setPen(QPen(QColor(110, 120, 140), 1))
        p.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 2.0, 2.0)
        p.setBrush(QColor(110, 120, 140))
        p.setPen(QPen(Qt.PenStyle.NoPen))
        p.drawRoundedRect(QRectF(bx + bw + 1.5, by + 3.5, 2.5, 5), 1.0, 1.0)
        if pct is not None:
            fill = max(2.0, (bw - 4) * max(0, min(100, pct)) / 100.0)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(bx + 2, by + 2, fill, bh - 4), 1.5, 1.5)

        # 底部电量条
        barw = w - 28
        p.setPen(QPen(Qt.PenStyle.NoPen))
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(QRectF(14, 68, float(barw), 5.0), 2.5, 2.5)
        if pct is not None:
            p.setBrush(col)
            p.drawRoundedRect(QRectF(14, 68, max(3.0, barw * pct / 100.0), 5.0), 2.5, 2.5)

        # 状态行
        state = ('充电中' if charging else '关机 / 未连接' if offline
                 else '休眠中' if asleep else '电量正常')
        mv = d.get('millivolts')
        if mv:
            state += '  ·  %d mV' % mv
        if demo:
            state = '示例数据  ·  ' + state
        p.setFont(self._f(9))
        p.setPen(QColor(108, 118, 138))
        state = p.fontMetrics().elidedText(state, Qt.TextElideMode.ElideRight, w - 28)
        p.drawText(14, 87, state)
        p.end()


# ---------------------------------------------------------------------------
# 主窗口底部状态条：把两代悬浮窗的全部指标压成一行
# ---------------------------------------------------------------------------
class StatusBar(QWidget):
    """原生自绘状态条。名称 / 数值同排，宽度不足时自动省略，右侧固定时钟。

    与系统托盘的状态栏图标共用同一份数据快照（见 native_client.refresh_fast）。
    """

    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        self.accent = accent
        self.snap = {}

    def set_accent(self, c):
        self.accent = c
        self.update()

    def set_snapshot(self, s):
        self.snap = s or {}
        self.update()

    @staticmethod
    def _f(px, bold=False):
        f = QFont('Segoe UI')
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def _num(self, key, suffix=''):
        v = self.snap.get(key)
        if v is None or v == '':
            return '--' + suffix
        try:
            return '%d' % round(float(v)) + suffix
        except (TypeError, ValueError):
            return str(v) + suffix

    def _temp_color(self, key):
        try:
            v = float(self.snap.get(key))
        except (TypeError, ValueError):
            return QColor('#f2f5fb')
        if v >= 90:
            return QColor('#ff2d55')
        if v >= 80:
            return QColor('#ffb020')
        return QColor('#f2f5fb')

    def _items(self):
        s = self.snap
        devs = [d for d in (s.get('battery') or []) if isinstance(d, dict)]
        pcts = [d.get('percent') for d in devs
                if isinstance(d.get('percent'), (int, float)) and not d.get('charging')]
        if pcts:
            low = min(pcts)
            bat = '%d%%' % low
            bat_col = (QColor('#ff2d55') if low <= 15 else
                       QColor('#ffb020') if low <= 30 else QColor('#35e08a'))
        else:
            bat = '%d台' % len(devs) if devs else '--'
            bat_col = QColor('#f2f5fb')
        return [
            ('CPU', self._num('cpu', '%'), QColor(self.accent)),
            ('GPU', self._num('gpu', '%'), QColor('#21d4fd')),
            ('MEM', self._num('mem', '%'), QColor('#b16cff')),
            ('CPU温', self._num('cpu_temp', '°'), self._temp_color('cpu_temp')),
            ('GPU温', self._num('gpu_temp', '°'), self._temp_color('gpu_temp')),
            ('风扇', self._num('fan', '%'), QColor('#f2f5fb')),
            ('按键', self._num('kpm', '/分'), QColor('#f2f5fb')),
            ('点击', self._num('cpm', '/分'), QColor('#f2f5fb')),
            ('外设', self._num('ponline', '台'), QColor('#35e08a')),
            ('电量', bat, bat_col),
            ('电源', str(s.get('power') or '--'), QColor('#f2f5fb')),
            ('特效', str(s.get('live') or '--'), QColor('#f2f5fb')),
            ('数据', '实时' if s.get('fresh') else '快照',
             QColor('#35e08a') if s.get('fresh') else QColor('#ffb020')),
        ]

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor('#0b0e14'))
        p.setPen(QPen(QColor('#1e2430'), 1))
        p.drawLine(0, 0, w, 0)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.accent))
        p.drawRoundedRect(QRectF(9, h / 2 - 3, 6, 6), 2, 2)

        fn, fv = self._f(9), self._f(11, True)
        x = 23.0
        right = w - 62
        for name, val, col in self._items():
            p.setFont(fn)
            nw = p.fontMetrics().horizontalAdvance(name)
            p.setFont(fv)
            vw = p.fontMetrics().horizontalAdvance(val)
            if x + nw + vw + 20 > right:
                break
            p.setFont(fn)
            p.setPen(QColor(106, 116, 136))
            p.drawText(int(x), 17, name)
            p.setFont(fv)
            p.setPen(col)
            p.drawText(int(x + nw + 5), 17, val)
            x += nw + vw + 17
            p.setPen(QPen(QColor(38, 44, 56), 1))
            p.drawLine(int(x - 8), 7, int(x - 8), 19)

        p.setFont(self._f(10, True))
        p.setPen(QColor(150, 160, 180))
        p.drawText(w - 56, 17, str(self.snap.get('time') or ''))
        p.end()
