# -*- coding: utf-8 -*-
"""X99电竞控制台 · 纯 Qt 桌面客户端

零 Web、零 Node、零 QWebEngineView：界面全部由 PySide6 Qt Widgets 原生绘制，
硬件数据由 native_core 直接读写本机传感器 / HID / 性能计数器。
"""
import os
import re
import sys
import time
import json
import traceback

import native_core as core
import native_theme as theme
import native_battery as bat
import native_tray as traymod
import native_brand as brandmod
import native_update as up
import native_hwinfo as hwinfo
import native_pawnio as pawnio
import native_migrate as migrate

try:
    from PySide6.QtCore import (Qt, QUrl, QTimer, QSettings, QThread, Signal,
                                QCoreApplication, QPoint, QRect, QSize,
                                QAbstractNativeEventFilter)
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtGui import (QColor, QIcon, QPixmap, QPainter, QFont, QPen,
                               QBrush, QDesktopServices, QLinearGradient,
                               QPainterPath)
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, QPushButton, QFrame,
        QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QScrollArea,
        QSizeGrip, QSystemTrayIcon, QMenu, QSlider, QCheckBox, QComboBox,
        QSpinBox, QLineEdit, QColorDialog, QTableWidget, QTableWidgetItem, QListWidget,
        QMessageBox, QSizePolicy, QAbstractItemView, QDialog, QPlainTextEdit)
    _QT_ERR = None
except Exception as _e:                                   # pragma: no cover
    _QT_ERR = _e

# 默认全局单开；设置 WB_INSTANCE_KEY 可隔离出独立实例（用于多版本共存 / 自动化验收）
APP_KEY = os.environ.get('WB_INSTANCE_KEY') or 'WB_ROGConsole_Native_Single_v1'
LOG = os.path.join(core.ROOT, 'native_client.log')

# 主题样式表由 native_theme.qss() 按强调色动态生成（5 套主题实时切换）
QSS = theme.qss()
_LEGACY_UNUSED = """
* { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; color: #dfe4ee; }
QWidget#root { background: #08090c; border: 1px solid #272b36; }
QWidget#titlebar { background: #101218; border-bottom: 1px solid #272b36; }
QLabel#logo { background: #ff3b30; color: #08090c; font-weight: 800; font-size: 15px;
              border-radius: 5px; padding: 0 6px; }
QLabel#appname { color: #e9ecf4; font-size: 13px; font-weight: 700; letter-spacing: 2px; }
QLabel#status { color: #8992a6; font-size: 11px; border: 1px solid #272b36;
                border-radius: 10px; padding: 3px 10px; background: #0c0e13; }
QLabel#status[state="on"] { color: #35e08a; border-color: rgba(53,224,138,.35); }
QLabel#status[state="off"] { color: #ffb020; border-color: rgba(255,176,32,.35); }
QPushButton#winbtn { background: transparent; border: none; color: #8992a6;
                     font-size: 14px; min-width: 34px; max-width: 34px;
                     min-height: 30px; max-height: 30px; border-radius: 5px; }
QPushButton#winbtn:hover { background: rgba(255,255,255,.07); color: #e9ecf4; }
QPushButton#winbtn[role="close"]:hover { background: #ff3b30; color: #fff; }
QWidget#nav { background: #0b0d12; border-right: 1px solid #1e222c; }
QPushButton#navbtn { text-align: left; padding: 9px 14px; border: none;
                     border-radius: 6px; color: #8992a6; font-size: 13px; }
QPushButton#navbtn:hover { background: #161a22; color: #e9ecf4; }
QPushButton#navbtn[active="true"] { background: #1b202b; color: #fff;
                                    border-left: 3px solid #ff3b30; font-weight: 700; }
QWidget#pageBody { background: transparent; }
QLabel#pageTitle { font-size: 19px; font-weight: 800; color: #eef1f7; }
QLabel#pageSub { color: #7b8499; font-size: 12px; }
QFrame#card { background: #11141b; border: 1px solid #242936; border-radius: 10px; }
QLabel#cardTitle { font-size: 13px; font-weight: 700; color: #e9ecf4; }
QLabel#dim { color: #7b8499; font-size: 11px; }
QLabel#hint { color: #6f788c; font-size: 11px; }
QLabel#metricName { color: #8992a6; font-size: 11px; }
QLabel#metricVal { color: #f2f5fb; font-size: 21px; font-weight: 800; }
QLabel#metricUnit { color: #6f788c; font-size: 10px; }
QFrame#metric { background: #0e1117; border: 1px solid #212632; border-radius: 8px; }
QFrame#metric[warn="true"] { border-color: rgba(255,59,48,.55); }
QFrame#metric[crit="true"] { border-color: #ff3b30; background: #1a0f12; }
QPushButton#primary { background: #ff3b30; color: #fff; border: none; border-radius: 6px;
                      padding: 8px 18px; font-weight: 700; font-size: 12px; }
QPushButton#primary:hover { background: #ff574d; }
QPushButton#primary:disabled { background: #232936; color: #7b8499; }
QPushButton#ghost { background: #1a1e28; color: #dfe4ee; border: 1px solid #2b3040;
                    border-radius: 6px; padding: 7px 15px; font-size: 12px; }
QPushButton#ghost:hover { background: #232936; border-color: #3a4152; }
QPushButton#ghost[active="true"] { background: #ff3b30; color: #fff; border-color: #ff3b30; }
QPushButton#preset { background: #151922; border: 1px solid #262b37; border-radius: 8px;
                     padding: 10px; text-align: left; font-size: 12px; }
QPushButton#preset:hover { border-color: #ff3b30; }
QPushButton#preset[active="true"] { border-color: #ff3b30; background: #1d1820; }
QPushButton#colorBtn { border: 1px solid #2b3040; border-radius: 5px; min-height: 26px; }
QSlider::groove:horizontal { height: 5px; background: #262b37; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #ff3b30; border-radius: 3px; }
QSlider::handle:horizontal { width: 13px; margin: -5px 0; border-radius: 7px;
                             background: #e9ecf4; border: 1px solid #ff3b30; }
QCheckBox { font-size: 12px; spacing: 7px; }
QCheckBox::indicator { width: 15px; height: 15px; border-radius: 4px;
                       border: 1px solid #3a4152; background: #0e1117; }
QCheckBox::indicator:checked { background: #ff3b30; border-color: #ff3b30; }
QComboBox, QSpinBox { background: #12161e; border: 1px solid #2b3040; border-radius: 6px;
                      padding: 5px 9px; font-size: 12px; min-height: 20px; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: #12161e; border: 1px solid #2b3040;
                              selection-background-color: #ff3b30; }
QTableWidget { background: #0e1117; border: 1px solid #212632; border-radius: 8px;
               gridline-color: #1e222c; font-size: 11px; }
QHeaderView::section { background: #161a22; color: #8992a6; border: none;
                       padding: 6px 8px; font-size: 11px; }
QListWidget { background: #0e1117; border: 1px solid #212632; border-radius: 8px;
              font-size: 11px; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #2b3040; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSizeGrip { background: transparent; }
QMenu { background: #12161e; border: 1px solid #2b3040; border-radius: 6px; padding: 5px; }
QMenu::item { padding: 7px 22px; border-radius: 4px; font-size: 12px; }
QMenu::item:selected { background: #ff3b30; color: #fff; }
"""


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def make_icon(size=64):
    """窗口 / 任务栏图标：X99 电竞风多尺寸徽标（见 native_brand.py）。"""
    return brandmod.brand_icon()


def fmt(v, digits=0, suffix=''):
    if v is None or v == '':
        return '--'
    if isinstance(v, (int, float)):
        return ('%.*f' % (digits, float(v))) + suffix
    return str(v) + suffix


def human_bps(v):
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        return '--'
    if v >= 1024 ** 3:
        return '%.2f GB/s' % (v / 1024 ** 3)
    if v >= 1024 ** 2:
        return '%.1f MB/s' % (v / 1024 ** 2)
    if v >= 1024:
        return '%.0f KB/s' % (v / 1024)
    return '%.0f B/s' % v


def hexrgb(s):
    s = str(s).strip()
    if not s.startswith('#'):
        s = '#' + s
    return QColor(s)


# 逐灯珠动态特效：前 3 项依赖环境采样，后 8 项是开源社区经典软件效果
# （灵感来自 OpenRGB Effects / WS2812FX / FastLED），由 live_rgb.py 直控生成。
LIVE_MODE_NAMES = {
    'off': '关闭（硬件灯效）', 'audio': '音乐律动', 'screen': '屏幕取色',
    'comet': '彗星拖尾', 'fire': '烈焰摇曳', 'twinkle': '繁星闪烁',
    'chase': '跑马追逐', 'rainbow': '彩虹流动', 'breath': '流光呼吸',
    'sparkle': '电光火花', 'wave': '多彩波浪',
}
LIVE_EFFECT_MODES = ('comet', 'fire', 'twinkle', 'chase',
                     'rainbow', 'breath', 'sparkle', 'wave')


def set_active(btn, on):
    """统一刷新按钮 active 动态属性（QSS 中所有可选按钮都认这个属性）。"""
    if btn is None:
        return
    val = 'true' if on else 'false'
    btn.setProperty('active', val)
    try:
        btn.style().unpolish(btn)
        btn.style().polish(btn)
    except Exception:
        pass


def mark_active(buttons, key, value):
    """在一组按钮里按属性值唯一高亮当前项。"""
    for b in buttons:
        set_active(b, b.property(key) == value)


# ---------------------------------------------------------------------------
# GitHub 自动更新：网络请求一律在后台线程，UI 线程只接收结果信号
# ---------------------------------------------------------------------------
class _UpdateCheck(QThread):
    result = Signal(dict)

    def run(self):
        try:
            self.result.emit(up.fetch_latest(6))
        except Exception as e:             # 兜底：线程里绝不让异常冒出去
            self.result.emit({'ok': False, 'error': str(e)})


class _UpdateDownload(QThread):
    progress = Signal(int)
    result = Signal(dict)

    def __init__(self, asset, dest_dir, cancel=None):
        super().__init__()
        self.asset = asset
        self.dest_dir = dest_dir
        self.cancel = cancel

    def run(self):
        try:
            r = up.download_asset(self.asset, self.dest_dir,
                                  progress=lambda p: self.progress.emit(int(p)),
                                  cancel=self.cancel)
        except Exception as e:
            r = {'ok': False, 'error': str(e)}
        self.result.emit(r)


class CardFlow(QWidget):
    """自适应卡片网格，用来替代原来「一张张往下堆」的长滚动列表。

    对外保持 QVBoxLayout 风格的 addWidget / addStretch / addSpacing 接口，
    因此十张页面的构建代码几乎不用改；内部按可用宽度排成 2~3 列，
    grid() 生成的复合容器、HERO、大图表等整行卡片自动跨列。
    每行按权重分配高度，卡片里的图表随行高伸展，尽量做到一屏放下。
    """
    EXPAND_HINT = ('Chart', 'Bars', 'Strip', 'Heatmap', 'Visual', 'Fan',
                   'Gauge', 'Sparkline', 'Led', 'Process', 'Activity',
                   'Curve', 'Net', 'Multi', 'Line')

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('pageBody')
        self._g = QGridLayout(self)
        self._g.setContentsMargins(0, 0, 4, 0)
        self._g.setSpacing(7)
        self._cols = 2
        self._items = []          # [widget, span, weight]
        self._busy = False
        self._avail_h = 0         # 视口可用高度，由 FitScrollArea 注入

    # --- 兼容原 QVBoxLayout 调用 ---
    def addWidget(self, w, span=None, weight=None):
        if w is None:
            return None
        if span is None:
            span = w.property('card_span')
        if weight is None:
            weight = w.property('card_weight')
        try:
            span = int(span) if span is not None else 1
        except (TypeError, ValueError):
            span = 1
        try:
            weight = int(weight) if weight is not None else 1
        except (TypeError, ValueError):
            weight = 1
        self._items.append([w, span, max(1, weight)])
        self._expand_child(w)
        self._reflow()
        return w

    def addLayout(self, *a, **k):
        return None

    def addSpacing(self, *a, **k):
        return None

    def addStretch(self, *a, **k):
        return None

    def _expand_child(self, w):
        """让卡片内的图表 / 列表随卡片变高，避免等高网格里出现大片空白。"""
        lay = w.layout()
        if lay is None:
            return
        if isinstance(lay, QGridLayout):
            if lay.rowCount():
                lay.setRowStretch(lay.rowCount() - 1, 1)
            return
        cands = []
        for i in range(lay.count()):
            cw = lay.itemAt(i).widget()
            if cw is None:
                continue
            n = type(cw).__name__
            if isinstance(cw, (QListWidget, QTableWidget)) or \
                    any(k in n for k in self.EXPAND_HINT):
                cands.append(cw)
        if cands:
            cands[-1].setSizePolicy(QSizePolicy.Policy.Expanding,
                                    QSizePolicy.Policy.Expanding)
        else:
            try:
                lay.addStretch(1)
            except Exception:
                pass

    def set_columns(self, n):
        n = max(1, min(3, int(n)))
        if n != self._cols:
            self._cols = n
            self._reflow()

    def set_available_height(self, h):
        """内容轻的页面让卡片适度伸展填满视口，减少大片空白。

        仅放宽 maximumHeight 并给行分配 stretch；minimumSizeHint 不变，
        且滚动区关闭了 widgetResizable，故不会复发「假滚动 / 底部裁切」。
        """
        h = int(h or 0)
        if h == self._avail_h:
            return
        self._avail_h = h
        self._reflow()

    def _reflow(self):
        if self._busy:
            return
        self._busy = True
        try:
            while self._g.count():
                it = self._g.takeAt(0)
                cw = it.widget()
                if cw is not None:
                    cw.setParent(None)
            for r in range(self._g.rowCount()):
                self._g.setRowStretch(r, 0)
            row = col = 0
            weights = {}
            for w, span, weight in self._items:
                sp = self._cols if span >= 99 else min(max(1, span), self._cols)
                if col + sp > self._cols:
                    row += 1
                    col = 0
                self._g.addWidget(w, row, col, 1, sp)
                weights[row] = max(weights.get(row, 1), weight)
                col += sp
                if col >= self._cols:
                    row += 1
                    col = 0
            rows = row + 1
            avail = getattr(self, '_avail_h', 0) or 0
            # 有余量时按行分配，卡片适度变高；没有余量时行高完全由内容决定
            per = max(210, min(int(avail / max(1, rows)), 480)) if avail > 0 else 0
            for cw, _span, wgt in self._items:
                cw.setMaximumHeight(max(210, 340 * wgt, per * wgt))
            for r in range(rows):
                self._g.setRowStretch(r, 1 if avail > 0 else 0)
            self._g.setRowStretch(rows, 1)
            self.updateGeometry()
        finally:
            self._busy = False

    def sizeHint(self):
        # QScrollArea 会用 sizeHint 判断是否需要滚动；返回布局最小高度，
        # 内容能放下时就让 widget 直接撑满视口，不产生多余滚动量。
        return self.minimumSizeHint()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = e.size().width()
        n = 2 if w >= 720 else 1
        if n != self._cols:
            self.set_columns(n)


class FitScrollArea(QScrollArea):
    """页面切换后按当前视口重算内容高度。

    QStackedWidget 里的隐藏页不会收到新的 resizeEvent，Qt 会缓存首次布局时的
    widget 高度，导致明明放得下也出现几十像素的「假滚动」。这里在显示 / 尺寸
    变化时显式把 widget 设为 max(视口高, 内容最小高)，并同步滚动条范围。
    """
    def _refit(self):
        w = self.widget()
        if w is None:
            return
        # 隐藏页切到前台时 Qt 会缓存首帧布局尺寸；先强制布局重算，
        # 否则 minimumSizeHint 仍是旧值，widget 会被撑得比视口高却滚不动。
        v = self.viewport().size()
        if hasattr(w, 'set_available_height'):
            w.set_available_height(v.height())
        lay = w.layout()
        if lay is not None:
            lay.activate()
        need = w.minimumSizeHint().height()
        h = max(v.height(), need)
        w.resize(v.width(), h)
        self.verticalScrollBar().setRange(0, max(0, h - v.height()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refit()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._refit)


class ElideLabel(QLabel):
    """按当前宽度做中间省略，text() 仍返回完整值。

    Qt 此版本没有 QLabel.setElideMode；手动 elide 固定宽度在不同卡片 / 窗口
    尺寸下会溢出被裁。这里随控件宽度重算，完整值保留在 tooltip 与 text()。
    """
    def __init__(self, text='', parent=None):
        super().__init__(parent)
        self._full = str(text or '')
        self._shown = ''
        super().setText('')
        self.setToolTip(self._full)

    def setText(self, text):
        self._full = str(text or '')
        self.setToolTip(self._full)
        self._shown = self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideMiddle, max(20, self.width() - 4))
        super().setText(self._shown)

    def text(self):
        return self._full

    def fullText(self):
        return self._full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._full:
            self._shown = self.fontMetrics().elidedText(
                self._full, Qt.TextElideMode.ElideMiddle, max(20, self.width() - 4))
            super().setText(self._shown)


class EffectPreview(QWidget):
    """按当前选中的软件灯效逐帧模拟灯珠颜色（纯界面预览，不写硬件）。

    复用 live_rgb.render_effect 的同一套效果算法，所见即所得；
    页面隐藏时自动停表，避免后台空转。
    """
    def __init__(self, accent='#ff3b30', parent=None):
        super().__init__(parent)
        self.accent = accent
        self.mode = 'off'
        self.colors = ['#ff3b30']
        self.speed = 90
        self.leds = 30
        self._t0 = time.time()
        self.setMinimumHeight(150)
        self._tm = QTimer(self)
        self._tm.setInterval(70)
        self._tm.timeout.connect(lambda: self.update() if self.isVisible() else None)

    def configure(self, mode, colors, speed, leds):
        self.mode = mode
        self.colors = list(colors or ['#ff3b30'])
        self.speed = int(speed)
        self.leds = max(1, int(leds))
        self._t0 = time.time()
        if mode in LIVE_EFFECT_MODES:
            self._tm.start()
        else:
            self._tm.stop()
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        if self.mode in LIVE_EFFECT_MODES:
            self._tm.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._tm.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor('#0b0e14'))
        # 细网格底纹
        p.setPen(QPen(QColor('#191e28'), 1))
        for x in range(0, w, 28):
            p.drawLine(x, 0, x, h)
        cols = None
        if self.mode in LIVE_EFFECT_MODES:
            try:
                import live_rgb as _lr
                cols = _lr.render_effect(self.mode, time.time() - self._t0,
                                         self.leds, self.colors, self.speed)
            except Exception:
                cols = None
        if not cols:
            # 关闭态也显示用户基色的柔和渐变，避免整排灰点显得没通电
            try:
                import live_rgb as _lr
                cols = [tuple(int(v * 0.42) for v in c)
                        for c in _lr._palette(self.leds, self.colors)]
            except Exception:
                cols = [(46, 52, 66)] * self.leds
        n = len(cols)
        gap = 3
        d = max(4, min(15, (w - 24) / max(1, n) - gap))
        span = (d + gap) * n
        x0 = (w - span) / 2
        y = h / 2
        p.setPen(Qt.PenStyle.NoPen)
        for i, c in enumerate(cols):
            col = QColor(*c)
            # 光晕
            g = QColor(col.red(), col.green(), col.blue(), 45)
            p.setBrush(QBrush(g))
            p.drawEllipse(int(x0 + i * (d + gap) - 2), int(y - d / 2 - 2),
                          int(d + 4), int(d + 4))
            p.setBrush(QBrush(col))
            p.drawEllipse(int(x0 + i * (d + gap)), int(y - d / 2),
                          int(d), int(d))
        p.end()


class TaskRunner(QThread):
    """把可能阻塞的采集/硬件写入放到工作线程，结果通过信号回主线程。"""
    done = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            r = self.fn()
        except Exception as e:
            r = {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
        self.done.emit(r)


# ---------------------------------------------------------------------------
# 自定义绘制组件
# ---------------------------------------------------------------------------
class LineChart(QWidget):
    """多系列折线图（纯 QPainter，无图表库依赖）。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.series = []          # [(name, color, [values])]
        self.setMinimumHeight(145)
        self.setObjectName('chart')

    def set_series(self, series):
        self.series = series
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor('#0e1117'))
        left, top, right, bottom = 42, 14, 12, 24
        gw, gh = w - left - right, h - top - bottom
        pen = QPen(QColor('#212632'))
        pen.setWidth(1)
        p.setPen(pen)
        for i in range(5):
            y = top + gh * i / 4
            p.drawLine(left, int(y), left + gw, int(y))
        allv = [v for _, _, vals in self.series for v in vals
                if isinstance(v, (int, float))]
        if not allv:
            p.setPen(QColor('#6f788c'))
            p.drawText(QRect(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, '暂无历史数据')
            p.end()
            return
        lo, hi = min(allv), max(allv)
        if hi - lo < 1:
            hi = lo + 1
        pad = (hi - lo) * 0.15
        lo, hi = lo - pad, hi + pad
        f = QFont('Segoe UI')
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor('#6f788c'))
        p.drawText(2, top - 2, 38, 12, Qt.AlignmentFlag.AlignRight, '%.0f' % hi)
        p.drawText(2, top + gh - 10, 38, 12, Qt.AlignmentFlag.AlignRight, '%.0f' % lo)
        p.drawText(left, h - 18, gw, 14, Qt.AlignmentFlag.AlignLeft, '← 较早')
        p.drawText(left, h - 18, gw, 14, Qt.AlignmentFlag.AlignRight, '较新 →')
        for name, color, vals in self.series:
            clean = [v if isinstance(v, (int, float)) else None for v in vals]
            pen = QPen(QColor(color))
            pen.setWidth(2)
            p.setPen(pen)
            path = QPainterPath()
            started = False
            n = max(1, len(clean) - 1)
            for i, v in enumerate(clean):
                if v is None:
                    continue
                x = left + gw * i / n
                y = top + gh - gh * (v - lo) / (hi - lo)
                if not started:
                    path.moveTo(x, y)
                    started = True
                else:
                    path.lineTo(x, y)
            p.drawPath(path)
        lx = left + 6
        for name, color, _ in self.series:
            p.setBrush(QBrush(QColor(color)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(lx, top + 4, 8, 8, 2, 2)
            p.setPen(QColor('#8992a6'))
            p.drawText(lx + 12, top + 2, 90, 14, Qt.AlignmentFlag.AlignLeft, name)
            lx += 100
        p.end()


class LedStrip(QWidget):
    """灯珠动画预览：按当前颜色/速度/方向滚动。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = ['#ff3b30']
        self.leds = 30
        self.speed = 60
        self.direction = 0
        self.brightness = 255
        self.phase = 0.0
        self.setMinimumHeight(58)
        self.setObjectName('ledstrip')

    def configure(self, colors, leds, speed, direction, brightness):
        self.colors = colors or ['#ffffff']
        self.leds = max(1, min(64, int(leds)))
        self.speed = int(speed)
        self.direction = int(direction)
        self.brightness = int(brightness)
        self.update()

    def step(self):
        self.phase += (0.02 + self.speed / 255.0 * 0.10) * (-1 if self.direction else 1)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor('#0a0c11'))
        n = self.leds
        pad = 16
        gap = max(2, (w - pad * 2) / n)
        r = min(gap * 0.42, 10)
        cy = h / 2
        k = self.brightness / 255.0
        cols = [hexrgb(c) for c in self.colors]
        for i in range(n):
            t = (i / max(1, n - 1) + self.phase) % 1.0
            if len(cols) == 1:
                c = cols[0]
            else:
                f = t * (len(cols) - 1)
                a = int(f) % len(cols)
                b = (a + 1) % len(cols)
                m = f - int(f)
                c1, c2 = cols[a], cols[b]
                c = QColor(int(c1.red() * (1 - m) + c2.red() * m),
                           int(c1.green() * (1 - m) + c2.green() * m),
                           int(c1.blue() * (1 - m) + c2.blue() * m))
            col = QColor(int(c.red() * k), int(c.green() * k), int(c.blue() * k))
            x = pad + gap * (i + 0.5)
            p.setPen(Qt.PenStyle.NoPen)
            glow = QColor(col)
            glow.setAlpha(60)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPoint(int(x), int(cy)), int(r * 1.9), int(r * 1.9))
            p.setBrush(QBrush(col))
            p.drawEllipse(QPoint(int(x), int(cy)), int(r), int(r))
        p.end()


class Heatmap(QWidget):
    """88 键热力图：QGridLayout + 颜色深浅表示按键频次。"""
    ROWS = [
        ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Prt', 'Scr', 'Pau'],
        ['`', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', 'Back'],
        ['Tab', 'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '[', ']', '\\'],
        ['Caps', 'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', ';', "'", 'Enter'],
        ['Shift', 'Z', 'X', 'C', 'V', 'B', 'N', 'M', ',', '.', '/', 'Shift'],
        ['Ctrl', 'Win', 'Alt', 'Space', 'Alt', 'Fn', 'Ctrl'],
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cells = {}
        g = QGridLayout(self)
        g.setSpacing(3)
        g.setContentsMargins(0, 0, 0, 0)
        for ri, row in enumerate(self.ROWS):
            ci = 0
            for key in row:
                lab = QLabel(key)
                lab.setObjectName('keycap')
                lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lab.setMinimumHeight(15)
                lab.setStyleSheet(
                    'background:#141821;border:1px solid #262b37;border-radius:4px;'
                    'color:#8992a6;font-size:10px;padding:1px 3px;')
                span = 5 if key == 'Space' else 1
                g.addWidget(lab, ri, ci, 1, span)
                self.cells[key.lower()] = lab
                ci += span
        self.setMinimumHeight(92)

    def apply(self, heatmap):
        hm = heatmap or {}
        mx = max([v for v in hm.values() if isinstance(v, (int, float))] or [1])
        for k, lab in self.cells.items():
            v = hm.get(k) or hm.get(k.upper()) or 0
            try:
                v = float(v)
            except (TypeError, ValueError):
                v = 0
            t = min(1.0, v / mx) if mx else 0
            if t <= 0:
                bg, fg, bd = '#141821', '#8992a6', '#262b37'
            else:
                r = int(20 + 235 * t)
                g = int(24 + 40 * (1 - t))
                b = int(33 + 55 * (1 - t))
                bg = '#%02x%02x%02x' % (r, g, b)
                fg = '#ffffff'
                bd = '#ff574d' if t > 0.7 else '#5a3038'
            lab.setStyleSheet(
                'background:%s;border:1px solid %s;border-radius:4px;color:%s;'
                'font-size:10px;padding:1px 3px;' % (bg, bd, fg))


# ---------------------------------------------------------------------------
# 标题栏 / 悬浮窗
# ---------------------------------------------------------------------------
class TitleBar(QWidget):
    def __init__(self, win):
        super().__init__()
        self.setObjectName('titlebar')
        self.win = win
        self._press = None
        self._geom = None
        self.accent = '#ff3b30'
        self.setFixedHeight(46)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 6, 0)
        lay.setSpacing(9)
        self.logo = QLabel()
        self.logo.setFixedSize(28, 24)
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo.setPixmap(brandmod.brand_pixmap(24, self.accent))
        lay.addWidget(self.logo)
        name = QLabel(brandmod.APP_NAME)
        name.setObjectName('appname')
        lay.addWidget(name)
        slash = QLabel('//')
        slash.setObjectName('crumb')
        slash.setStyleSheet('color:#ff3b30;font-weight:800;')
        lay.addWidget(slash)
        lead = QLabel('系统 /')
        lead.setObjectName('crumb')
        lay.addWidget(lead)
        self.crumb = QLabel('总览')
        self.crumb.setObjectName('crumbB')
        lay.addWidget(self.crumb)
        lay.addStretch(1)
        self.status = QLabel('● 正在连接硬件…')
        self.status.setObjectName('status')
        lay.addWidget(self.status)
        self.clock = QLabel('--:--:--')
        self.clock.setObjectName('clock')
        lay.addWidget(self.clock)
        self.host = QLabel('')
        self.host.setObjectName('hostchip')
        lay.addWidget(self.host)
        for text, tip, handler, role in (
            ('—', '最小化到托盘', win.hide_to_tray, 'min'),
            ('□', '最大化 / 还原', win.toggle_max, 'max'),
            ('×', '关闭到托盘', win.hide_to_tray, 'close')):
            b = QPushButton(text)
            b.setObjectName('winbtn')          # 三个按钮统一走同一套样式
            b.setProperty('role', role)        # 仅关闭按钮的 hover 变强调色
            b.setToolTip(tip)
            b.clicked.connect(handler)
            lay.addWidget(b)
        self.set_accent(self.accent)
        self._t = QTimer(self)
        self._t.timeout.connect(self.tick)
        self._t.start(1000)
        self.tick()

    def set_accent(self, c):
        self.accent = c
        self.logo.setStyleSheet(
            'background:%s;color:#08090c;font-weight:800;font-style:italic;'
            'border-radius:4px;font-size:12px;' % c)

    def tick(self):
        self.clock.setText(time.strftime('%H:%M:%S'))

    def set_crumb(self, text):
        self.crumb.setText(text)

    def set_status(self, text, state=''):
        self.status.setText('● ' + text)
        self.status.setProperty('state', state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._geom = self.win.geometry()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._press is not None and not self.win.isMaximized():
            d = e.globalPosition().toPoint() - self._press
            self.win.move(self._geom.topLeft() + d)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._press = None
        e.accept()

    def mouseDoubleClickEvent(self, _):
        self.win.toggle_max()


# ---------------------------------------------------------------------------
# 性能悬浮窗
# ---------------------------------------------------------------------------
class MiniWindow(QWidget):
    """极简性能悬浮窗（OSD 风格）。

    无边框、半透明、整窗可拖，纯 QPainter 自绘：默认只保留 CPU / GPU / 内存
    三个大数字、利用率细条与一行硬件状态；双击或点右上角箭头展开详细数据，
    右键菜单可切换置顶与透明度。刻意不套用主窗口的标题栏与卡片样式，
    避免变成「缩小一号的控制台」。
    """
    W, H_SIMPLE, H_DETAIL = 252, 88, 176

    def __init__(self, owner):
        super().__init__(None, Qt.WindowType.Tool |
                         Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.owner = owner
        self.setWindowTitle('性能悬浮窗 · ' + brandmod.APP_NAME)
        self.setWindowIcon(make_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFixedSize(self.W, self.H_SIMPLE)

        self.accent = '#ff3b30'
        self.detailed = False
        self.hover = False
        self._op_idx = 0
        self._op_vals = (0.95, 0.85, 1.0)
        self.setWindowOpacity(self._op_vals[0])
        self._press = None
        self._origin = None

        self.util = {'cpu': None, 'gpu': None, 'mem': None}
        self.hist = {'cpu': [], 'gpu': [], 'mem': []}
        self.info = {'cpu': '--', 'gpu': '--', 'fan': '--',
                     'kpm': '--', 'cpm': '--', 'ponline': '--'}
        self.live = False

        dot_style = ('QPushButton{background:transparent;border:none;color:#4a5364;'
                     'font-size:11px;font-family:"Segoe UI";}'
                     'QPushButton:hover{color:#eef1f7;background:#202633;border-radius:7px;}')
        self.btn_expand = QPushButton('▾', self)
        self.btn_close = QPushButton('×', self)
        for b in (self.btn_expand, self.btn_close):
            b.setFixedSize(15, 15)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(dot_style)
        self.btn_expand.setToolTip('展开 / 收起（也可双击窗口）')
        self.btn_close.setToolTip('隐藏悬浮窗（不影响主控制台）')
        self.btn_expand.clicked.connect(self.toggle_detail)
        self.btn_close.clicked.connect(lambda: self.owner.set_mini_visible(False))
        self._place_buttons()
        self._restore_pos()

    # ---------------- 基础 ----------------
    def _place_buttons(self):
        self.btn_close.setGeometry(self.W - 21, 8, 15, 15)
        self.btn_expand.setGeometry(self.W - 39, 8, 15, 15)

    def _restore_pos(self):
        try:
            raw = self.owner.settings.value('mini_pos', '')
            if isinstance(raw, str) and ',' in raw:
                x, y = (int(v) for v in raw.split(',')[:2])
                self.move(x, y)
                return
        except Exception:
            pass
        try:
            s = QApplication.primaryScreen().availableGeometry()
            self.move(s.right() - self.W - 22, s.top() + 22)
        except Exception:
            pass

    def _save_pos(self):
        try:
            p = self.pos()
            self.owner.settings.setValue('mini_pos', '%d,%d' % (p.x(), p.y()))
        except Exception:
            pass

    def set_accent(self, c):
        self.accent = c
        self.update()

    def set_detailed(self, on):
        self.detailed = bool(on)
        self.setFixedSize(self.W, self.H_DETAIL if self.detailed else self.H_SIMPLE)
        self.btn_expand.setText('▴' if self.detailed else '▾')
        self.update()

    def toggle_detail(self):
        self.set_detailed(not self.detailed)

    def cycle_opacity(self):
        self._op_idx = (self._op_idx + 1) % len(self._op_vals)
        self.setWindowOpacity(self._op_vals[self._op_idx])

    def toggle_top(self, on):
        base = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        self.setWindowFlags(base | Qt.WindowType.WindowStaysOnTopHint if on else base)
        if self.isVisible():
            self.show()

    def update_data(self, d):
        for k in ('cpu', 'gpu', 'fan', 'kpm', 'cpm', 'ponline'):
            if k in d:
                self.info[k] = str(d[k])
        for k in ('cpu', 'gpu', 'mem'):
            v = d.get('u_' + k)
            if isinstance(v, (int, float)):
                self.util[k] = max(0.0, min(100.0, float(v)))
        h = d.get('hist')
        if isinstance(h, dict):
            for k in ('cpu', 'gpu', 'mem'):
                seq = h.get(k)
                if isinstance(seq, (list, tuple)):
                    self.hist[k] = [float(x) for x in seq[-40:]
                                    if isinstance(x, (int, float))]
        if 'live' in d:
            self.live = bool(d['live'])
        self.update()

    # ---------------- 交互 ----------------
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._origin = self.pos()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._press is not None and self._origin is not None:
            self.move(self._origin + e.globalPosition().toPoint() - self._press)
            e.accept()

    def mouseReleaseEvent(self, e):
        if self._press is not None:
            self._save_pos()
        self._press = None
        e.accept()

    def mouseDoubleClickEvent(self, e):
        self.toggle_detail()
        e.accept()

    def enterEvent(self, e):
        self.hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover = False
        self.update()
        super().leaveEvent(e)

    def hideEvent(self, e):
        self._save_pos()
        super().hideEvent(e)

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.setStyleSheet(
            'QMenu{background:#141821;color:#dfe4ee;border:1px solid #2b3140;'
            'border-radius:8px;padding:5px;}'
            'QMenu::item{padding:5px 16px;border-radius:4px;font-size:11px;}'
            'QMenu::item:selected{background:#252c3b;color:#fff;}'
            'QMenu::separator{height:1px;background:#2b3140;margin:4px 6px;}')
        a = m.addAction('展开详细数据' if not self.detailed else '收起为极简')
        a.triggered.connect(self.toggle_detail)
        top = m.addAction('始终置顶')
        top.setCheckable(True)
        top.setChecked(bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        top.triggered.connect(self.toggle_top)
        op = m.addAction('切换透明度  (%d%%)' % round(self._op_vals[self._op_idx] * 100))
        op.triggered.connect(self.cycle_opacity)
        m.addSeparator()
        a_main = m.addAction('显示主窗口')
        a_main.triggered.connect(self.owner.show_main)
        a_hide = m.addAction('隐藏悬浮窗')
        a_hide.triggered.connect(lambda: self.owner.set_mini_visible(False))
        m.exec(e.globalPos())

    # ---------------- 绘制 ----------------
    @staticmethod
    def _font(px, bold=False, family='Segoe UI'):
        f = QFont(family)
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(1.0, 1.0, float(w - 2), float(h - 2), 12.0, 12.0)

        # 半透明圆角卡片 + 极淡斜向高光
        p.setClipPath(path)
        p.fillPath(path, QColor(12, 14, 20, 244))
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(255, 255, 255, 12))
        grad.setColorAt(0.6, QColor(255, 255, 255, 0))
        p.fillPath(path, QBrush(grad))
        ac = QColor(self.accent)
        p.setPen(QPen(Qt.PenStyle.NoPen))
        p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 230))
        p.drawRect(QRect(1, 1, w - 2, 3))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 46 if self.hover else 24), 1))
        p.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        p.drawPath(path)

        # 顶行标识
        p.setFont(self._font(8, True))
        p.setPen(QColor(108, 118, 138))
        p.drawText(14, 20, 'S Y S   M O N I T O R')

        # 三列主指标：标签 / 大数字 / 淡趋势线 / 利用率细条
        cols = (('CPU', 'cpu', self.accent),
                ('GPU', 'gpu', '#21d4fd'),
                ('MEM', 'mem', '#b16cff'))
        pad, cw = 14, (w - 28) / 3.0
        for i, (name, key, col) in enumerate(cols):
            x = int(pad + i * cw)
            bw = int(cw - 12)
            v = self.util[key]
            c = QColor(col)
            seq = self.hist[key]
            if len(seq) > 1:
                lo, hi = min(seq), max(seq)
                rng = (hi - lo) or 1.0
                pts = [(x + bw * j / (len(seq) - 1), 58 - (s - lo) / rng * 16)
                       for j, s in enumerate(seq)]
                p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 55), 1.2))
                for j in range(1, len(pts)):
                    p.drawLine(int(pts[j - 1][0]), int(pts[j - 1][1]),
                               int(pts[j][0]), int(pts[j][1]))
            p.setFont(self._font(9, True))
            p.setPen(QColor(123, 132, 153))
            p.drawText(x, 34, name)
            p.setFont(self._font(23))
            p.setPen(QColor(238, 241, 247))
            num = '--' if v is None else str(int(round(v)))
            p.drawText(x, 58, num)
            nw = p.fontMetrics().horizontalAdvance(num)
            p.setFont(self._font(10))
            p.setPen(QColor(123, 132, 153))
            p.drawText(x + nw + 2, 58, '%')
            p.setPen(QPen(Qt.PenStyle.NoPen))
            p.setBrush(QColor(255, 255, 255, 20))
            p.drawRoundedRect(QRect(x, 64, bw, 3), 1.5, 1.5)
            if v is not None:
                p.setBrush(QColor(c.red(), c.green(), c.blue(), 200))
                p.drawRoundedRect(QRect(x, 64, max(2, int(bw * v / 100)), 3), 1.5, 1.5)

        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawLine(14, 74, w - 14, 74)

        # 底行：硬件速览 + 实时状态点
        p.setFont(self._font(9))
        p.setPen(QColor(123, 132, 153))
        p.drawText(14, 85, 'CPU %s   GPU %s   FAN %s'
                   % (self.info['cpu'], self.info['gpu'], self.info['fan']))
        p.setPen(QPen(Qt.PenStyle.NoPen))
        p.setBrush(QColor(53, 224, 138) if self.live else QColor(255, 176, 32))
        p.drawEllipse(w - 50, 79, 5, 5)
        p.setFont(self._font(9))
        p.setPen(QColor(123, 132, 153))
        p.drawText(w - 41, 85, '实时' if self.live else '待机')

        # 展开区：两行三列，只有细分隔与文字，不加卡片
        if self.detailed:
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))
            p.drawLine(14, 94, w - 14, 94)
            extra = ('处理器温度', '显卡温度', '风扇占空比',
                     '按键 / 分', '点击 / 分', '在线外设')
            vals = (self.info['cpu'], self.info['gpu'], self.info['fan'],
                    self.info['kpm'], self.info['cpm'], self.info['ponline'])
            for i, (name, val) in enumerate(zip(extra, vals)):
                x = int(pad + (i % 3) * cw)
                y = 112 if i < 3 else 151
                p.setFont(self._font(8))
                p.setPen(QColor(108, 118, 138))
                p.drawText(x, y, name)
                p.setFont(self._font(13, True))
                p.setPen(QColor(226, 232, 242))
                p.drawText(x, y + 19, str(val))


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------
NAV_ITEMS = [
    ('总览', '实时状态与硬件速览'),
    ('硬件档案', '本机配置与 22 项实时传感器'),
    ('散热控制', '风扇占空比与智能调速'),
    ('ARGB 灯效', '8 套预设与逐项参数'),
    ('动态特效', '音乐律动 / 屏幕取色'),
    ('场景联动', '电源 · 散热 · 灯效一键切换'),
    ('外设中心', '键鼠输入统计与无线设备电量'),
    ('历史曲线', '温度趋势与高温警报'),
    ('系统监控', '电源、网络、磁盘与状态栏'),
    ('设置关于', '架构说明与日志'),
]

# (key, 名称, 单位, 小数位, 来源)
HW_FIELDS = [
    ('cpu_package', 'CPU 封装温度', '°C', 0), ('cpu_max', 'CPU 最高核心', '°C', 0),
    ('cpu_avg', 'CPU 平均温度', '°C', 1), ('cpu_mhz', 'CPU 当前频率', 'MHz', 0),
    ('cpu_mhz_max', 'CPU 最大频率', 'MHz', 0), ('mobo', '主板温度', '°C', 0),
    ('gpu_temp', '显卡温度', '°C', 0), ('gpu_fan', '显卡风扇', 'RPM', 0),
    ('gpu_clock', '显卡核心频率', 'MHz', 0), ('gpu_mem_clock', '显存频率', 'MHz', 0),
    ('gpu_power', '显卡功耗', 'W', 1), ('gpu_util', '显卡利用率', '%', 1),
    ('gpu_vram_used', '显存已用', 'MB', 0), ('gpu_vram_total', '显存总量', 'MB', 0),
    ('fan1', '风扇 1 转速', 'RPM', 0), ('fan2', '风扇 2 转速', 'RPM', 0),
    ('ctl1', '风扇 1 占空比', '%', 0), ('ctl2', '风扇 2 占空比', '%', 0),
    ('ctl3', '风扇 3 占空比', '%', 0), ('ctl4', '风扇 4 占空比', '%', 0),
    ('ctl5', '风扇 5 占空比', '%', 0), ('superio', '监控芯片', '', 0),
]


def hw_flat(hw):
    gpu = hw.get('gpu') or {}
    fans = hw.get('fans') or []
    ctrls = hw.get('controls') or []
    d = {
        'cpu_package': hw.get('cpu_package'), 'cpu_max': hw.get('cpu_max'),
        'cpu_avg': hw.get('cpu_avg'), 'cpu_mhz': hw.get('cpu_mhz'),
        'cpu_mhz_max': hw.get('cpu_mhz_max'), 'mobo': hw.get('mobo'),
        'superio': hw.get('superio'),
        'gpu_temp': gpu.get('temp'), 'gpu_fan': gpu.get('fan'),
        'gpu_clock': gpu.get('clock'), 'gpu_mem_clock': gpu.get('mem_clock'),
        'gpu_power': gpu.get('power'), 'gpu_util': gpu.get('util'),
        'gpu_vram_used': gpu.get('vram_used'), 'gpu_vram_total': gpu.get('vram_total'),
    }
    for i in range(2):
        d['fan%d' % (i + 1)] = fans[i].get('v') if i < len(fans) else None
    for i in range(5):
        d['ctl%d' % (i + 1)] = ctrls[i].get('v') if i < len(ctrls) else None
    return d


class NativeWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(brandmod.APP_NAME)
        self.setWindowIcon(make_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.prefs = core.load_prefs()
        self.accent = self.prefs['accent']
        self.setStyleSheet(theme.qss(self.accent))

        # 无线设备电量（外部只读引擎，独立于硬件监控数据源）
        self.bat_cfg = bat.load_config()
        self.bat_devices = list(self.bat_cfg.get('lastDevices') or [])
        self.bat_engine = bat.engine_info()
        self._bat_warned = set()
        self._bat_demo = True

        self.M = {}            # 实时指标 label
        self.T = {}            # 遥测 label
        self.P = {}            # 外设统计 label
        self._tasks = []
        self._running = {}     # 同类后台任务防重入
        self._force_quit = False
        self._system_shutdown = False      # 系统关机 / 注销中，见 prepare_system_shutdown
        self._shutdown_confirmed = False   # 已收到 WM_ENDSESSION，关机成定局
        self._paused_timers = []           # 关机时暂停的定时器，取消关机后恢复
        self.metrics = {}
        self.telemetry = {}
        self._power_name = '读取中…'
        self._ensured = False          # 首次刷新时只做一次数据源自举
        self._hwmon_starting = False
        self._hw_health_level = None   # 数据源状态（ok / degraded / off），变化时才写日志与提示
        self.autofan = core.AutoFan()
        self.daemons = core.Daemons()
        self.history = core.History()
        self.scenes = core.Scenes(self.autofan, self.daemons)
        self.settings = QSettings(os.path.join(core.ROOT, 'native_client.ini'),
                                  QSettings.Format.IniFormat)
        # 运行状态：退出前记住灯效 / 风扇 / 特效 / 页面，下次启动还原
        self.state = core.load_state()
        self._rgb_default = {
            'mode': 27, 'colors': ['#b16cff', '#ff3ba7', '#21d4fd'],
            'speed': 90, 'brightness': 255, 'leds': 30, 'direction': 0}
        saved_rgb = self.state.get('rgb')
        self.rgb_state = dict(self._rgb_default)
        if isinstance(saved_rgb, dict):
            self.rgb_state.update({k: v for k, v in saved_rgb.items()
                                   if k in self._rgb_default})
        else:
            # 首次运行：默认参数直接对齐第一个预设，预设按钮有明确选中项
            p0 = core.RGB_PRESETS[0]
            self.rgb_state = {'mode': p0['mode'], 'colors': list(p0['colors']),
                              'speed': p0['speed'], 'brightness': p0['brightness'],
                              'leds': p0['leds'], 'direction': p0['dir']}
            self.state['rgbPreset'] = 0
            self.state['rgb'] = dict(self.rgb_state)
        self.rgb_state['colors'] = list(self.rgb_state['colors'])[:3]
        while len(self.rgb_state['colors']) < 3:
            self.rgb_state['colors'].append('#ffffff')
        zones = self.state.get('rgbZones')
        self.rgb_zones = ([int(z) for z in zones if z in core.RGB_ZONES]
                          if isinstance(zones, list) else list(core.RGB_ZONES))
        self.fan_mode = self.state.get('fanMode') or 'auto'
        self.live_mode = self.state.get('liveMode') or 'off'

        root = theme.Backdrop(self.accent)
        self.root = root
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.titlebar = TitleBar(self)
        self.titlebar.set_accent(self.accent)
        self.titlebar.host.setText(str((core.read_json(core.F_HARDWARE, {}) or {}).get('host') or ''))
        outer.addWidget(self.titlebar)

        mid = QHBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        navw = QWidget()
        navw.setObjectName('nav')
        navw.setFixedWidth(102)
        nv = QVBoxLayout(navw)
        nv.setContentsMargins(6, 14, 6, 10)
        nv.setSpacing(3)
        self.brand = theme.HexBrand(self.accent)
        nv.addWidget(self.brand, 0, Qt.AlignmentFlag.AlignHCenter)
        nv.addSpacing(10)
        self.nav_buttons = []
        self.stack = QStackedWidget()
        for i, (name, _) in enumerate(NAV_ITEMS):
            b = theme.NavButton(i, name, self.accent)
            b.set_active(i == 0)
            b.clicked.connect(lambda _=False, idx=i: self.switch_page(idx))
            nv.addWidget(b)
            self.nav_buttons.append(b)
        nv.addStretch(1)
        foot = QLabel('v' + up.APP_VERSION)
        foot.setObjectName('hint')
        foot.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        nv.addWidget(foot)
        mid.addWidget(navw)
        mid.addWidget(self.stack, 1)
        outer.addLayout(mid, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 2, 0)
        bar.setSpacing(0)
        self.statusbar = theme.StatusBar(self.accent)
        bar.addWidget(self.statusbar, 1)
        bar.addWidget(QSizeGrip(root))
        outer.addLayout(bar)
        self.setCentralWidget(root)

        for i, (name, sub) in enumerate(NAV_ITEMS):
            page, lay = self.make_page(name, sub)
            self.stack.addWidget(page)
            getattr(self, 'build_page_%d' % i)(lay)
            lay.addStretch(1)   # CardFlow 兼容接口：多余高度由网格行权重分配

        self.toast = theme.Toast(root)
        self.mini = MiniWindow(self)
        self._build_tray()
        self._restore_geometry()
        self._ipc = QLocalServer()
        QLocalServer.removeServer(APP_KEY)
        self._ipc.listen(APP_KEY)
        self._ipc.newConnection.connect(self._on_ipc)
        self.apply_theme(self.accent)
        # 页面全部构建完成后，按上次的运行状态刷新所有按钮高亮
        self.sync_all_states()
        try:
            p = int(self.state.get('page') or 0)
            if 0 <= p < self.stack.count():
                self.switch_page(p)
        except Exception:
            pass
        # 悬浮窗显示状态也随客户端记住（位置由 MiniWindow 自行恢复）
        if self.settings.value('mini_visible', False, type=bool):
            self.set_mini_visible(True)
        core.log('主窗口构建完成，页面数=%d' % self.stack.count())
        # 一次性整合旧「X99控制台」目录：安装版且存在遗留、尚未完成时后台执行。
        # 停旧守护程序→备份配置→部署新数据源→改计划任务→旧目录进回收站。
        self._migrate_worker = None
        # WB_SKIP_MIGRATE=1 供离线验收隔离环境使用：验收用隔离 DATA_ROOT，
        # 但旧目录在真实 LOCALAPPDATA，不应被隔离进程误迁移。
        skip_migrate = os.environ.get('WB_SKIP_MIGRATE', '') == '1'
        if (core.FROZEN and not skip_migrate and
                migrate.status()['legacyExists'] and not migrate.is_done()):
            QTimer.singleShot(1200, self.run_legacy_migration)
        QTimer.singleShot(1800, self.restore_runtime)

        self.timer_fast = QTimer(self)
        self.timer_fast.timeout.connect(self.refresh_fast)
        self.timer_fast.start(int(self.prefs['intervalMs']))
        self.timer_mid = QTimer(self)
        self.timer_mid.timeout.connect(self.refresh_mid)
        self.timer_mid.start(10000)
        self.timer_bat = QTimer(self)
        self.timer_bat.timeout.connect(self.refresh_battery)
        self.timer_bat.start(int(self.bat_cfg['intervalSec']) * 1000)
        QTimer.singleShot(2500, self.refresh_battery)   # 启动后自动读一次
        self.timer_fan = QTimer(self)
        self.timer_fan.timeout.connect(self.fan_tick)
        self._reset_fan_timer()
        self.timer_led = QTimer(self)
        self.timer_led.timeout.connect(self._led_step)
        self.timer_led.start(70)
        QTimer.singleShot(300, self.refresh_fast)
        QTimer.singleShot(600, self.refresh_mid)
        # 硬件档案自动重采集：启动后比对一次 WMI，换件后自动更新档案；
        # 之后每 5 分钟复查，进入「硬件档案」页时按需复查（30 秒节流）。
        self._hw_last_check = 0.0
        self._hw_manual = False
        QTimer.singleShot(8000, lambda: self.check_hardware(True))
        self.timer_hw = QTimer(self)
        self.timer_hw.timeout.connect(lambda: self.check_hardware(True))
        self.timer_hw.start(5 * 60 * 1000)
        # GitHub 更新检查：延后静默跑一次，不抢启动时的硬件初始化资源
        self._upd_worker = None
        self._upd_dl_worker = None
        self._upd_info = None
        self._upd_html = up.RELEASES_URL
        self._upd_silent = False
        self._closing = False
        if bool(self.prefs.get('autoUpdate', True)):
            QTimer.singleShot(6000, lambda: self.check_update(True))
        self.set_status('硬件已连接', 'on')
        QTimer.singleShot(1000, self.maybe_show_welcome)

    # ---------------- 基础构建 ----------------
    def make_page(self, title, sub):
        page = QWidget()
        page.setObjectName('pageBody')
        outer = QVBoxLayout(page)
        outer.setContentsMargins(14, 6, 14, 6)
        outer.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(12)
        h = QLabel(title)
        h.setObjectName('pageTitle')
        s = QLabel(sub)
        s.setObjectName('pageSub')
        s.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        head.addWidget(h)
        head.addWidget(s, 1)
        outer.addLayout(head)
        scroll = FitScrollArea()
        # 关闭自动撑高：由 FitScrollArea._refit 精确控制内容高度，
        # 避免 QScrollArea 把 widget 撑到比视口还高、产生底部裁切。
        scroll.setWidgetResizable(False)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # 滚动兜底：优先靠卡片网格一屏放下；真放不下时才出现细滚动条
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.verticalScrollBar().setSingleStep(20)
        scroll.verticalScrollBar().setPageStep(120)
        body = CardFlow()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        page.scroll_area = scroll
        page.card_flow = body
        return page, body

    def card(self, title='', desc='', span=1, weight=1):
        f = theme.GlowCard(self.accent)
        # 交给 CardFlow 按行高伸展，卡片之间形成规整的等宽等高网格
        f.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        f.setProperty('card_span', int(span))
        f.setProperty('card_weight', int(weight))
        v = QVBoxLayout(f)
        v.setContentsMargins(11, 8, 11, 8)
        v.setSpacing(4)
        if title:
            t = QLabel(title)
            t.setObjectName('cardTitle')
            v.addWidget(t)
        if desc:
            d = QLabel(desc)
            d.setObjectName('dim')
            d.setWordWrap(True)
            v.addWidget(d)
        return f, v

    def metric_card(self, key, name, unit='', digits=0):
        f = QFrame()
        f.setObjectName('metric')
        v = QVBoxLayout(f)
        v.setContentsMargins(11, 9, 11, 9)
        v.setSpacing(2)
        n = QLabel(name)
        n.setObjectName('metricName')
        val = QLabel('--')
        val.setObjectName('metricVal')
        u = QLabel(unit or ' ')
        u.setObjectName('metricUnit')
        v.addWidget(n)
        v.addWidget(val)
        v.addWidget(u)
        # 同一个指标可能出现在多个页面，用列表保存所有控件，刷新时全部更新
        self.M.setdefault(key, []).append((val, unit, digits, f))
        return f

    def grid(self, widgets, cols=4):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(7)
        for i, item in enumerate(widgets):
            g.addWidget(item, i // cols, i % cols)
        # 作为页面顶层容器时整行铺满；放在卡片内部时该属性不起作用
        w.setProperty('card_span', 99)
        return w

    def row(self, *widgets, stretch=False):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(9)
        for x in widgets:
            h.addWidget(x)
        if stretch:
            h.addStretch(1)
        return w

    def stat_line(self, key, name):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        n = QLabel(name)
        n.setObjectName('dim')
        v = QLabel('--')
        v.setObjectName('cardTitle')
        h.addWidget(n)
        h.addStretch(1)
        h.addWidget(v)
        self.T[key] = v
        return w

    def switch_page(self, idx):
        self.stack.setCurrentIndex(idx)
        if idx == 1 and time.time() - getattr(self, '_hw_last_check', 0) > 45:
            QTimer.singleShot(250, lambda: self.check_hardware(True))
        try:
            sa = self.stack.widget(idx).scroll_area
            sa._refit()
            QTimer.singleShot(0, sa._refit)
            QTimer.singleShot(60, sa._refit)
            QTimer.singleShot(180, sa._refit)
        except Exception:
            pass
        for i, b in enumerate(self.nav_buttons):
            if hasattr(b, 'set_active'):
                b.set_active(i == idx)
            else:
                b.setProperty('active', 'true' if i == idx else 'false')
                b.style().unpolish(b)
                b.style().polish(b)
        self.titlebar.set_crumb(NAV_ITEMS[idx][0])
        try:
            self.state['page'] = int(idx)
            core.save_state({'page': int(idx)})
        except Exception:
            pass

    def apply_theme(self, accent):
        """切换界面强调色（仅影响界面，不写入主板 ARGB）。"""
        self.accent = accent
        self.prefs['accent'] = accent
        core.save_prefs({'accent': accent})
        _q = theme.qss(accent)
        self.setStyleSheet(_q)
        _app = QApplication.instance()
        if _app is not None:
            # 顶层弹窗 / 托盘菜单 / 下拉弹层不透传主窗口样式，靠应用级 QSS 兵底
            _app.setStyleSheet(_q)
        if hasattr(self, 'status_tray'):
            try:
                self.status_tray.set_accent(accent)
            except Exception:
                pass
        if hasattr(self, 'mini'):          # 悬浮窗是独立顶层窗口，不在 findChildren 内
            try:
                self.mini.set_accent(accent)
            except Exception:
                pass
        if hasattr(self, 'titlebar') and hasattr(self.titlebar, 'logo'):
            try:
                self.titlebar.logo.setPixmap(
                    brandmod.brand_pixmap(24, accent))
            except Exception:
                pass
        for w in self.findChildren(QWidget):
            fn = getattr(w, 'set_accent', None)
            if callable(fn):
                try:
                    fn(accent)
                except Exception:
                    pass
        for b in self.findChildren(QPushButton):
            b.style().unpolish(b)
            b.style().polish(b)

    def notify(self, text):
        try:
            self.toast.show_message(text)
        except Exception:
            pass

    def set_interval(self, ms):
        self.prefs['intervalMs'] = int(ms)
        core.save_prefs({'intervalMs': int(ms)})
        self.timer_fast.setInterval(int(ms))
        self.notify('刷新频率已设为 %s 秒' % (int(ms) / 1000))

    def set_status(self, text, state=''):
        self.titlebar.set_status(text, state)

    # ---------------- 旧目录一次性整合 ----------------
    def run_legacy_migration(self):
        """把历史「X99控制台」目录整合进 SYSTEM CONTROL（仅一次，后台执行）。"""
        def _run():
            return migrate.run()

        def _done(r):
            self._migrate_worker = None
            if r.get('skipped'):
                return
            if r.get('ok'):
                core.log('旧目录整合完成: %s' % r.get('steps'))
                self.notify('已把旧版「X99控制台」的数据源整合到 SYSTEM CONTROL，'
                            '温度监控与计划任务已切换；旧目录已移入回收站（可恢复）。')
                self.refresh_fast()
            else:
                core.log('旧目录整合未完成: %s' % r.get('error'))
                self.notify('旧版数据源整合未完成：%s。可在「设置关于」重试。'
                            % (r.get('error') or '未知原因'))

        self._migrate_worker = TaskRunner(_run)
        self._migrate_worker.done.connect(_done)
        self._migrate_worker.start()

    # ---------------- 硬件档案：换件自动检测 ----------------
    def check_hardware(self, silent=True, force=False):
        """后台用 WMI 重新采集硬件；只有真正换件时才写档案并刷新界面。"""
        now = time.time()
        if not force and now - getattr(self, '_hw_last_check', 0) < 30:
            return
        if self._running.get('hwcheck'):
            if not silent:
                self.notify('正在检测硬件，请稍候')
            return
        self._hw_last_check = now
        self._hw_manual = not silent
        self._running['hwcheck'] = True
        self.bg(lambda: hwinfo.refresh(timeout=40), self.on_hardware_result)

    def on_hardware_result(self, r):
        self._running['hwcheck'] = False
        r = r or {}
        if not r.get('ok'):
            core.log('硬件自动检测失败: %s' % r.get('error'))
            if getattr(self, '_hw_manual', False):
                self.notify('硬件检测失败：%s' % (r.get('error') or '未知错误'))
            return
        if not r.get('changed'):
            if getattr(self, '_hw_manual', False):
                self.notify('硬件未变化，档案已是最新')
            return
        diff = r.get('diff') or []
        self._sync_hardware_labels(r.get('data') or {})
        self._fill_hw_static()
        msg = '检测到硬件变化，档案已更新：%s' % '；'.join(diff[:2])
        self.notify(msg)
        self.set_status('硬件档案已更新', 'on')
        core.log(msg)
        if len(diff) > 2 and getattr(self, '_hw_manual', False):
            self.notify('另有 %d 项变化，详见硬件档案页' % (len(diff) - 2))

    def _sync_hardware_labels(self, info):
        """换件后同步总览与标题栏文本，不重建整页。"""
        info = info or core.read_json(core.F_HARDWARE, {}) or {}
        cpu = info.get('cpu') or {}
        gpu = info.get('gpu') or {}
        mem = info.get('memory') or {}
        osi = info.get('os') or {}
        host = str(info.get('host') or '')
        if hasattr(self, 'titlebar'):
            self.titlebar.host.setText(host)
        if hasattr(self, 'tag_cpu'):
            self.tag_cpu.setText('处理器 %s' % (cpu.get('name') or '--'))
        if hasattr(self, 'tag_gpu'):
            self.tag_gpu.setText('显卡 %s' % (gpu.get('name') or '--'))
        if hasattr(self, 'tag_mem'):
            self.tag_mem.setText('内存 %sGB %s' % (mem.get('totalGB') or '--',
                                                   mem.get('type') or ''))
        if hasattr(self, 'hero_meta') and 'host' in self.hero_meta:
            self.hero_meta['host'].setText(host)
        if hasattr(self, 'snap'):
            def set_elided(key, text):
                b = self.snap.get(key)
                if b is None:
                    return
                text = str(text)
                b.setText(text)
                b.setToolTip(text)
            set_elided('os', '%s %s' % (osi.get('caption') or '--', osi.get('version') or ''))
            set_elided('cpu', '%s · %s核%s线程' % (cpu.get('name') or '--',
                                                 cpu.get('cores') or '?',
                                                 cpu.get('threads') or '?'))
            set_elided('gpu', '%s · %sGB' % (gpu.get('name') or '--', gpu.get('vramGB') or '?'))
            set_elided('ram', '%sGB %s @ %sMHz' % (mem.get('totalGB') or '?',
                                                  mem.get('type') or '',
                                                  mem.get('speed') or '?'))
            set_elided('disk', ' / '.join('%s %sGB' % (s.get('name'), s.get('capacityGB'))
                                         for s in (info.get('storage') or [])))

    # ---------------- 运行状态：按钮高亮 / 退出恢复 ----------------
    def sync_all_states(self):
        """所有页面构建完成后，按上次运行状态一次性刷新按钮高亮与状态文案。"""
        s = self.state
        # 灯效预设
        idx = s.get('rgbPreset')
        if idx is None:
            for b in getattr(self, 'preset_buttons', []):
                set_active(b, False)
        else:
            try:
                i = int(idx)
                # 上次选中的预设若不在当前分类，自动切到它所属分类，保证高亮可见
                cat = core.RGB_PRESETS[i].get('cat')
                if (cat and cat != getattr(self, 'preset_cat', None)
                        and hasattr(self, 'rebuild_preset_buttons')):
                    self.preset_cat = cat
                    self.state['presetCat'] = cat
                    self.rebuild_preset_buttons()
                mark_active(self.preset_buttons, 'preset', i)
            except Exception:
                pass
        # 界面主题色
        for b in getattr(self, 'accent_buttons', []):
            set_active(b, b.property('accent') == self.accent)
        # 排针勾选
        zones = set(self.rgb_zones)
        for a, cb in getattr(self, 'zone_boxes', []):
            cb.blockSignals(True)
            cb.setChecked(a in zones)
            cb.blockSignals(False)
        # 动态特效
        for b in getattr(self, 'live_buttons', []):
            set_active(b, b.property('mode') == self.live_mode)
        if hasattr(self, 'effect_preview'):
            self.effect_preview.configure(
                self.live_mode, [s.get('liveColor') or '#ff3b30'],
                int(s.get('liveSpeed') or 90), int(s.get('liveLeds') or 30))
        if hasattr(self, 'live_state'):
            names = LIVE_MODE_NAMES
            self.live_state.setText('上次设置：%s  ·  启动后自动恢复' %
                                    names.get(self.live_mode, self.live_mode))
        # 风扇模式
        self.sync_fan_buttons()
        # 电源计划
        self.sync_power_buttons()
        # 场景卡片
        if hasattr(self, 'scene_grid'):
            self.rebuild_scene_cards()
            self.sync_scene_ui()
        # 刷新频率 / 历史范围
        for b in getattr(self, 'interval_buttons', []):
            set_active(b, b.property('ms') == int(self.prefs['intervalMs']))
        for b in getattr(self, 'range_buttons', []):
            set_active(b, b.property('minutes') == int(self.prefs['historyRange']))
        # 灯效页提示
        if hasattr(self, 'rgb_msg') and isinstance(s.get('rgbApplied'), dict):
            self.rgb_msg.setText('已恢复上次灯效参数；启动时会自动写回硬件。')
        if hasattr(self, 'fan_msg') and s.get('fanMode') == 'manual':
            self.fan_msg.setText('已恢复上次手动占空比 %s%%。' % s.get('fanDuty'))

    def sync_fan_buttons(self):
        """手动预设 / 智能开关 / 模式文案三者保持一致。"""
        mode = getattr(self, 'fan_mode', 'auto')
        duty = int(self.state.get('fanDuty') or 60)
        target = duty if mode == 'manual' else mode
        for b in getattr(self, 'fan_preset_buttons', []):
            set_active(b, b.property('duty') == target)
        if hasattr(self, 'fan_mode_label'):
            names = {'auto': '智能调速', 'manual': '手动占空比',
                     'default': '主板默认策略'}
            # 自定义占空比（如 75%）不在预设按钮里，用文字明确显示当前值
            extra = ('  ·  %s%%' % duty) if mode == 'manual' else ''
            self.fan_mode_label.setText('当前模式：%s%s'
                                        % (names.get(mode, mode), extra))
        if hasattr(self, 'af_enable'):
            on = bool(self.autofan.cfg.get('enabled'))
            if self.af_enable.isChecked() != on:
                self.af_enable.blockSignals(True)
                self.af_enable.setChecked(on)
                self.af_enable.blockSignals(False)
            if hasattr(self, 'af_state'):
                self.af_state.setText('智能调速已启用' if on else '智能调速已关闭')

    def sync_power_buttons(self):
        """快捷电源按钮与下拉框都反映当前生效的电源计划。

        启动瞬间后台还没读到 powercfg，先用上次保存的方案名高亮，
        避免「退出再进入」时按钮看起来没有状态。
        """
        name = str(getattr(self, '_power_name', '') or '')
        if name in ('', '读取中…', '未知'):
            name = str(self.state.get('powerName') or '')
        for b in getattr(self, 'quick_power_buttons', []):
            set_active(b, bool(name) and b.property('pname') == name)
        if hasattr(self, 'power_combo'):
            i = self.power_combo.findText(name)
            if i >= 0 and i != self.power_combo.currentIndex():
                self.power_combo.blockSignals(True)
                self.power_combo.setCurrentIndex(i)
                self.power_combo.blockSignals(False)

    def restore_runtime(self):
        """启动后把上次保存的灯效 / 风扇 / 动态特效重新写回硬件。"""
        s = self.state
        if not s.get('restoreHardware', True):
            core.log('启动恢复：用户已关闭「自动写回硬件」，仅还原界面设置')
            return
        jobs = []
        applied = s.get('rgbApplied')
        if isinstance(applied, dict):
            cfg = dict(applied)
            cfg.setdefault('zones', 'all')
            jobs.append(('ARGB 灯效', lambda c=cfg: core.apply_rgb(c)))
        if s.get('fanMode') == 'manual':
            d = int(s.get('fanDuty') or 60)
            jobs.append(('风扇 %s%%' % d, lambda v=d: core.set_fan('set', -1, v)))
        lm = s.get('liveMode')
        if lm and lm != 'off':
            cmd = {'mode': lm, 'zones': 'all',
                   'leds': int(s.get('liveLeds') or 30),
                   'brightness': int(s.get('liveBrightness') or 200),
                   'speed': int(s.get('liveSpeed') or 90),
                   'colors': [s.get('liveColor') or '#ff3b30']}
            jobs.append(('动态特效', lambda c=cmd: self.daemons.live_command(c)))
        if not jobs:
            return
        core.log('启动恢复：准备写回 %d 项硬件设置' % len(jobs))

        def _run():
            out = []
            for name, fn in jobs:
                try:
                    r = fn()
                    if isinstance(r, tuple):
                        ok = bool(r[0])
                    elif isinstance(r, dict):
                        ok = bool(r.get('ok', True))
                    else:
                        ok = bool(r)
                except Exception as e:
                    core.log('启动恢复 %s 异常: %r' % (name, e))
                    ok = False
                out.append('%s %s' % (name, '成功' if ok else '未生效'))
            return {'ok': True, 'text': ' · '.join(out)}

        def _done(r):
            txt = '已恢复上次设置：%s' % r.get('text', '')
            self.notify(txt)
            self.set_status('上次设置已恢复', 'on')
            core.log(txt)
            if hasattr(self, 'live_state') and lm and lm != 'off':
                names = LIVE_MODE_NAMES
                self.live_state.setText('当前：%s（自动恢复）' % names.get(lm, lm))
        self.bg(_run, _done)

    # ---------------- 页面 0：总览 ----------------
    def hero_line(self, name, wrap=False):
        """字段行。wrap=True 时字段名在上、值在下自动换行并完整显示（用于长型号）。"""
        w = QWidget()
        if wrap:
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(1)
            a = QLabel(name); a.setObjectName('dim')
            b = QLabel('--'); b.setObjectName('cardTitle')
            b.setWordWrap(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            v.addWidget(a); v.addWidget(b)
            return w, b
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        a = QLabel(name); a.setObjectName('dim')
        a.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        b = ElideLabel('--'); b.setObjectName('cardTitle')
        b.setWordWrap(False)          # 型号再长也只占一行，完整值由 tooltip 保留
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        b.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(a); h.addStretch(1); h.addWidget(b, 1)
        return w, b

    def build_page_0(self, lay):
        info = core.read_json(core.F_HARDWARE, {}) or {}
        cpu, gpu, mem = info.get('cpu', {}), info.get('gpu', {}), info.get('memory', {})

        # --- HERO（对齐 Web 版 .hero） ---
        hero, hv = self.card()
        row = QHBoxLayout(); row.setSpacing(14)
        left = QVBoxLayout(); left.setSpacing(6)
        eyebrow = QLabel('硬件控制台 / 系统总览')
        eyebrow.setStyleSheet('color:%s;font-size:10px;letter-spacing:3px;' % self.accent)
        self.hero_name = QLabel(str(info.get('profileName') or 'X99 电竞主机'))
        self.hero_name.setStyleSheet('color:#eef1f7;font-size:21px;font-weight:800;letter-spacing:1px;')
        self.hero_sub = QLabel('本机真实配置 · 纯 Qt 原生控制台')
        self.hero_sub.setObjectName('dim')
        # 半宽卡片里三个硬件标签改为两列换行，避免长型号被压成「处理器 …」
        tagrow = QGridLayout(); tagrow.setSpacing(5)
        self.tag_cpu = theme.tag('处理器 %s' % (cpu.get('name') or '--'))
        self.tag_gpu = theme.tag('显卡 %s' % (gpu.get('name') or '--'))
        self.tag_mem = theme.tag('内存 %sGB %s' % (mem.get('totalGB') or '--', mem.get('type') or ''))
        for i, t in enumerate((self.tag_cpu, self.tag_gpu, self.tag_mem)):
            t.setWordWrap(True)
            tagrow.addWidget(t, i // 2, i % 2)
        tagrow.setColumnStretch(0, 1); tagrow.setColumnStretch(1, 1)
        left.addWidget(eyebrow); left.addWidget(self.hero_name)
        left.addWidget(self.hero_sub); left.addLayout(tagrow)
        left.addStretch(1)
        row.addLayout(left, 3)
        right = QVBoxLayout(); right.setSpacing(5)
        online = QLabel('● 系统在线')
        online.setStyleSheet('color:#35e08a;font-size:11px;font-weight:700;')
        right.addWidget(online)
        self.hero_meta = {}
        for key, name in (('uptime', '运行时长'), ('host', '主机名称'),
                          ('power', '当前方案'), ('temps', 'CPU / GPU 温度'),
                          ('periph', '外设接入')):
            w, b = self.hero_line(name)
            self.hero_meta[key] = b
            right.addWidget(w)
        row.addLayout(right, 2)
        hv.addLayout(row)
        lay.addWidget(hero)

        # --- 三个环形仪表 + 迷你曲线 ---
        c, v = self.card('实时占用率', '处理器 / 显卡 / 内存的实时利用率与最近走势。')
        grow = QHBoxLayout(); grow.setSpacing(14)
        self.gauges, self.sparks = {}, {}
        for key, label, col in (('cpu', '处理器 / CPU', '#ff3b30'),
                                ('gpu', '显卡 / GPU', '#21d4fd'),
                                ('mem', '内存 / RAM', '#b16cff')):
            colw = QVBoxLayout(); colw.setSpacing(2)
            g = theme.Gauge(label, col); g.setMinimumHeight(100)
            sp = theme.Sparkline(col)
            self.gauges[key], self.sparks[key] = g, sp
            colw.addWidget(g); colw.addWidget(sp)
            frame = QFrame(); frame.setLayout(colw)
            grow.addWidget(frame, 1)
        v.addLayout(grow)
        lay.addWidget(c)

        # --- 实时指标卡 ---
        c0, v0 = self.card('传感器速览', '温度、频率、功耗与转速直接来自主板 Super I/O 与显卡驱动。')
        top = [self.metric_card(k, n, u, d) for k, n, u, d in [
            ('cpu_package', 'CPU 封装温度', '°C', 0), ('gpu_temp', '显卡温度', '°C', 0),
            ('mobo', '主板温度', '°C', 0), ('ctl1', '风扇占空比', '%', 0)]]
        second = [self.metric_card(k, n, u, d) for k, n, u, d in [
            ('cpu_mhz', 'CPU 频率', 'MHz', 0), ('gpu_clock', '显卡频率', 'MHz', 0),
            ('gpu_power', '显卡功耗', 'W', 1), ('fan1', '风扇 1 转速', 'RPM', 0)]]
        v0.addWidget(self.grid(top, 4)); v0.addWidget(self.grid(second, 4))
        lay.addWidget(c0)

        # --- 性能大图 + 进程前五 ---
        cp, vp = self.card('实时性能曲线', '处理器 / 显卡 / 内存利用率，最近 120 个采样点。')
        self.big_chart = theme.MultiChart()
        vp.addWidget(self.big_chart)
        lay.addWidget(cp)
        cproc, vproc = self.card('内存占用前五', '按工作集排序，PowerShell 实时采集。')
        self.proc_bars = theme.ProcessBars(self.accent)
        vproc.addWidget(self.proc_bars)
        lay.addWidget(cproc)

        # --- 温度趋势 ---
        c2, v2 = self.card('温度趋势（最近 8 分钟）')
        self.overview_chart = LineChart()
        v2.addWidget(self.overview_chart)
        lay.addWidget(c2)

        # --- 系统快照 + 快捷电源 ---
        cs, vs = self.card('系统快照')
        self.snap = {}
        for key, name in (('os', '操作系统'), ('cpu', '处理器'),
                          ('gpu', '显卡'), ('ram', '内存'), ('disk', '存储')):
            w, b = self.hero_line(name)
            self.snap[key] = b
            vs.addWidget(w)
        osi = info.get('os', {})
        self.snap['os'].setText('%s %s' % (osi.get('caption') or '--', osi.get('version') or ''))
        self.snap['cpu'].setText('%s · %s核%s线程' % (cpu.get('name') or '--',
                                                    cpu.get('cores') or '?', cpu.get('threads') or '?'))
        self.snap['gpu'].setText('%s · %sGB' % (gpu.get('name') or '--', gpu.get('vramGB') or '?'))
        self.snap['ram'].setText('%sGB %s @ %sMHz' % (mem.get('totalGB') or '?',
                                                      mem.get('type') or '', mem.get('speed') or '?'))
        self.snap['disk'].setText(' / '.join('%s %sGB' % (s.get('name'), s.get('capacityGB'))
                                            for s in (info.get('storage') or [])))
        cq, vq = self.card('快捷电源模式', '点击后立即调用 powercfg，真实生效；当前生效方案高亮显示。')
        self.quick_power = QHBoxLayout(); self.quick_power.setSpacing(7)
        self.quick_power_buttons = []
        for s in core.power_schemes():
            b = QPushButton(s.get('name', ''))
            b.setObjectName('ghost')
            b.setProperty('pname', s.get('name'))
            set_active(b, False)
            b.clicked.connect(lambda _=False, n=s.get('name'): self.do_quick_power(n))
            self.quick_power.addWidget(b)
            self.quick_power_buttons.append(b)
        self.quick_power.addStretch(1)
        vq.addLayout(self.quick_power)

        # --- 数据源状态 ---
        c3, v3 = self.card('数据源状态')
        self.ov_status = QLabel('正在读取…')
        self.ov_status.setObjectName('dim')
        self.ov_status.setWordWrap(True)
        v3.addWidget(self.ov_status)
        bstart = QPushButton('启动硬件监控（恢复实时温度与风扇控制）')
        bstart.setObjectName('primary')
        bstart.clicked.connect(self.do_start_hwmon)
        self.hwmon_btn = bstart
        v3.addWidget(self.row(bstart, stretch=True))
        self.hwmon_msg = QLabel(' ')
        self.hwmon_msg.setObjectName('hint')
        self.hwmon_msg.setWordWrap(True)
        v3.addWidget(self.hwmon_msg)
        lay.addWidget(self.grid([cs, cq, c3], 3))

    # ---------------- 页面 1：硬件档案 ----------------
    def _hw_groups(self):
        hw = core.read_json(core.F_HARDWARE, {}) or {}
        cpu, gpu, mb = hw.get('cpu', {}), hw.get('gpu', {}), hw.get('motherboard', {})
        mem, osi = hw.get('memory', {}), hw.get('os', {})
        return hw, [
            ('处理器 · CPU', [('型号', cpu.get('name')), ('厂商', cpu.get('vendor')),
                              ('核心 / 线程', '%s 核 %s 线程' % (cpu.get('cores'), cpu.get('threads'))),
                              ('基准频率', '%s MHz' % cpu.get('baseClock')),
                              ('插槽', cpu.get('socket'))]),
            ('显卡 · GPU', [('型号', gpu.get('name')), ('显存', '%s GB' % gpu.get('vramGB')),
                           ('驱动版本', gpu.get('driver')), ('分辨率', gpu.get('resolution')),
                           ('副卡', gpu.get('secondary'))]),
            ('主板 · MB', [('厂商', mb.get('manufacturer')), ('型号', mb.get('model')),
                          ('版本', mb.get('version')),
                          ('监控芯片', (hw.get('sensors') or {}).get('temperature'))]),
            ('内存 · RAM', [('容量', '%s GB' % mem.get('totalGB')), ('类型', mem.get('type')),
                           ('频率', '%s MHz' % mem.get('speed')),
                           ('模块数', len(mem.get('modules') or []))]),
            ('存储 · DISK', [('%s' % (s.get('name') or '磁盘 %s' % (i + 1)),
                             '%s GB' % s.get('capacityGB'))
                            for i, s in enumerate(hw.get('storage') or [])]),
            ('系统与外设', [('主机名称', hw.get('host')),
                           ('操作系统', '%s %s' % (osi.get('caption') or '', osi.get('build') or '')),
                           ('架构', osi.get('architecture')),
                           ('音频', hw.get('audio')),
                           ('ARGB 控制器', (hw.get('sensors') or {}).get('argb'))]),
        ]

    @staticmethod
    def _set_hw_value(label, val):
        txt = '--' if val in (None, '', 'None') else str(val)
        label.setText(txt)
        label.setToolTip(txt if txt != '--' else '')

    @staticmethod
    def _hw_time_text(ts):
        if not ts:
            return '尚未检测'
        try:
            return str(ts)[5:16]      # 12-10 20:34，避免长时间戳被卡片截断
        except Exception:
            return str(ts)

    def _hw_static_cards(self):
        """生成静态信息卡片，并登记文本标签以便换件后原地刷新。"""
        hw, groups = self._hw_groups()
        self.hw_value_labels = {}
        self.hw_detect_hint = None
        cards = []
        for title, rows in groups:
            c, v = self.card(title)
            for name, val in rows:
                if val in (None, '', 'None'):
                    continue
                # 型号 / 操作系统 / 音频等长文本改为上下两行完整换行显示，
                # 不再用 ElideLabel 中间省略（窄卡片里会把型号砍成半截）。
                wrap = name in ('型号', '操作系统', '音频', 'ARGB 控制器')
                w, b = self.hero_line(name, wrap=wrap)
                self._set_hw_value(b, val)
                self.hw_value_labels[(title, name)] = b
                v.addWidget(w)
            if title == '系统与外设':
                row = QHBoxLayout(); row.setSpacing(7)
                btn = QPushButton('重新检测硬件')
                btn.setObjectName('ghost')
                btn.setToolTip('立即用 WMI 重新读取 CPU / 主板 / 内存 / 显卡 / 存储 / 网卡；换件后自动更新')
                btn.clicked.connect(lambda _=False: self.check_hardware(False, force=True))
                hint = QLabel('最近检测：%s' % self._hw_time_text(hw.get('lastDetected')))
                hint.setObjectName('hint')
                hint.setToolTip('最近一次硬件检测：%s' % (hw.get('lastDetected') or '尚未检测'))
                row.addWidget(btn); row.addWidget(hint); row.addStretch(1)
                v.addLayout(row)
                self.hw_detect_hint = hint
            cards.append(c)
        return cards

    def _fill_hw_static(self):
        """换件后原地更新标签，不重建卡片（避免破坏卡片网格尺寸）。"""
        hw, groups = self._hw_groups()
        labels = getattr(self, 'hw_value_labels', {})
        for title, rows in groups:
            for name, val in rows:
                b = labels.get((title, name))
                if b is not None:
                    self._set_hw_value(b, val)
        if getattr(self, 'hw_detect_hint', None) is not None:
            ts = hw.get('lastDetected')
            self.hw_detect_hint.setText('最近检测：%s' % self._hw_time_text(ts))
            self.hw_detect_hint.setToolTip('最近一次硬件检测：%s' % (ts or '尚未检测'))

    def build_page_1(self, lay):
        lay.addWidget(self.grid(self._hw_static_cards(), 3))

        by_key = {k: (n, u, d) for k, n, u, d in HW_FIELDS}
        live_groups = [
            ('显卡实时状态', '来自显卡驱动与 GPU 传感器，非估算值。',
             ['gpu_temp', 'gpu_fan', 'gpu_clock', 'gpu_mem_clock',
              'gpu_power', 'gpu_util', 'gpu_vram_used', 'gpu_vram_total']),
            ('处理器实时状态', '封装 / 最高核心 / 平均温度与频率，来自主板 Super I/O。',
             ['cpu_package', 'cpu_max', 'cpu_avg', 'cpu_mhz', 'cpu_mhz_max']),
            ('主板与风扇传感器', 'NCT6779D 转速与 5 路占空比；无逐核温度时不伪造。',
             ['mobo', 'fan1', 'fan2', 'ctl1', 'ctl2', 'ctl3', 'ctl4', 'ctl5', 'superio']),
        ]
        for title, desc, keys in live_groups:
            c, v = self.card(title, desc)
            cells = [self.metric_card(k, *by_key[k]) for k in keys if k in by_key]
            v.addWidget(self.grid(cells, 5))
            lay.addWidget(c)

        c3, v3 = self.card('可用电源计划',
                           '列出本机 powercfg 已注册的全部方案；点击即调用 powercfg 切换，当前生效方案高亮。')
        pw = QWidget(); ph = QHBoxLayout(pw)
        ph.setContentsMargins(0, 0, 0, 0); ph.setSpacing(7)
        schemes = core.power_schemes()
        if not hasattr(self, 'quick_power_buttons'):
            self.quick_power_buttons = []
        if not schemes:
            empty = QLabel('未读取到电源计划，点击总览页「启动硬件监控」后重试。')
            empty.setObjectName('dim'); ph.addWidget(empty)
        else:
            for sc in schemes:
                nm = sc.get('name', '')
                b = QPushButton(nm)
                b.setObjectName('ghost'); b.setProperty('pname', nm)
                b.setToolTip('GUID：%s' % (sc.get('guid') or '--'))
                set_active(b, False)
                b.clicked.connect(lambda _=False, x=nm: self.do_quick_power(x))
                ph.addWidget(b); self.quick_power_buttons.append(b)
        ph.addStretch(1)
        v3.addWidget(pw)
        lay.addWidget(c3)

    # ---------------- 页面 2：散热 ----------------
    def build_page_2(self, lay):
        # 传感器状态：旋转风扇 + 4 项读数（对齐 Web 版 fan-card）
        c, v = self.card('传感器状态', 'LibreHardwareMonitor 读取 Super I/O / GPU；风扇动画速度跟随占空比。')
        split = QHBoxLayout(); split.setSpacing(16)
        self.fan_visual = theme.FanVisual(self.accent)
        self.fan_visual.setFixedWidth(170)
        split.addWidget(self.fan_visual)
        right = QVBoxLayout(); right.setSpacing(9)
        sens = QHBoxLayout(); sens.setSpacing(8)
        self.fan_sensors = {}
        for key, name in (('cpu', 'CPU 温度'), ('mobo', '主板温度'),
                          ('gpu', 'GPU 温度'), ('gfan', 'GPU 风扇')):
            box = QVBoxLayout(); box.setSpacing(2)
            n = QLabel(name); n.setObjectName('dim')
            val = QLabel('--'); val.setObjectName('metricVal')
            box.addWidget(n); box.addWidget(val)
            f = QFrame(); f.setObjectName('metric'); f.setLayout(box)
            sens.addWidget(f); self.fan_sensors[key] = val
        right.addLayout(sens)
        foot = QHBoxLayout()
        self.fan_superio = QLabel('Super I/O：--')
        self.fan_superio.setObjectName('hint')
        self.fan_time = QLabel('采样：--')
        self.fan_time.setObjectName('hint')
        foot.addWidget(self.fan_superio); foot.addStretch(1); foot.addWidget(self.fan_time)
        right.addLayout(foot)
        split.addLayout(right, 1)
        v.addLayout(split)
        lay.addWidget(c)

        # 手动调速：预设 + 滑块
        cm, vm = self.card('手动调速', '写入主板 NCT6779D 占空比；-1 代表全部 5 路风扇。当前模式会高亮对应按钮。')
        self.fan_mode_label = QLabel('当前模式：智能调速')
        self.fan_mode_label.setObjectName('cardTitle')
        vm.addWidget(self.fan_mode_label)
        pres = QHBoxLayout(); pres.setSpacing(7)
        self.fan_preset_buttons = []
        for label, val in (('静音 35%', 35), ('均衡 60%', 60), ('狂暴 100%', 100)):
            b = QPushButton(label); b.setObjectName('ghost')
            b.setProperty('duty', val)
            set_active(b, False)
            b.clicked.connect(lambda _=False, x=val: self.do_fan_preset(x))
            pres.addWidget(b)
            self.fan_preset_buttons.append(b)
        bdef = QPushButton('恢复默认'); bdef.setObjectName('ghost')
        bdef.setProperty('duty', 'default')
        set_active(bdef, False)
        bdef.clicked.connect(self.do_fan_default)
        pres.addWidget(bdef); pres.addStretch(1)
        self.fan_preset_buttons.append(bdef)
        vm.addLayout(pres)
        self.fan_big = QLabel('-- %'); self.fan_big.setObjectName('metricVal')
        vm.addWidget(self.fan_big)
        self.fan_slider = QSlider(Qt.Orientation.Horizontal)
        self.fan_slider.setRange(0, 100); self.fan_slider.setValue(60)
        self.fan_slider.valueChanged.connect(lambda x: self.fan_big.setText('%s %%' % x))
        vm.addWidget(self.fan_slider)
        b1 = QPushButton('应用占空比'); b1.setObjectName('primary')
        b1.clicked.connect(self.do_set_fan)
        vm.addWidget(self.row(b1, stretch=True))
        self.fan_msg = QLabel(' '); self.fan_msg.setObjectName('hint')
        vm.addWidget(self.fan_msg)
        lay.addWidget(cm)

        # 智能调速：实时状态 + 曲线图 + 预设 + 自定义点 + 日志
        c2, v2 = self.card('智能调速（闭环）',
                           '升温立即响应，降温需低 3°C 且单次最多降 20%；数据过期自动暂停。手动调速会接管并暂停智能模式。',
                           span=99, weight=1)
        self.af_enable = QCheckBox('启用智能调速')
        self.af_enable.setChecked(self.autofan.cfg['enabled'])
        self.af_enable.toggled.connect(self.do_autofan_toggle)
        v2.addWidget(self.af_enable)
        self.af_curve = QComboBox()
        for key, val in core.CURVES.items():
            self.af_curve.addItem(val['name'], key)
        self.af_curve.addItem('自定义', 'custom')
        self.af_curve.setCurrentIndex(max(0, self.af_curve.findData(self.autofan.cfg['curve'])))
        self.af_curve.currentIndexChanged.connect(self.do_autofan_change)
        self.af_source = QComboBox()
        for key, name in core.SOURCES.items():
            self.af_source.addItem(name, key)
        self.af_source.setCurrentIndex(max(0, self.af_source.findData(self.autofan.cfg['source'])))
        self.af_source.currentIndexChanged.connect(self.do_autofan_change)
        self.af_interval = QSpinBox(); self.af_interval.setRange(2, 30)
        self.af_interval.setValue(int(self.autofan.cfg['intervalMs'] / 1000))
        self.af_interval.setSuffix(' 秒')
        self.af_interval.valueChanged.connect(self.do_autofan_change)
        v2.addWidget(self.row(QLabel('曲线'), self.af_curve, QLabel('温度源'), self.af_source,
                              QLabel('间隔'), self.af_interval, stretch=True))

        live = QHBoxLayout(); live.setSpacing(8)
        self.auto_live = {}
        for key, name in (('temp', '当前温度'), ('target', '目标占空比'), ('last', '最近动作')):
            box = QVBoxLayout(); box.setSpacing(2)
            n = QLabel(name); n.setObjectName('dim')
            val = QLabel('--'); val.setObjectName('metricVal')
            box.addWidget(n); box.addWidget(val)
            f = QFrame(); f.setObjectName('metric'); f.setLayout(box)
            live.addWidget(f); self.auto_live[key] = val
        v2.addLayout(live)
        self.af_state = QLabel('等待首次调速…')
        self.af_state.setObjectName('cardTitle'); self.af_state.setWordWrap(True)
        v2.addWidget(self.af_state)

        cchips = QHBoxLayout(); cchips.setSpacing(7)
        self.curve_buttons = []
        for key, label in (('silent', '静音'), ('balanced', '均衡'),
                           ('performance', '性能'), ('custom', '自定义')):
            b = theme.chip(label, key == self.autofan.cfg['curve'])
            b.setProperty('curve', key)
            b.clicked.connect(lambda _=False, k=key: self.do_curve_pick(k))
            cchips.addWidget(b); self.curve_buttons.append(b)
        cchips.addStretch(1)
        v2.addLayout(cchips)
        self.curve_chart = theme.CurveChart(self.accent)
        self.curve_chart.set_points(self.autofan.points())
        v2.addWidget(self.curve_chart)

        self.custom_box = QWidget()
        cbl = QVBoxLayout(self.custom_box)
        cbl.setContentsMargins(0, 0, 0, 0); cbl.setSpacing(5)
        note = QLabel('拖动每个温度点的目标占空比，曲线实时重绘并写入配置。')
        note.setObjectName('hint'); cbl.addWidget(note)
        self.custom_sliders = []
        for temp, duty in (self.autofan.cfg.get('custom') or
                           [[35, 20], [50, 35], [65, 60], [80, 100]]):
            row = QHBoxLayout()
            lab = QLabel('%s°C' % temp); lab.setObjectName('dim'); lab.setFixedWidth(44)
            sl = QSlider(Qt.Orientation.Horizontal); sl.setRange(20, 100); sl.setValue(int(duty))
            val = QLabel('%s%%' % duty); val.setObjectName('dim'); val.setFixedWidth(38)
            sl.valueChanged.connect(lambda x, l=val: l.setText('%s%%' % x))
            sl.valueChanged.connect(self.do_custom_point)
            row.addWidget(lab); row.addWidget(sl, 1); row.addWidget(val)
            cbl.addLayout(row); self.custom_sliders.append((int(temp), sl))
        self.custom_box.setVisible(self.autofan.cfg['curve'] == 'custom')
        v2.addWidget(self.custom_box)

        loghead = QLabel('最近动作'); loghead.setObjectName('cardTitle')
        v2.addWidget(loghead)
        self.auto_log = QListWidget()
        self.auto_log.setMinimumHeight(48)
        self.auto_log.setMaximumHeight(76)
        v2.addWidget(self.auto_log)
        lay.addWidget(c2)

        c3, v3 = self.card('5 路风扇控制值')
        self.fan_ctls = QLabel('--'); self.fan_ctls.setObjectName('dim')
        v3.addWidget(self.fan_ctls)
        v3.addWidget(self.grid([self.metric_card('ctl%d' % (i + 1), '风扇 %d 占空比' % (i + 1), '%', 0)
                                for i in range(5)], 5))
        lay.addWidget(c3)

        c4, v4 = self.card('数据来源')
        note = QLabel('CPU 封装 / 主板 / GPU 温度、风扇 RPM：LibreHardwareMonitor 读取 Super I/O 与 GPU 传感器。\n'
                      '风扇占空比：通过 X99 硬件监控的本地命令通道写入 NCT6779D，非模拟数据。\n'
                      '需要 X99硬件监控.exe 在后台运行；若未运行，读数会标记为过期。')
        note.setObjectName('dim'); note.setWordWrap(True)
        v4.addWidget(note)
        lay.addWidget(c4)

    # ---------------- 页面 3：灯效 ----------------
    def pick_preset_cat(self, key):
        self.preset_cat = key
        self.state['presetCat'] = key
        core.save_state({'presetCat': key})
        self.rebuild_preset_buttons()

    def rebuild_preset_buttons(self):
        """按分类重建预设按钮；按钮携带的是全局索引，兼容已保存的 rgbPreset。"""
        while self.preset_host_lay.count():
            it = self.preset_host_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
        self.preset_buttons = []
        cat = getattr(self, 'preset_cat', 'classic')
        idxs = [i for i, p in enumerate(core.RGB_PRESETS)
                if p.get('cat') == cat]
        cur = self.state.get('rgbPreset')
        btns = []
        for i in idxs:
            p = core.RGB_PRESETS[i]
            b = QPushButton('%s\n%s' % (p['name'], p['desc']))
            b.setObjectName('preset'); b.setProperty('preset', i)
            set_active(b, cur == i)
            b.clicked.connect(lambda _=False, idx=i: self.pick_preset(idx))
            btns.append(b); self.preset_buttons.append(b)
        if btns:
            self.preset_host_lay.addWidget(self.grid(btns, 5))
        if hasattr(self, 'preset_count'):
            self.preset_count.setText('%d 组灯效' % len(btns))
        for b in getattr(self, 'preset_cat_buttons', []):
            set_active(b, b.property('cat') == cat)

    def build_page_3(self, lay):
        c, v = self.card('灯效库', '%d 组参数化灯效，按场景分类浏览；点击载入参数后按「写入硬件」生效。协议：JIGUANG ARGB V2 (HID 1A86:E30B)，全部使用固件真实模式。' % len(core.RGB_PRESETS), span=99)
        self.preset_cat = self.state.get('presetCat') or 'classic'
        self.preset_cat_buttons = []
        catw = QWidget(); cath = QHBoxLayout(catw)
        cath.setContentsMargins(0, 0, 0, 0); cath.setSpacing(6)
        for key, label in core.RGB_PRESET_CATS:
            b = QPushButton(label)
            b.setObjectName('chip'); b.setProperty('cat', key)
            set_active(b, key == self.preset_cat)
            b.clicked.connect(lambda _=False, k=key: self.pick_preset_cat(k))
            cath.addWidget(b); self.preset_cat_buttons.append(b)
        cath.addStretch(1)
        self.preset_count = QLabel(''); self.preset_count.setObjectName('hint')
        cath.addWidget(self.preset_count)
        v.addWidget(catw)
        self.preset_host = QWidget()
        self.preset_host_lay = QVBoxLayout(self.preset_host)
        self.preset_host_lay.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.preset_host)
        self.preset_buttons = []
        self.rebuild_preset_buttons()
        lay.addWidget(c)

        # 灯珠预览与界面主题合并为一张卡，和硬件参数并排，页面无需滚动
        c2, v2 = self.card('灯珠预览 / 界面主题',
                           '光点按当前颜色 / 速度 / 方向模拟滚动（不写入硬件）；下方按钮只改变控制台配色。')
        self.ledstrip = LedStrip()
        v2.addWidget(self.ledstrip)
        sw = QHBoxLayout(); sw.setSpacing(8)
        self.accent_buttons = []
        for col, name in theme.ACCENTS:
            b = QPushButton('■  ' + name)
            b.setObjectName('ghost')
            b.setProperty('accent', col)
            b.setStyleSheet(
                'QPushButton{color:%s;border-color:%s;}'
                'QPushButton[active="true"]{background:%s;color:#fff;border-color:%s;}'
                % (col, col, col, col))
            set_active(b, False)
            b.clicked.connect(lambda _=False, x=col: self.do_accent(x))
            sw.addWidget(b); self.accent_buttons.append(b)
        sw.addStretch(1)
        v2.addLayout(sw)

        c3, v3 = self.card('硬件参数', '主板 ARGB 控制器共 20 种硬件效果；速度、亮度、灯珠数与方向均直接下发。')
        self.rgb_mode = QComboBox()
        for mode, name in core.RGB_MODES:
            self.rgb_mode.addItem('%s（模式 %s）' % (name, mode), mode)
        self.rgb_mode.currentIndexChanged.connect(self.on_rgb_mode)
        v3.addWidget(self.row(QLabel('效果模式'), self.rgb_mode, stretch=True))
        self.color_buttons = []
        crow = QWidget(); ch = QHBoxLayout(crow)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.addWidget(QLabel('主色 / 辅色 1 / 辅色 2'))
        for i in range(3):
            b = QPushButton(' '); b.setObjectName('colorBtn'); b.setFixedWidth(56)
            b.clicked.connect(lambda _=False, idx=i: self.pick_color(idx))
            self.color_buttons.append(b); ch.addWidget(b)
        ch.addStretch(1)
        v3.addWidget(crow)

        self.rgb_vals = {}
        self.rgb_speed = QSlider(Qt.Orientation.Horizontal); self.rgb_speed.setRange(0, 255)
        self.rgb_bright = QSlider(Qt.Orientation.Horizontal); self.rgb_bright.setRange(0, 255)
        self.rgb_leds = QSlider(Qt.Orientation.Horizontal); self.rgb_leds.setRange(1, 100)
        for key, lab, sl in (('speed', '速度', self.rgb_speed),
                             ('brightness', '亮度', self.rgb_bright),
                             ('leds', '灯珠数', self.rgb_leds)):
            val = QLabel('--'); val.setObjectName('dim'); val.setFixedWidth(42)
            self.rgb_vals[key] = val
            sl.valueChanged.connect(self.on_rgb_param)
            v3.addWidget(self.row(QLabel(lab), sl, val))
        self.rgb_dir = QComboBox()
        self.rgb_dir.addItem('向右', 0); self.rgb_dir.addItem('向左', 1)
        self.rgb_dir.currentIndexChanged.connect(self.on_rgb_param)
        self.rgb_param_label = QLabel(''); self.rgb_param_label.setObjectName('hint')
        v3.addWidget(self.row(QLabel('跑动方向'), self.rgb_dir, self.rgb_param_label, stretch=True))

        self.zone_boxes = []
        zw = QWidget(); zh = QHBoxLayout(zw)
        zh.setContentsMargins(0, 0, 0, 0)
        zh.addWidget(QLabel('排针'))
        for a in core.RGB_ZONES:
            cb = QCheckBox(core.RGB_ZONE_NAMES[a])
            cb.setChecked(a in set(self.rgb_zones))
            cb.stateChanged.connect(self.on_zone_change)
            self.zone_boxes.append((a, cb)); zh.addWidget(cb)
        zh.addStretch(1)
        v3.addWidget(zw)
        bapply = QPushButton('应用到所选排针'); bapply.setObjectName('primary')
        bapply.clicked.connect(self.do_apply_rgb)
        boff = QPushButton('全部关灯'); boff.setObjectName('ghost')
        boff.clicked.connect(self.do_rgb_off)
        v3.addWidget(self.row(bapply, boff, stretch=True))
        self.rgb_msg = QLabel(' '); self.rgb_msg.setObjectName('hint')
        v3.addWidget(self.rgb_msg)
        lay.addWidget(c3)

        lay.addWidget(c2)
        self.sync_rgb_ui()

    # ---------------- 页面 4：动态特效 ----------------
    def build_page_4(self, lay):
        c, v = self.card('逐灯珠动态特效',
                         '通过 CDC 串口 Direct Mode 逐颗写入颜色。守护进程 live_rgb.py 由客户端自行拉起，不经过 Web 服务。')
        self.live_buttons = []
        bw = QWidget()
        bh = QHBoxLayout(bw)
        bh.setContentsMargins(0, 0, 0, 0)
        for mode, label in (('off', '关闭 / 恢复硬件灯效'), ('audio', '音乐律动'), ('screen', '屏幕取色')):
            b = QPushButton(label)
            b.setObjectName('ghost')
            b.setProperty('mode', mode)
            set_active(b, mode == self.live_mode)
            b.clicked.connect(lambda _=False, m=mode: self.do_live(m))
            self.live_buttons.append(b)
            bh.addWidget(b)
        bh.addStretch(1)
        v.addWidget(bw)
        # 开源社区经典软件效果：OpenRGB Effects / WS2812FX / FastLED
        fx = QWidget(); fg = QGridLayout(fx)
        fg.setContentsMargins(0, 0, 0, 0); fg.setSpacing(7)
        for j, m in enumerate(LIVE_EFFECT_MODES):
            b = QPushButton(LIVE_MODE_NAMES[m])
            b.setObjectName('ghost'); b.setProperty('mode', m)
            b.setToolTip('Direct Mode 逐帧生成 · 无需音频 / 屏幕采样')
            set_active(b, m == self.live_mode)
            b.clicked.connect(lambda _=False, x=m: self.do_live(x))
            self.live_buttons.append(b)
            fg.addWidget(b, j // 4, j % 4)
        v.addWidget(fx)
        self.live_leds = QSpinBox()
        self.live_leds.setRange(1, 60)
        self.live_leds.setValue(int(self.state.get('liveLeds') or 30))
        self.live_bright = QSpinBox()
        self.live_bright.setRange(0, 255)
        self.live_bright.setValue(int(self.state.get('liveBrightness') or 200))
        self.live_color_btn = QPushButton(' ')
        self.live_color_btn.setObjectName('colorBtn')
        self.live_color_btn.setFixedWidth(56)
        self.live_color_btn.clicked.connect(self.pick_live_color)
        self.live_color = self.state.get('liveColor') or '#ff3b30'
        self.live_color_btn.setStyleSheet(
            'background:%s;border:1px solid #2b3040;border-radius:5px;' % self.live_color)
        self.live_speed = QSpinBox()
        self.live_speed.setRange(0, 255)
        self.live_speed.setValue(int(self.state.get('liveSpeed') or 90))
        self.live_speed.valueChanged.connect(self.on_live_param)
        v.addWidget(self.row(QLabel('灯珠数'), self.live_leds, QLabel('亮度'), self.live_bright,
                             QLabel('速度'), self.live_speed,
                             QLabel('律动基色'), self.live_color_btn, stretch=True))
        names = LIVE_MODE_NAMES
        self.live_state = QLabel('当前：%s（上次设置）' % names.get(self.live_mode, self.live_mode))
        self.live_state.setObjectName('cardTitle')
        v.addWidget(self.live_state)
        lay.addWidget(c)

        c2, v2 = self.card('效果说明')
        d = QLabel('音乐律动：WASAPI 环回采集系统声音，低频能量映射为亮度与色彩扩散。\n'
                   '屏幕取色：GDI 抓屏缩放到网格取主色，映射到每颗灯珠。\n'
                   '软件灯效：彗星 / 烈焰 / 繁星 / 跑马 / 彩虹 / 呼吸 / 火花 / 波浪 共 8 组，'
                   '由 CDC Direct Mode 逐帧计算生成，灵感来自 OpenRGB Effects 与 WS2812FX / FastLED 开源效果集；'
                   '基色、速度、亮度与灯珠数均参与运算，真实下发到 5 路排针。\n'
                   '关闭后自动把 5 路排针恢复为静态硬件灯效，避免灯珠保持最后一帧颜色。')
        d.setObjectName('dim')
        d.setWordWrap(True)
        v2.addWidget(d)
        lay.addWidget(c2)

        c3, v3 = self.card('实时效果预览',
                           '按上方所选特效逐帧模拟灯珠颜色（与写入硬件的是同一套算法），仅界面预览、不下发；页面隐藏时自动停表。',
                           span=99)
        self.effect_preview = EffectPreview(self.accent)
        v3.addWidget(self.effect_preview)
        lay.addWidget(c3)

    # ---------------- 页面 5：场景 ----------------
    def build_page_5(self, lay):
        c, v = self.card('场景联动', '点选卡片即同时切换电源计划、智能风扇曲线与 ARGB 灯效；内置场景与自定义场景均可一键应用。', span=99, weight=2)
        self.scene_active = QLabel('当前激活：无')
        self.scene_active.setObjectName('cardTitle')
        v.addWidget(self.scene_active)
        self.scene_grid = QGridLayout()
        self.scene_grid.setSpacing(10)
        v.addLayout(self.scene_grid)
        bclear = QPushButton('清除激活状态'); bclear.setObjectName('ghost')
        bclear.clicked.connect(self.do_scene_clear)
        v.addWidget(self.row(bclear, stretch=True))
        self.scene_msg = QLabel(' ')
        self.scene_msg.setObjectName('hint'); self.scene_msg.setWordWrap(True)
        v.addWidget(self.scene_msg)
        lay.addWidget(c)

        ce, ve = self.card('自定义场景', '填写名称与三项策略后保存；点卡片即可生效，内置场景不可删除。', span=99)
        form = QGridLayout(); form.setSpacing(9)
        self.scene_name = QLineEdit(); self.scene_name.setPlaceholderText('例如：观影')
        self.scene_name.setMaxLength(16)
        self.scene_power = QComboBox()
        self.scene_power.addItem('保持不变', '')
        for s in core.power_schemes():
            self.scene_power.addItem(s.get('name', ''), s.get('name', ''))
        self.scene_fan = QComboBox()
        for key, val in core.CURVES.items():
            self.scene_fan.addItem(val['name'], key)
        self.scene_rgb = QComboBox()
        for p in core.RGB_PRESETS:
            self.scene_rgb.addItem(p['name'], p['mode'])
        self.scene_rgb.addItem('关闭灯效', 16)
        for i, (lab, w) in enumerate((
                ('名称', self.scene_name), ('电源模式', self.scene_power),
                ('风扇模式', self.scene_fan), ('灯效', self.scene_rgb))):
            form.addWidget(QLabel(lab), i, 0)
            form.addWidget(w, i, 1)
        ve.addLayout(form)
        bsave = QPushButton('保存自定义场景'); bsave.setObjectName('primary')
        bsave.clicked.connect(self.do_scene_save)
        self.scene_del = QComboBox()
        self.scene_del.setMinimumWidth(130)
        bdel = QPushButton('删除选中自定义场景'); bdel.setObjectName('ghost')
        bdel.clicked.connect(self.do_scene_delete)
        ve.addWidget(self.row(bsave, self.scene_del, bdel, stretch=True))
        lay.addWidget(ce)

        self.scene_sel = None
        self.rebuild_scene_cards()
        self.sync_scene_ui()

    def rebuild_scene_cards(self):
        while self.scene_grid.count():
            item = self.scene_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        for i, s in enumerate(self.scenes.scenes):
            sid = s.get('id')
            b = QPushButton('%s   %s\n%s' % (s.get('icon', '★'), s.get('name'), s.get('desc', '')))
            b.setObjectName('sceneCard')
            b.setProperty('active', 'true' if self.scenes.active == sid else 'false')
            b.setMinimumHeight(64)
            b.clicked.connect(lambda _=False, x=sid: self.do_scene_select(x))
            self.scene_grid.addWidget(b, i // 2, i % 2)
        self.scene_del.clear()
        custom = self.scenes.custom()
        for s in custom:
            self.scene_del.addItem(s.get('name'), s.get('id'))
        if not custom:
            self.scene_del.addItem('（暂无自定义场景）', '')

    def do_scene_select(self, sid):
        self.scene_sel = sid
        s = next((x for x in self.scenes.scenes if x.get('id') == sid), None)
        if not s:
            return
        self.scene_name.setText(s.get('name', ''))
        p = self.scene_power.findData(s.get('power') or '')
        self.scene_power.setCurrentIndex(max(0, p))
        f = self.scene_fan.findData((s.get('autoFan') or {}).get('curve', 'balanced'))
        self.scene_fan.setCurrentIndex(max(0, f))
        r = self.scene_rgb.findData((s.get('rgb') or {}).get('mode', 27))
        self.scene_rgb.setCurrentIndex(max(0, r))
        idx = self.scene_del.findData(sid)
        if idx >= 0:
            self.scene_del.setCurrentIndex(idx)
        if s.get('builtin'):
            self.scene_msg.setText('已选中内置场景「%s」，可直接应用；如需自己的组合请修改名称后保存。' % s.get('name'))
        else:
            self.scene_msg.setText('已选中自定义场景「%s」，修改后点「保存自定义场景」覆盖。' % s.get('name'))
        self.do_scene(sid)

    # ---------------- 页面 6：外设 ----------------
    def build_page_6(self, lay):
        self._bat_building = True
        cb, vb = self.card('无线设备电量',
                           '接入 Wireless-Device-Battery-Monitor 官方只读引擎（--list）；无需厂商软件，不驻留托盘。',
                           span=99, weight=1)
        self.bat_status = QLabel('正在检测电量引擎…')
        self.bat_status.setObjectName('dim'); self.bat_status.setWordWrap(True)
        vb.addWidget(self.bat_status)

        self.bat_stats = {}
        cells = []
        for k, n in (('total', '设备总数'), ('lowest', '最低电量'),
                     ('low', '低电量'), ('charging', '充电中')):
            f = QFrame(); f.setObjectName('metric')
            fh = QHBoxLayout(f); fh.setContentsMargins(7, 3, 7, 3); fh.setSpacing(5)
            lab = QLabel(n); lab.setObjectName('metricName')
            val = QLabel('--'); val.setObjectName('metricVal')
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            fh.addWidget(lab); fh.addStretch(1); fh.addWidget(val)
            self.bat_stats[k] = val; cells.append(f)
        vb.addWidget(self.grid(cells, 4))

        self.bat_grid = QGridLayout()
        self.bat_grid.setSpacing(6)
        box = QWidget(); box.setLayout(self.bat_grid)
        vb.addWidget(box)

        br = QPushButton('立即刷新'); br.setObjectName('primary')
        br.clicked.connect(lambda: self.refresh_battery(True))
        bi = QPushButton('安装 / 更新引擎'); bi.setObjectName('ghost')
        bi.clicked.connect(self.do_battery_install)
        bd = QPushButton('查看 HID 集合'); bd.setObjectName('ghost')
        bd.clicked.connect(self.do_battery_dump)
        vb.addWidget(self.row(br, bi, bd, stretch=True))

        self.bat_auto = QCheckBox('自动刷新（每 %s 秒）' % self.bat_cfg['intervalSec'])
        self.bat_auto.setChecked(bool(self.bat_cfg.get('enabled', True)))
        self.bat_auto.toggled.connect(self.do_battery_cfg)
        self.bat_warn = QCheckBox('低电量提醒')
        self.bat_warn.setChecked(bool(self.bat_cfg.get('warn', True)))
        self.bat_warn.toggled.connect(self.do_battery_cfg)
        self.bat_threshold = QSpinBox()
        self.bat_threshold.setRange(5, 40)
        self.bat_threshold.setValue(int(self.bat_cfg.get('lowThreshold', 15)))
        self.bat_threshold.setSuffix(' %')
        self.bat_threshold.valueChanged.connect(self.do_battery_cfg)
        th = QLabel('阈值'); th.setObjectName('dim')
        vb.addWidget(self.row(self.bat_auto, th, self.bat_threshold,
                              self.bat_warn, stretch=True))

        src = QLabel('WirelessBattery v%s（%s）· 只读 / 不驻留 / 不写注册表 / 不伪造读数。'
                     % (bat.VERSION, bat.LICENSE))
        src.setObjectName('hint'); src.setWordWrap(True)
        vb.addWidget(src)
        lay.addWidget(cb)
        self._bat_building = False
        self.render_battery_cards()

        c, v = self.card('实时输入统计', 'Windows Raw Input 实时统计；隐私开关可随时暂停采集。')
        self.periph_privacy = QCheckBox('启用输入统计')
        self.periph_privacy.setChecked(True)
        self.periph_privacy.toggled.connect(self.do_privacy)
        v.addWidget(self.periph_privacy)
        keys = [('keys', '按键总数'), ('kpm', '按键 / 分'), ('clicks', '点击总数'),
                ('cpm', '点击 / 分'), ('wheel', '滚轮'), ('moveRaw', '鼠标移动量'),
                ('ponline', '在线设备'), ('sessionSec', '会话时长')]
        cells = []
        for k, n in keys:
            f = QFrame(); f.setObjectName('metric')
            fv = QVBoxLayout(f); fv.setContentsMargins(7, 4, 7, 4)
            lab = QLabel(n); lab.setObjectName('metricName')
            val = QLabel('--'); val.setObjectName('metricVal')
            fv.addWidget(lab); fv.addWidget(val)
            self.P[k] = val; cells.append(f)
        v.addWidget(self.grid(cells, 4))
        self.activity_chart = theme.ActivityChart(self.accent)
        self.activity_chart.setFixedHeight(54)
        v.addWidget(self.activity_chart)
        locks = QHBoxLayout(); locks.setSpacing(7)
        self.lock_labels = {}
        for key, name in (('caps', 'Caps Lock'), ('num', 'Num Lock'), ('scroll', 'Scroll Lock')):
            l = theme.tag('%s：--' % name)
            self.lock_labels[key] = l
            locks.addWidget(l)
        b1 = QPushButton('清空热力图'); b1.setObjectName('ghost')
        b1.clicked.connect(lambda: self.do_periph('clear'))
        b2 = QPushButton('统计归零'); b2.setObjectName('ghost')
        b2.clicked.connect(lambda: self.do_periph('reset'))
        locks.addWidget(b1); locks.addWidget(b2)
        locks.addStretch(1)
        v.addLayout(locks)
        lay.addWidget(c)

        c2, v2 = self.card('已识别设备', '仅展示 HID/PnP 可核实的真实信息；无公开协议的设备不伪造电量或灯效数据。')
        self.periph_table = QTableWidget(0, 4)
        self.periph_table.setHorizontalHeaderLabels(['设备', 'VID:PID', '类型', '状态'])
        self.periph_table.horizontalHeader().setStretchLastSection(True)
        self.periph_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.periph_table.setMinimumHeight(54)
        v2.addWidget(self.periph_table)
        self.periph_note = QLabel(' ')
        self.periph_note.setObjectName('hint'); self.periph_note.setWordWrap(True)
        v2.addWidget(self.periph_note)
        self.periph_notes = QLabel(
            '仅统计次数与键位频次，不记录按键顺序 / 文本内容 / 不上传；数据仅存本机。'
            '电量与灯效 / DPI 无公开协议时保持为空，不伪造读数、不盲写私有报文。')
        self.periph_notes.setObjectName('hint'); self.periph_notes.setWordWrap(True)
        v2.addWidget(self.periph_notes)
        lay.addWidget(c2)

        c3, v3 = self.card('键盘热力图', '颜色越红表示按键频次越高（88 键布局，含导航键与方向键区）。')
        self.heatmap = Heatmap()
        v3.addWidget(self.heatmap)

        csrc, vsrc = self.card('输入来源归因', '按 HID 设备实例归因按键 / 点击 / 移动量。')
        self.source_list = QListWidget(); self.source_list.setMaximumHeight(48)
        vsrc.addWidget(self.source_list)
        cev, vev = self.card('设备事件', '守护进程记录的连接、断开与采集状态变化。')
        self.event_list = QListWidget(); self.event_list.setMaximumHeight(48)
        vev.addWidget(self.event_list)
        lay.addWidget(self.grid([c3, csrc, cev], 3))

    # ---------------- 页面 7：历史 ----------------
    def build_page_7(self, lay):
        c, v = self.card('温度历史', '每 2 秒采样一次，可按 1 小时 / 6 小时 / 24 小时查看；处理器 / 显卡 / 主板三条曲线。')
        rw = QHBoxLayout(); rw.setSpacing(7)
        self.range_buttons = []
        for minutes, label in ((60, '1 小时'), (360, '6 小时'), (1440, '24 小时')):
            b = theme.chip(label, int(self.prefs['historyRange']) == minutes)
            b.setProperty('minutes', minutes)
            b.clicked.connect(lambda _=False, m=minutes: self.do_history_range(m))
            rw.addWidget(b); self.range_buttons.append(b)
        rw.addStretch(1)
        v.addLayout(rw)
        self.hist_chart = LineChart()
        v.addWidget(self.hist_chart)
        legend = QLabel('■ 处理器   ■ 显卡   ■ 主板')
        legend.setObjectName('hint')
        v.addWidget(legend)
        lay.addWidget(c)

        c2, v2 = self.card('超温警报', '温度达到阈值并持续指定秒数后记录；同级别 2 分钟内不重复。')
        cfg = self.history.config
        self.alert_enabled = QCheckBox('启用警报')
        self.alert_enabled.setChecked(bool(cfg.get('enabled', True)))
        v2.addWidget(self.alert_enabled)
        self.alert_source = QComboBox()
        for key, name in core.History.SOURCE_NAMES.items():
            self.alert_source.addItem(name, key)
        self.alert_source.setCurrentIndex(max(0, self.alert_source.findData(cfg.get('source', 'cpu_package'))))
        v2.addWidget(self.row(QLabel('温度来源'), self.alert_source, stretch=True))
        self.alert_threshold = QSlider(Qt.Orientation.Horizontal)
        self.alert_threshold.setRange(40, 120)
        self.alert_threshold.setValue(int(cfg.get('threshold', 80)))
        self.alert_threshold_label = QLabel('%s °C' % cfg.get('threshold', 80))
        self.alert_threshold_label.setObjectName('dim')
        self.alert_threshold.valueChanged.connect(
            lambda x: self.alert_threshold_label.setText('%s °C' % x))
        v2.addWidget(self.row(QLabel('报警阈值'), self.alert_threshold,
                              self.alert_threshold_label))
        self.alert_duration = QSlider(Qt.Orientation.Horizontal)
        self.alert_duration.setRange(0, 60)
        self.alert_duration.setValue(int(cfg.get('durationSec', 10)))
        self.alert_duration_label = QLabel('%s 秒' % cfg.get('durationSec', 10))
        self.alert_duration_label.setObjectName('dim')
        self.alert_duration.valueChanged.connect(
            lambda x: self.alert_duration_label.setText('%s 秒' % x))
        v2.addWidget(self.row(QLabel('持续时间'), self.alert_duration,
                              self.alert_duration_label))
        self.alert_fan = QCheckBox('触发时风扇全速（写入 NCT6779D 100%）')
        self.alert_fan.setChecked(bool(cfg.get('autoFan', False)))
        v2.addWidget(self.alert_fan)
        bsave = QPushButton('保存警报设置'); bsave.setObjectName('primary')
        bsave.clicked.connect(self.do_alert_save)
        bclear = QPushButton('清空历史与警报'); bclear.setObjectName('ghost')
        bclear.clicked.connect(self.do_history_clear)
        v2.addWidget(self.row(bsave, bclear, stretch=True))
        self.alert_count = QLabel('0 条'); self.alert_count.setObjectName('dim')
        v2.addWidget(self.alert_count)
        self.alert_list = QListWidget()
        self.alert_list.setMinimumHeight(84)
        self.alert_list.setMaximumHeight(170)
        v2.addWidget(self.alert_list)
        lay.addWidget(c2)

    # ---------------- 页面 8：系统 ----------------
    def build_page_8(self, lay):
        # 网络流量
        cn, vn = self.card('网络流量', '全部网卡合计，PowerShell 性能计数器每 10 秒采样。')
        stats = QHBoxLayout(); stats.setSpacing(12)
        self.net_rx = QLabel('--'); self.net_rx.setObjectName('metricVal')
        self.net_tx = QLabel('--'); self.net_tx.setObjectName('metricVal')
        for name, lab in (('下行', self.net_rx), ('上行', self.net_tx)):
            box = QVBoxLayout(); box.setSpacing(2)
            n = QLabel(name); n.setObjectName('dim')
            box.addWidget(n); box.addWidget(lab)
            f = QFrame(); f.setObjectName('metric'); f.setLayout(box)
            stats.addWidget(f)
        vn.addLayout(stats)
        self.net_chart = theme.NetChart()
        vn.addWidget(self.net_chart)
        # 磁盘读写
        cd, vd = self.card('磁盘读写', '物理磁盘合计速率与每块磁盘的状态。')
        dstats = QHBoxLayout(); dstats.setSpacing(12)
        self.disk_r = QLabel('--'); self.disk_r.setObjectName('metricVal')
        self.disk_w = QLabel('--'); self.disk_w.setObjectName('metricVal')
        for name, lab in (('读取', self.disk_r), ('写入', self.disk_w)):
            box = QVBoxLayout(); box.setSpacing(2)
            n = QLabel(name); n.setObjectName('dim')
            box.addWidget(n); box.addWidget(lab)
            f = QFrame(); f.setObjectName('metric'); f.setLayout(box)
            dstats.addWidget(f)
        vd.addLayout(dstats)
        self.disk_table = QTableWidget(0, 4)
        self.disk_table.setHorizontalHeaderLabels(['磁盘', '介质', '容量', '健康'])
        self.disk_table.horizontalHeader().setStretchLastSection(True)
        self.disk_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.disk_table.setMinimumHeight(72)
        vd.addWidget(self.disk_table)
        lay.addWidget(self.grid([cn, cd], 2))

        c, v = self.card('电源计划')
        self.power_combo = QComboBox()
        for s in core.power_schemes():
            self.power_combo.addItem(s.get('name'), s.get('guid'))
        self.power_combo.setCurrentIndex(0)
        self.power_now = QLabel('当前：读取中…'); self.power_now.setObjectName('dim')
        b = QPushButton('应用电源计划'); b.setObjectName('primary')
        b.clicked.connect(self.do_power)
        v.addWidget(self.row(QLabel('选择'), self.power_combo, b, stretch=True))
        v.addWidget(self.power_now)
        lay.addWidget(c)

        c2, v2 = self.card('状态栏与客户端行为',
                           '监控信息已全部集成到系统状态栏（任务栏通知区）图标，不再依赖桌面浮动窗口。')
        dyn = bool(self.settings.value('tray_dynamic', True, type=bool))
        tip = bool(self.settings.value('tray_tooltip', True, type=bool))
        metric = str(self.settings.value('tray_metric', 'cpu_temp') or 'cpu_temp')
        mr = QHBoxLayout(); mr.setSpacing(7)
        mr.addWidget(QLabel('状态栏图标显示'))
        self.tray_metric_combo = QComboBox()
        self.tray_metric_combo.setStyleSheet(
            'QComboBox{background:#171c26;border:1px solid #3a4356;border-radius:5px;'
            'color:#e9ecf4;padding:4px 9px;min-width:160px;font-size:11px;}'
            'QComboBox:hover{border-color:#5a657c;}'
            'QComboBox::drop-down{border:none;width:20px;}'
            'QComboBox::down-arrow{image:none;border-left:4px solid transparent;'
            'border-right:4px solid transparent;border-top:5px solid #9aa4b8;'
            'margin-right:8px;}'
            'QComboBox QAbstractItemView{background:#171c26;color:#e9ecf4;'
            'selection-background-color:#2b3344;border:1px solid #3a4356;}')
        for k, name in traymod.METRICS:
            self.tray_metric_combo.addItem(name, k)
        mi = self.tray_metric_combo.findData(metric)
        self.tray_metric_combo.setCurrentIndex(max(0, mi))
        self.tray_metric_combo.currentIndexChanged.connect(self.do_tray_metric)
        mr.addWidget(self.tray_metric_combo, 1)
        v2.addLayout(mr)
        self.tray_dyn_chk = QCheckBox('图标显示实时数值（关闭则只显示品牌图标）')
        self.tray_dyn_chk.setChecked(dyn)
        self.tray_dyn_chk.toggled.connect(self.do_tray_dynamic)
        self.tray_tip_chk = QCheckBox('鼠标悬停显示全部监控信息')
        self.tray_tip_chk.setChecked(tip)
        self.tray_tip_chk.toggled.connect(self.do_tray_tip)
        v2.addWidget(self.tray_dyn_chk); v2.addWidget(self.tray_tip_chk)
        self.auto_chk = QCheckBox('开机自动启动（纯 Qt 客户端）')
        self.auto_chk.setChecked(core.autostart_status()['enabled'])
        self.auto_chk.toggled.connect(self.do_autostart)
        self.mini_chk = QCheckBox('显示桌面悬浮窗（旧版，默认关闭）')
        self.mini_chk.toggled.connect(self.do_mini)
        self.restore_chk = QCheckBox('启动时恢复上次的灯效 / 风扇模式 / 动态特效（并写回硬件）')
        self.restore_chk.setChecked(bool(self.state.get('restoreHardware', True)))
        self.restore_chk.toggled.connect(self.do_restore_toggle)
        v2.addWidget(self.auto_chk); v2.addWidget(self.mini_chk)
        v2.addWidget(self.restore_chk)
        self.auto_msg = QLabel(' '); self.auto_msg.setObjectName('hint')
        v2.addWidget(self.auto_msg)
        hint = QLabel(
            '状态栏图标：右键可切换显示指标、查看全部信息、快捷切换电源 / 风扇 / 灯效；'
            '左键单击打开主窗口。若图标被 Windows 收进通知区溢出菜单，请在'
            '「设置 → 个性化 → 任务栏」中把它设为始终显示。\n'
            '主窗口底部状态条与托盘图标共用同一份实时数据；开机自启会在当前用户'
            '「启动」目录创建快捷方式，关闭后移除。旧悬浮窗仍可勾选启用，'
            '按住任意位置拖动、双击展开明细。')
        hint.setObjectName('hint'); hint.setWordWrap(True)
        v2.addWidget(hint)
        lay.addWidget(c2)

        c3, v3 = self.card('系统实时指标', 'PowerShell 性能计数器，每 10 秒采集一次。')
        for k, n in [('cpu', 'CPU 利用率'), ('gpu', 'GPU 利用率'), ('mem', '内存占用'),
                     ('proc', '进程数'), ('uptime', '运行时间'), ('rx', '网络下行'),
                     ('tx', '网络上行'), ('dr', '磁盘读取'), ('dw', '磁盘写入')]:
            v3.addWidget(self.stat_line(k, n))
        lay.addWidget(c3)

        c4, v4 = self.card('物理磁盘')
        self.disk_label = QLabel('读取中…')
        self.disk_label.setObjectName('dim'); self.disk_label.setWordWrap(True)
        v4.addWidget(self.disk_label)
        lay.addWidget(c4)

    # ---------------- 页面 9：设置 ----------------
    def build_page_9(self, lay):
        import PySide6
        ci, vi = self.card('监控刷新频率', '主刷新周期通过 PowerShell 采集性能计数器，间隔过短会增加后台开销。')
        ir = QHBoxLayout(); ir.setSpacing(7)
        self.interval_buttons = []
        for ms, label in ((1000, '1 秒'), (2000, '2 秒'), (5000, '5 秒')):
            b = theme.chip(label, int(self.prefs['intervalMs']) == ms)
            b.setProperty('ms', ms)
            b.clicked.connect(lambda _=False, x=ms: self.do_interval(x))
            ir.addWidget(b); self.interval_buttons.append(b)
        ir.addStretch(1)
        vi.addLayout(ir)
        self.interval_hint = QLabel('当前：%s 秒' % (int(self.prefs['intervalMs']) / 1000))
        self.interval_hint.setObjectName('hint')
        vi.addWidget(self.interval_hint)
        # 启动时静默检查：只读取公开 Release 元数据，不上传任何本机数据
        self.auto_upd_chk = QCheckBox('启动时自动检查 GitHub 新版本')
        self.auto_upd_chk.setChecked(bool(self.prefs.get('autoUpdate', True)))
        self.auto_upd_chk.toggled.connect(self.set_auto_update)
        vi.addWidget(self.auto_upd_chk)
        lay.addWidget(ci)

        c, v = self.card('关于 ' + brandmod.APP_NAME)
        about = QHBoxLayout()
        about.setContentsMargins(0, 0, 0, 0)
        about.setSpacing(10)
        info = QLabel(
            '作者：%s    ·    版本：v%s    ·    许可：GPL-3.0\n'
            '开源地址：%s\n'
            '架构：纯 PySide6 Qt Widgets 客户端，无 HTML / WebEngine / Node / HTTP 服务\n'
            '界面：原生控件 + QPainter 自绘（发光卡片、环形仪表、曲线、热力图）\n'
            '数据：直接读写 X99 硬件监控、ARGB HID、PowerShell 性能计数器\n'
            f'Python：{sys.version.split()[0]}    ·    PySide6：{PySide6.__version__}\n'
            '单实例：Windows 命名互斥体 + QLocalServer    ·    更新：GitHub Releases'
            % (up.APP_AUTHOR, up.APP_VERSION, up.REPO_URL))
        info.setObjectName('dim'); info.setWordWrap(True)
        info.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        info.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Preferred)
        about.addWidget(info, 1)

        # 捐赠收款码：随包资源（安装版 _MEIPASS / 源码目录 / 用户下载目录）
        self._donate_path = up.find_resource(
            up.DONATE_FILE,
            (core.RES_ROOT, os.path.join(core.RES_ROOT, 'assets'),
             core.APP_ROOT, os.path.join(core.APP_ROOT, 'assets'),
             os.path.join(os.path.expanduser('~'), 'Downloads')))
        dbox = QVBoxLayout(); dbox.setSpacing(3)
        dtitle = QLabel('支持作者 · 捐赠')
        dtitle.setObjectName('cardTitle')
        dtitle.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        dbox.addWidget(dtitle)
        self.donate_btn = QPushButton()
        self.donate_btn.setObjectName('donateBtn')
        self.donate_btn.setToolTip('点击查看大图（支付宝 / 微信扫码）')
        self.donate_btn.setFixedSize(224, 172)
        pm = QPixmap(self._donate_path) if self._donate_path else QPixmap()
        if not pm.isNull():
            self.donate_btn.setIcon(QIcon(pm))
            self.donate_btn.setIconSize(QSize(214, 160))
            self.donate_btn.clicked.connect(self.show_donate)
        else:
            self.donate_btn.setText('捐赠收款码\n（资源缺失）')
            self.donate_btn.setEnabled(False)
        dbox.addWidget(self.donate_btn)
        # 收款码下方原本是空白，正好放社区捐赠名单入口，不增加卡片行数
        b_donors = QPushButton('捐赠名单')
        b_donors.setObjectName('ghost')
        b_donors.setToolTip('从 GitHub 拉取公开捐赠名单（社区通过 Issue / PR 维护）')
        b_donors.clicked.connect(self.show_donors)
        self.donors_btn = b_donors
        dbox.addWidget(b_donors)
        about.addLayout(dbox)
        v.addLayout(about)

        self.upd_status = QLabel('更新：点击「检查更新」查询 GitHub 最新发布版本')
        self.upd_status.setObjectName('updIdle')
        self.upd_status.setWordWrap(True)
        v.addWidget(self.upd_status)
        b1 = QPushButton('检查更新'); b1.setObjectName('ghost')
        b1.clicked.connect(lambda: self.check_update(False))
        b2 = QPushButton('项目主页'); b2.setObjectName('ghost')
        b2.clicked.connect(self.open_homepage)
        b3 = QPushButton('运行日志'); b3.setObjectName('ghost')
        b3.clicked.connect(self.open_log)
        b4 = QPushButton('项目目录'); b4.setObjectName('ghost')
        b4.clicked.connect(self.open_dir)
        b5 = QPushButton('反馈问题'); b5.setObjectName('primary')
        b5.setToolTip('打开 GitHub 新建 Issue 页，已预填版本与环境诊断信息')
        b5.clicked.connect(self.feedback_issue)
        b6 = QPushButton('复制诊断信息'); b6.setObjectName('ghost')
        b6.setToolTip('把版本、系统、数据源状态与最近日志摘要复制到剪贴板')
        b6.clicked.connect(self.copy_diagnostics)
        v.addWidget(self.row(b1, b2, b3, b4, b5, b6, stretch=True))

        self.selfcheck_btn = QPushButton('一键检测并修复（温度 / 风扇读不到）')
        self.selfcheck_btn.setObjectName('primary')
        self.selfcheck_btn.setToolTip(
            '四层自检：系统平台 → PawnIO 驱动 → 提权计划任务 → 传感器枚举，'
            '并自动修复守护部署、提权任务注册与提权重启。'
            '换主板 / 换机器 / 重装系统后先点这里。')
        self.selfcheck_btn.clicked.connect(self.do_selfcheck_fix)
        v.addWidget(self.selfcheck_btn)
        self.selfcheck_tip = QLabel(
            '自检结论不依赖主板型号：换成其他 X99 主板同样适用，'
            'Super I/O 芯片是否被收录会单独报告。')
        self.selfcheck_tip.setObjectName('dim')
        self.selfcheck_tip.setWordWrap(True)
        v.addWidget(self.selfcheck_tip)

        self.upd_open = QPushButton('打开发布页')
        self.upd_open.setObjectName('primary')
        self.upd_open.clicked.connect(self.open_release_page)
        self.upd_dl = QPushButton('下载新版本')
        self.upd_dl.setObjectName('ghost')
        self.upd_dl.clicked.connect(self.download_update)
        self.upd_actions = self.row(self.upd_open, self.upd_dl, stretch=True)
        self.upd_actions.hide()
        v.addWidget(self.upd_actions)
        lay.addWidget(c)

        c2, v2 = self.card('数据源与兼容性')
        note = QLabel(
            'hwmon.json / hwmon_cmd.json —— X99 硬件监控（温度、转速、风扇占空比）\n'
            '数据源已统一在 %s\\data\\ 与 %s\\hwmon\\，不再单开旧目录。\n'
            'rgb.py —— JIGUANG ARGB V2 HID 1A86:E30B\n'
            'live_rgb.py —— CDC 串口逐灯珠 Direct Mode\n'
            'peripherals.py —— Raw Input 键鼠统计守护\n'
            'battery.json / _battery/ —— Wireless-Device-Battery-Monitor 只读电量引擎（GPL-3.0）\n'
            'native_tray.py —— 系统状态栏：托盘实时图标 / 悬停明细 / 集成快捷菜单\n'
            'autofan.json / history.json / scenes.json —— 与旧版 Web 控制台共用配置格式\n\n'
            '旧的浏览器版（启动控制台.bat）与 Qt 外壳版（qt_client.py）文件均保留，'
            '但本客户端不依赖它们，也不会启动 8787 端口。'
            % (core.DATA_ROOT, core.DATA_ROOT))
        note.setObjectName('dim'); note.setWordWrap(True)
        v2.addWidget(note)
        if core.FROZEN:
            launch = ('安装版 · 程序目录：%s\n配置 / 历史 / 日志：%s'
                      % (core.APP_ROOT, core.DATA_ROOT))
        else:
            launch = ('启动方式：双击「启动纯客户端.vbs」  ·  项目目录：%s'
                      % core.ROOT)
        path = QLabel(launch)
        path.setObjectName('hint'); path.setWordWrap(True)
        v2.addWidget(path)

        self.pawnio_status = QLabel('正在检测 PawnIO 驱动依赖…')
        self.pawnio_status.setObjectName('hint'); self.pawnio_status.setWordWrap(True)
        v2.addWidget(self.pawnio_status)
        b_pawnio = QPushButton('检测 / 安装 PawnIO 驱动')
        b_pawnio.setObjectName('ghost')
        b_pawnio.clicked.connect(self.do_pawnio_fix)
        self.pawnio_fix = b_pawnio
        v2.addWidget(self.row(b_pawnio, stretch=True))
        b_tree = QPushButton('导出硬件检测报告（排查温度/风扇读不到）')
        b_tree.setObjectName('ghost')
        b_tree.clicked.connect(self.do_export_hw_report)
        self.tree_btn = b_tree
        v2.addWidget(self.row(b_tree, stretch=True))
        self.refresh_pawnio_status()
        # 仅当旧目录仍存在时提供手动整合入口（失败可重试）
        if core.FROZEN and migrate.status()['legacyExists']:
            b_mig = QPushButton('整合旧「X99控制台」目录到 SYSTEM CONTROL（可恢复）')
            b_mig.setObjectName('ghost')
            b_mig.clicked.connect(self.run_legacy_migration)
            self.migrate_btn = b_mig
            v2.addWidget(self.row(b_mig, stretch=True))
        lay.addWidget(c2)

        c3, v3 = self.card('运行日志')
        self.log_view = QListWidget(); self.log_view.setMinimumHeight(96)
        v3.addWidget(self.log_view)
        lay.addWidget(c3)

    # ---------------- 状态栏 / 几何 / IPC ----------------
    def _build_tray(self):
        """系统状态栏（通知区域）：图标、悬停提示与集成菜单统一交给 StatusTray。"""
        self.status_tray = traymod.StatusTray(self)
        self.tray = self.status_tray.tray

    # 紧凑化布局后的默认窗口尺寸（不再按屏幕比例撑满，避免 2.5K 屏上占满全屏）。
    # geometry 使用带版本号的 key：升级后忽略旧版保存的巨大窗口，改用新的中等尺寸；
    # 之后用户手动调整的尺寸仍会被记住。
    GEO_KEY = 'geometry_v2'
    DEFAULT_W, DEFAULT_H = 1360, 880
    MIN_W, MIN_H = 1080, 680

    def _restore_geometry(self):
        try:
            g = self.settings.value(self.GEO_KEY)
            if g:
                self.restoreGeometry(g)
                if self.width() >= self.MIN_W and self.height() >= self.MIN_H:
                    return
        except Exception:
            pass
        try:
            screen = QApplication.primaryScreen().availableGeometry()
            # 上限封顶：屏幕再大也不超过默认尺寸，保证「窗口别太大」
            w = min(self.DEFAULT_W, max(self.MIN_W, screen.width() - 80))
            h = min(self.DEFAULT_H, max(self.MIN_H, screen.height() - 100))
            self.resize(w, h)
            self.move(screen.center() - QPoint(w // 2, h // 2))
        except Exception:
            self.resize(self.DEFAULT_W, self.DEFAULT_H)

    def show_main(self):
        # 窗口可能是「hide 到托盘」的隐藏态，或最小化 / 被其它窗口遮挡。
        # 先 show 保证可见，再清最小化，最后强制置前，覆盖托盘单击 / 双击 / IPC 三种入口。
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        # Windows 前台激活兜底：GUI 子系统下 activateWindow 偶尔不生效，
        # 用 ShowWindow(SW_RESTORE) + SetForegroundWindow 再推一次。
        try:
            import ctypes
            hwnd = int(self.winId())
            u = ctypes.windll.user32
            u.ShowWindow(hwnd, 9)              # SW_RESTORE
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass
        # 事件循环转过一轮后再置前一次，规避托盘点击时的时序竞争
        QTimer.singleShot(60, self._bring_to_front)

    def _bring_to_front(self):
        try:
            self.raise_()
            self.activateWindow()
        except Exception:
            pass

    def hide_to_tray(self):
        self.hide()
        title, text = brandmod.APP_NAME, '已最小化到托盘，单击或双击图标恢复。'
        try:
            self.tray.showMessage(title, text,
                                  QSystemTrayIcon.MessageIcon.Information, 2500)
        except Exception:
            try:
                self.tray.showMessage(title, text,
                                      QSystemTrayIcon.Information, 2500)
            except Exception:
                pass

    def toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _on_ipc(self):
        s = self._ipc.nextPendingConnection()
        if s is not None:
            s.readyRead.connect(lambda s=s: (s.readAll(), self.show_main()))
            s.disconnected.connect(s.deleteLater)

    def closeEvent(self, e):
        if self._force_quit or self._system_shutdown:
            e.accept()
            return
        e.ignore()
        self.hide_to_tray()

    def prepare_system_shutdown(self):
        """系统关机 / 注销：停掉全部采集与定时器，别在关机阶段再拉子进程。"""
        if self._system_shutdown:
            return
        self._system_shutdown = True
        self._force_quit = True            # 关机时不允许再走「隐藏到托盘」
        self._shutdown_confirmed = False
        try:
            core.mark_shutting_down()
        except Exception:
            pass
        self._paused_timers = [t for t in list(self.__dict__.values())
                               if isinstance(t, QTimer) and t.isActive()]
        for t in self._paused_timers:
            try:
                t.stop()
            except Exception:
                pass
        # 用户可能点了关机又取消：30 秒内没等到 WM_ENDSESSION 就恢复采集
        QTimer.singleShot(30000, self.resume_after_shutdown_cancel)

    def confirm_system_shutdown(self):
        """收到 WM_ENDSESSION(wParam=1)，关机已成定局，不再恢复。"""
        self._shutdown_confirmed = True

    def resume_after_shutdown_cancel(self):
        if not self._system_shutdown or self._shutdown_confirmed:
            return
        self._system_shutdown = False
        self._force_quit = False
        try:
            core.clear_shutting_down()
        except Exception:
            pass
        for t in getattr(self, '_paused_timers', []):
            try:
                t.start()
            except Exception:
                pass
        self._paused_timers = []
        try:
            core.log('关机被取消，已恢复后台采集')
        except Exception:
            pass

    def quit_app(self):
        if self._force_quit:
            return
        self._force_quit = True
        self.cleanup()
        QApplication.instance().quit()

    def cleanup(self):
        self._closing = True             # 中止进行中的更新下载
        core.log('客户端退出，清理守护进程')
        # 等后台更新线程收尾，避免「QThread: Destroyed while thread is running」
        for attr in ('_upd_worker', '_upd_dl_worker'):
            w = getattr(self, attr, None)
            if w is None:
                continue
            try:
                if w.isRunning():
                    w.requestInterruption()
                    w.wait(8000)
            except Exception:
                pass
        # 同样等待 bg() 启动的通用采集线程（含 WMI 硬件重采集），
        # 否则进程已退但子线程仍占用 EXE 句柄，会让卸载/覆盖安装失败。
        for attr in ('_migrate_worker',):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    if w.isRunning():
                        w.wait(60000)   # 迁移含回收站操作，给足时间完成
                except Exception:
                    pass
        _wait_ms = 1500 if self._system_shutdown else 15000
        for t in list(getattr(self, '_tasks', [])):
            try:
                if t.isRunning():
                    t.wait(_wait_ms)
            except Exception:
                pass
        try:
            self.settings.setValue(self.GEO_KEY, self.saveGeometry())
        except Exception:
            pass
        # 退出前做一次完整快照，确保「上次设置」在任何退出路径下都被记住
        try:
            patch = {
                'page': int(self.stack.currentIndex()),
                'rgb': dict(self.rgb_state),
                'rgbZones': list(self.rgb_zones),
                'rgbPreset': self.state.get('rgbPreset'),
                'fanMode': getattr(self, 'fan_mode', 'auto'),
                'liveMode': getattr(self, 'live_mode', 'off'),
                'liveSpeed': int(self.live_speed.value()) if hasattr(self, 'live_speed') else 90,
                'liveColor': getattr(self, 'live_color', '#ff3b30'),
                'presetCat': getattr(self, 'preset_cat', 'classic'),
                'restoreHardware': bool(getattr(self, 'restore_chk', None)
                                        and self.restore_chk.isChecked()),
            }
            # 滑块会被实时采样跟随硬件值，不能拿它当「用户设定」；
            # 手动模式的占空比以 do_set_fan 时保存的 state.fanDuty 为准
            if patch['fanMode'] == 'manual':
                patch['fanDuty'] = int(self.state.get('fanDuty') or 60)
            if hasattr(self, 'live_leds'):
                patch['liveLeds'] = int(self.live_leds.value())
            if hasattr(self, 'live_bright'):
                patch['liveBrightness'] = int(self.live_bright.value())
            self.state.update(patch)
            core.save_state(patch)
            core.log('退出快照已保存 page=%s fan=%s rgbMode=%s live=%s'
                     % (patch['page'], patch['fanMode'],
                        patch['rgb'].get('mode'), patch['liveMode']))
        except Exception as e:
            core.log('退出快照保存失败: %r' % e)
        self.daemons.stop()
        try:
            self._ipc.close()
            QLocalServer.removeServer(APP_KEY)
        except Exception:
            pass

    def bg(self, fn, cb=None):
        t = TaskRunner(fn)
        self._tasks.append(t)
        t.finished.connect(lambda t=t: self._drop_task(t))
        t.finished.connect(t.deleteLater)
        if cb is not None:
            t.done.connect(cb)
        t.start()

    def _drop_task(self, t):
        try:
            self._tasks.remove(t)
        except ValueError:
            pass

    # ---------------- 刷新 ----------------
    def _ensure_daemons(self):
        """纯客户端自举：首次刷新时确保硬件监控与外设统计守护在跑。

        旧 Web 版由 server.js 托管这些进程；纯客户端不依赖它，必须自己拉起，
        否则温度/风扇与键鼠统计会停在最后一次快照。均只做一次，不重复启动。
        """
        if self._ensured:
            return
        self._ensured = True
        try:
            if not core.read_hwmon().get('fresh'):
                def _run():
                    # 先自愈提权计划任务，再启动守护：普通权限拉起的守护能跑，
                    # 但 PawnIO 读不到 MSR，CPU 温度/风扇会是空的（假成功）。
                    task = self._ensure_daemon_task()
                    r = core.start_hwmon_daemon()
                    if r.get('ok') and not r.get('already'):
                        time.sleep(5)
                    hw = core.read_hwmon()
                    r.update({'fresh': hw.get('fresh'),
                              'health': core.hwmon_health(hw, log_change=False),
                              'task': task})
                    return r

                def _done(r):
                    core.log('自动启动 X99 硬件监控: %s' % r)
                    health = r.get('health') or {}
                    if not r.get('ok'):
                        self.hwmon_msg.setText(
                            '硬件监控启动失败：%s' % (r.get('error') or '未知原因'))
                    elif health.get('level') == 'degraded':
                        self.hwmon_msg.setText(
                            '监控已启动，但未枚举到 CPU / Super I/O（%s）。'
                            '采集守护需要管理员权限，请在「数据源与兼容性」里'
                            '注册采集任务后重试。'
                            % (health.get('reason') or ''))
                    elif r.get('fresh'):
                        self.hwmon_msg.setText('已自动启动 X99 硬件监控，数据已恢复实时。')
                    else:
                        self.hwmon_msg.setText(
                            '已自动启动 X99 硬件监控，正在等待首轮采集…')

                self.bg(_run, _done)
        except Exception as e:
            core.log('自动启动硬件监控异常: %r' % e)

    def _ensure_daemon_task(self):
        """确保承载提权的采集计划任务存在；缺失时提权注册一次（仅一次 UAC）。

        X99硬件监控.exe 经 PawnIO 读 MSR / Super I/O，而 PawnIO 设备对象
        （ROOT\\PAWNIO\\0000）只给 SYSTEM 与 Administrators 完全访问权。
        用 RunLevel=Highest 的计划任务承载提权，控制台自身保持普通权限：
        注册时弹一次 UAC，之后由任务计划服务发放提权令牌，不再打扰。
        """
        try:
            st = core.daemon_task_status()
        except Exception as e:
            core.log('查询采集任务状态异常: %r' % e)
            return {'elevated': False, 'error': repr(e)}
        if st.get('elevated'):
            return st
        prefs = core.load_prefs()
        if prefs.get('daemonTaskDeclined') and not core.is_admin():
            core.log('此前已拒绝注册采集任务，跳过 UAC 提权')
            return st
        core.log('采集计划任务缺失或不合规，准备注册: %s' % st)
        r = core.install_daemon_task(elevate=not core.is_admin())
        core.log('注册采集计划任务结果: %s' % r)
        if not r.get('ok'):
            # 记住一次拒绝 / 失败，避免每次启动都弹 UAC
            if not core.is_admin():
                core.save_prefs({'daemonTaskDeclined': True})
            return st
        core.save_prefs({'daemonTaskDeclined': False})
        # 之前是普通权限起的实例，必须换成提权实例才能真正读到 CPU / 风扇
        self._restart_daemon_as_elevated()
        return r.get('task') or st

    def _restart_daemon_as_elevated(self):
        """结束普通权限的旧实例，改由计划任务以提权身份重启守护。

        守护程序是全局单实例，不清场新任务会因「已有实例在跑」直接退出。
        """
        try:
            if core.daemon_running().get('running'):
                core.kill_daemon()
                time.sleep(1.2)
            r = core.run_daemon_task()
            core.log('以提权身份重启采集守护: %s' % r)
            return r
        except Exception as e:
            core.log('重启采集守护异常: %r' % e)
            return {'ok': False, 'error': repr(e)}
        try:
            if not self.daemons.periph_running():
                self.daemons.periph_command({'enabled': True})
                core.log('已拉起外设统计守护')
        except Exception as e:
            core.log('外设守护启动异常: %r' % e)

    def refresh_fast(self):
        self._ensure_daemons()
        hw = core.read_hwmon()
        flat = hw_flat(hw)
        for key, entries in list(self.M.items()):
            val = flat.get(key)
            for lab, unit, digits, frame in entries:
                lab.setText(fmt(val, digits))
                warn = crit = 'false'
                if isinstance(val, (int, float)) and key in ('cpu_package', 'cpu_max', 'mobo', 'gpu_temp'):
                    warn = 'true' if val >= self.history.config.get('tempWarn', 80) else 'false'
                    crit = 'true' if val >= self.history.config.get('tempCrit', 90) else 'false'
                frame.setProperty('warn', warn)
                frame.setProperty('crit', crit)
                frame.style().unpolish(frame)
                frame.style().polish(frame)

        fresh = hw.get('fresh')
        health = core.hwmon_health(hw)
        degraded = health['level'] == 'degraded'
        self.set_status(
            ('监控假成功 · 未读到 CPU/风扇' if degraded else
             ('硬件实时数据 · %ss 前' % hw.get('ageSec', '?') if fresh
              else '数据源未运行 · 快照 %ss 前' % hw.get('ageSec', '?'))),
            'on' if fresh and not degraded else 'off')
        # 总览 hero 与散热页传感器
        host = str((core.read_json(core.F_HARDWARE, {}) or {}).get('host') or '')
        self.hero_meta['host'].setText(host)
        self.hero_meta['power'].setText(self._power_name)
        self.hero_meta['temps'].setText('%s / %s °C' % (
            fmt(flat.get('cpu_package')), fmt(flat.get('gpu_temp'))))
        for key, val, unit in (
                ('cpu', flat.get('cpu_package'), '°C'), ('mobo', flat.get('mobo'), '°C'),
                ('gpu', flat.get('gpu_temp'), '°C'), ('gfan', flat.get('gpu_fan'), 'RPM')):
            self.fan_sensors[key].setText(fmt(val, 0, unit))
        self.fan_superio.setText('Super I/O：%s' % (hw.get('superio') or '未知'))
        self.fan_time.setText('采样：%ss 前' % hw.get('ageSec', '?'))
        if degraded:
            hint = ('⚠ 监控进程在运行、快照也在刷新，但没有枚举到任何 CPU / Super I/O。'
                    'GPU 温度走 IGCL，不能证明内核驱动正常——这是「假成功」。'
                    '请到「设置关于 → 数据源与兼容性」检测并安装 PawnIO 驱动后重启监控。')
        elif fresh:
            hint = ''
        else:
            hint = ('⚠ X99 硬件监控当前未运行，温度/转速为最后一次快照；'
                    '风扇与灯效写入也可能无响应。点下方按钮启动后约 10 秒恢复实时。')
        self.ov_status.setText(
            '数据新鲜度：%s（%s 秒前）  ·  监控芯片：%s  ·  电源计划：%s  ·  '
            '枚举 CPU/风扇：%s/%s  ·  架构：纯 Qt Widgets / 无 Web / 无 Node\n%s'
            % ('正常' if fresh else '过期', hw.get('ageSec', '?'),
               hw.get('superio', '未知'), self._power_name,
               health['counts']['cpu'], health['counts']['fans'], hint))
        if getattr(self, '_hw_health_level', None) != health['level']:
            self._hw_health_level = health['level']
            if degraded and not self._hwmon_starting:
                self.hwmon_msg.setText(hint)
        if not self._hwmon_starting:
            if fresh and not degraded:
                self.hwmon_btn.setText('硬件监控运行中 · 数据实时')
                self.hwmon_btn.setEnabled(False)
            else:
                self.hwmon_btn.setText(
                    '重新启动硬件监控（当前未读到 CPU/风扇）' if degraded else
                    '启动硬件监控（恢复实时温度与风扇控制）')
                self.hwmon_btn.setEnabled(True)
        ctrls = hw.get('controls') or []
        self.fan_ctls.setText('  ·  '.join('%s：%s%%' % (c.get('n'), c.get('v'))
                                          for c in ctrls) or '--')
        cur = core.fan_current(hw)
        if cur is not None and not self.fan_slider.isSliderDown():
            self.fan_slider.setValue(int(cur))
            self.fan_big.setText('%s %%' % int(cur))
        self.fan_visual.set_duty(cur if cur is not None else 0)
        temp = self.autofan.temp_of(hw)
        try:
            target = (self.autofan.target(temp, self.autofan.points())
                      if isinstance(temp, (int, float)) else None)
        except Exception:
            target = None
        self.refresh_curve(temp, target)
        self.auto_live['temp'].setText(fmt(temp, 0, '°C'))
        self.auto_live['target'].setText(fmt(target, 0, '%'))

        self.history.push(hw, self.metrics)
        pts = self.history.points[-120:]
        series = [('CPU 封装', '#ff3b30', [p.get('cpu') for p in pts]),
                  ('显卡', '#21d4fd', [p.get('gpu') for p in pts]),
                  ('主板', '#b16cff', [p.get('mobo') for p in pts])]
        self.overview_chart.set_series(series)
        self.update_history_chart()
        self.alert_list.clear()
        self.alert_count.setText('%s 条' % len(self.history.alerts))
        for a in reversed(self.history.alerts[-12:]):
            self.alert_list.addItem('%s  %s' % (
                a.get('at') or time.strftime('%H:%M:%S', time.localtime(a.get('ts') or 0)),
                a.get('text') or ('[%s] 温度告警' % a.get('level', ''))))
        self.power_now.setText('当前：%s' % self._power_name)

        # 外设状态
        ps = self.daemons.periph_status()
        st = ps.get('stats') or {}
        devs = ps.get('devices') or []
        online = sum(1 for d in devs if d.get('online'))
        mapping = {
            'keys': st.get('keys'), 'kpm': st.get('kpm'), 'clicks': st.get('clicks'),
            'cpm': st.get('cpm'), 'wheel': st.get('wheel'), 'moveRaw': st.get('moveRaw'),
            'ponline': online, 'sessionSec': '%ss' % ps.get('sessionSec', 0)}
        for k, v in mapping.items():
            if k in self.P:
                self.P[k].setText(fmt(v))
        self.heatmap.apply(ps.get('heatmap'))
        self.activity_chart.set_data(ps.get('activity'))
        locks = ps.get('locks') or {}
        for key, name in (('caps', 'Caps Lock'), ('num', 'Num Lock'), ('scroll', 'Scroll Lock')):
            on = bool(locks.get(key))
            self.lock_labels[key].setText('%s：%s' % (name, '开' if on else '关'))
            self.lock_labels[key].setStyleSheet(
                'background:%s;color:%s;border:1px solid %s;border-radius:4px;'
                'padding:2px 7px;font-size:10px;'
                % ('rgba(53,224,138,.12)' if on else 'rgba(255,255,255,.03)',
                   '#35e08a' if on else '#8992a6',
                   'rgba(53,224,138,.35)' if on else '#2b3040'))
        self.source_list.clear()
        for s in (ps.get('sources') or [])[:12]:
            self.source_list.addItem('%s  ·  按键 %s / 点击 %s / 移动 %s  ·  计数 %s' % (
                s.get('id') or s.get('name', '')[:28], s.get('keys', 0),
                s.get('clicks', 0), s.get('moveRaw', 0), s.get('count', 0)))
        self.event_list.clear()
        for e in reversed((ps.get('events') or [])[-12:]):
            self.event_list.addItem('%s  %s' % (e.get('ts', ''), e.get('text', '')))
        self.hero_meta['periph'].setText('%s 台在线' % online)
        if ps.get('privacy'):
            self.periph_notes.setText(ps['privacy'] +
                '\n当前设备未提供公开的灯效 / 电量 / DPI 协议，因此不伪造这些数据，也不盲写私有报文。')
        self.periph_privacy.blockSignals(True)
        self.periph_privacy.setChecked(bool(ps.get('enabled', True)))
        self.periph_privacy.blockSignals(False)
        self.periph_note.setText(
            '在线 %s 台 · 采集方式：%s · HID：%s · %s'
            % (online, ps.get('hookMode', '无'),
               '正常' if ps.get('hidOk') else '不可用',
               '守护进程运行中' if ps.get('running') else '守护进程未运行'))
        self.periph_table.setRowCount(len(devs))
        for i, d in enumerate(devs):
            vals = [d.get('label') or d.get('product') or '未知',
                    '%s:%s' % (d.get('vid'), d.get('pid')),
                    d.get('kind', ''), '在线' if d.get('online') else '离线']
            for j, val in enumerate(vals):
                self.periph_table.setItem(i, j, QTableWidgetItem(str(val)))
        self.periph_table.resizeColumnsToContents()

        # 动态特效状态
        ls = self.daemons.live_status()
        mode = ls.get('mode', 'off')
        names = LIVE_MODE_NAMES
        self.live_state.setText('当前：%s  ·  守护进程：%s  ·  %s'
                                % (names.get(mode, mode),
                                   '运行中' if ls.get('running') else '未运行',
                                   ls.get('message') or ''))
        for b in self.live_buttons:
            b.setProperty('active', 'true' if b.property('mode') == mode else 'false')
            b.style().unpolish(b)
            b.style().polish(b)

        # ---- 统一状态快照：系统状态栏（托盘）/ 主窗口底部状态条 / 旧悬浮窗共用 ----
        tele = self.telemetry or {}
        snap = {
            'cpu': self.metrics.get('cpu'), 'gpu': self.metrics.get('gpu'),
            'mem': self.metrics.get('mem'),
            'cpu_temp': flat.get('cpu_package'), 'gpu_temp': flat.get('gpu_temp'),
            'mobo': flat.get('mobo'), 'fan': flat.get('ctl1'),
            'kpm': st.get('kpm'), 'cpm': st.get('cpm'),
            'keys': st.get('keys'), 'clicks': st.get('clicks'),
            'ponline': online,
            'power': self._power_name, 'live': names.get(mode, mode),
            'rx': tele.get('rxBps'), 'tx': tele.get('txBps'),
            'dr': tele.get('diskReadBps'), 'dw': tele.get('diskWriteBps'),
            'fresh': bool(fresh), 'age': hw.get('ageSec'),
            'ok': bool(self.metrics.get('ok')),
            'battery': list(self.bat_devices or []),
            'bat_notice': getattr(self, 'bat_notice', '') or '',
            'hist': getattr(self, '_spark_hist', None),
            'time': time.strftime('%H:%M:%S'),
        }
        self.snapshot = snap
        self.status_tray.update(snap)
        if hasattr(self, 'statusbar'):
            self.statusbar.set_snapshot(snap)
        if self.mini.isVisible():
            self.mini.update_data(self._mini_payload(snap))

        # 日志视图
        try:
            with open(LOG, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-14:]
            self.log_view.clear()
            for line in reversed(lines):
                self.log_view.addItem(line.strip())
        except Exception:
            pass

    def bg_once(self, key, fn, cb=None):
        """同一类采集任务未结束时不重复启动，避免多个 powershell 并发互相拖垮。"""
        cur = self._running.get(key)
        if cur is not None and cur.isRunning():
            return None
        t = TaskRunner(fn)
        self._running[key] = t
        self._tasks.append(t)
        t.finished.connect(lambda t=t: self._drop_task(t))
        t.finished.connect(lambda k=key: self._running.pop(k, None))
        t.finished.connect(t.deleteLater)
        if cb is not None:
            t.done.connect(cb)
        t.start()
        return t

    def refresh_mid(self):
        self.bg_once('metrics', core.sample_metrics, self.on_metrics)
        self.bg_once('telemetry', core.sample_telemetry, self.on_telemetry)
        self.bg_once('power', core.active_power, self.on_power_name)

    def on_power_name(self, name):
        s = str(name or '').strip()
        if not s or s.startswith('{'):
            core.log('active_power 返回空/异常，保留上次值：%r' % (name,))
            return
        # powercfg 偶尔返回「电源方案 GUID: ...（卓越性能）」原始串，
        # 归一化为方案名，快捷按钮才能正确高亮
        if s not in [str(x.get('name') or '') for x in core.power_schemes()]:
            for sc in core.power_schemes():
                nm = str(sc.get('name') or '')
                if nm and nm in s:
                    s = nm
                    break
        self._power_name = s
        self.power_now.setText('当前：%s' % s)
        self.state['powerName'] = s
        core.save_state({'powerName': s})
        self.sync_power_buttons()
        try:
            self.hero_meta['power'].setText(s)
        except Exception:
            pass
        if not getattr(self, '_power_logged', False):
            self._power_logged = True
            core.log('active_power -> %r' % (name,))

    def on_metrics(self, d):
        if not d.get('ok'):
            core.log('on_metrics 采样失败，保留上次数值：%s' % d.get('error'))
            return
        if not getattr(self, '_metrics_logged', False):
            self._metrics_logged = True
            core.log('on_metrics ok=%s cpu=%s gpu=%s mem=%s uptime=%s'
                     % (d.get('ok'), d.get('cpu'), d.get('gpu'),
                        d.get('mem'), d.get('uptimeSec')))
        self.metrics = d
        self.T['cpu'].setText(fmt(d.get('cpu'), 1, ' %'))
        self.T['gpu'].setText(fmt(d.get('gpu'), 1, ' %'))
        self.T['mem'].setText('%s %%  (%s / %s MB)' % (
            fmt(d.get('mem'), 1), fmt(d.get('memFreeMB')), fmt(d.get('memTotalMB'))))
        self.T['proc'].setText(fmt(d.get('processCount')))
        up = d.get('uptimeSec')
        self.T['uptime'].setText('%s 小时' % fmt(up / 3600 if isinstance(up, (int, float)) else None, 1))
        if isinstance(up, (int, float)):
            days, hours = int(up // 86400), int((up % 86400) // 3600)
            self.hero_meta['uptime'].setText(
                ('%s 天 %s 小时' % (days, hours)) if days else ('%s 小时 %s 分' % (
                    hours, int((up % 3600) // 60))))
        sh = getattr(self, '_spark_hist', None)
        if sh is None:
            sh = self._spark_hist = {'cpu': [], 'gpu': [], 'mem': []}
        for key, val in (('cpu', d.get('cpu')), ('gpu', d.get('gpu')), ('mem', d.get('mem'))):
            v = float(val) if isinstance(val, (int, float)) else 0.0
            sh[key].append(v)
            sh[key] = sh[key][-60:]
            self.gauges[key].set_value(v)
            self.sparks[key].set_data(sh[key])
        self.big_chart.set_series({
            '处理器': ('#ff3b30', sh['cpu']), '显卡': ('#21d4fd', sh['gpu']),
            '内存': ('#b16cff', sh['mem'])})
        top = d.get('top') or []
        self.proc_bars.set_items([(x.get('name'), x.get('mem')) for x in top
                                  if isinstance(x, dict)])

    def on_telemetry(self, d):
        if not d.get('ok'):
            core.log('on_telemetry 采样失败，保留上次数值：%s' % d.get('error'))
            return
        self.telemetry = d
        rx, tx = d.get('rxBps'), d.get('txBps')
        dr, dw = d.get('diskReadBps'), d.get('diskWriteBps')
        self.T['rx'].setText(human_bps(rx))
        self.T['tx'].setText(human_bps(tx))
        self.T['dr'].setText(human_bps(dr))
        self.T['dw'].setText(human_bps(dw))
        self.net_rx.setText(human_bps(rx)); self.net_tx.setText(human_bps(tx))
        self.disk_r.setText(human_bps(dr)); self.disk_w.setText(human_bps(dw))
        self.net_chart.push(rx or 0, tx or 0)
        disks = d.get('disks') or []
        self.disk_label.setText('  ·  '.join(
            '%s（%s / %sGB / %s）' % (x.get('name'), x.get('media'),
                                    x.get('sizeGB'), x.get('health')) for x in disks)
            if disks else '未读取到物理磁盘信息')
        self.disk_table.setRowCount(len(disks))
        for i, x in enumerate(disks):
            for j, val in enumerate((x.get('name'), x.get('media'),
                                     '%s GB' % x.get('sizeGB'), x.get('health'))):
                self.disk_table.setItem(i, j, QTableWidgetItem(str(val or '--')))
        self.disk_table.resizeColumnsToContents()

    def _reset_fan_timer(self):
        self.timer_fan.setInterval(max(2000, int(self.autofan.cfg['intervalMs'])))
        self.timer_fan.start()

    def fan_tick(self):
        self.bg(self.autofan.tick, self.on_fan_tick)

    def on_fan_tick(self, r):
        if r.get('error'):
            self.af_state.setText('调速暂停：%s' % r['error'])
        elif r.get('skipped'):
            self.af_state.setText('%s  ·  温度 %s°C  ·  当前 %s%%  →  目标 %s%%'
                                  % (r['skipped'], fmt(r.get('temp')),
                                     fmt(r.get('current')), fmt(r.get('target'))))
        elif r.get('written') is not None:
            self.af_state.setText('已写入 %s%%  ·  温度 %s°C  ·  原 %s%%'
                                  % (r['written'], fmt(r.get('temp')), fmt(r.get('current'))))
        else:
            self.af_state.setText('智能调速未启用')
        msg = self.af_state.text()
        self.auto_live['last'].setText(msg[:12] if msg else '--')
        if isinstance(r.get('target'), (int, float)):
            self.auto_live['target'].setText(fmt(r['target'], 0, '%'))
        if msg and (self.auto_log.count() == 0 or
                    not self.auto_log.item(0).text().endswith(msg)):
            self.auto_log.insertItem(0, '%s  %s' % (time.strftime('%H:%M:%S'), msg))
            while self.auto_log.count() > 20:
                self.auto_log.takeItem(self.auto_log.count() - 1)
        if isinstance(r.get('temp'), (int, float)):
            self.refresh_curve(r['temp'], r.get('target'))

    # ---------------- 交互：风扇 ----------------
    def do_set_fan(self):
        v = self.fan_slider.value()
        # 手动调速时自动让出控制权，避免智能调速把用户设定覆盖
        self.autofan.update({'enabled': False})
        self.af_enable.blockSignals(True)
        self.af_enable.setChecked(False)
        self.af_enable.blockSignals(False)
        self.fan_mode = 'manual'
        self.state.update({'fanMode': 'manual', 'fanDuty': int(v)})
        core.save_state({'fanMode': 'manual', 'fanDuty': int(v)})
        self.sync_fan_buttons()
        self.fan_msg.setText('正在写入 %s%%…' % v)

        def _run():
            ok, info = core.set_fan('set', -1, v)
            return {'ok': ok, 'info': info}

        self.bg(_run, lambda r: self.fan_msg.setText(
            '风扇占空比已写入 %s%%' % v if r.get('ok') else
            '写入失败：%s' % (r.get('info') or {}).get('error', '未知错误')))

    def do_fan_default(self):
        self.fan_mode = 'default'
        self.state['fanMode'] = 'default'
        core.save_state({'fanMode': 'default'})
        self.sync_fan_buttons()
        self.fan_msg.setText('正在恢复默认…')
        def _run():
            ok, info = core.set_fan('default', -1)
            return {'ok': ok, 'info': info}
        self.bg(_run, lambda r: self.fan_msg.setText(
            '已恢复默认风扇策略' if r.get('ok') else '恢复失败：%s' % r.get('info')))

    def do_autofan_toggle(self, checked):
        self.autofan.update({'enabled': bool(checked)})
        self.af_state.setText('智能调速已启用' if checked else '智能调速已关闭')
        self.fan_mode = 'auto' if checked else 'manual'
        self.state['fanMode'] = self.fan_mode
        core.save_state({'fanMode': self.fan_mode})
        self.sync_fan_buttons()

    def do_autofan_change(self, _=None):
        self.autofan.update({
            'curve': self.af_curve.currentData(),
            'source': self.af_source.currentData(),
            'intervalMs': int(self.af_interval.value()) * 1000})
        self._reset_fan_timer()
        key = self.af_curve.currentData()
        for b in self.curve_buttons:
            b.setProperty('active', 'true' if b.property('curve') == key else 'false')
            b.style().unpolish(b); b.style().polish(b)
        self.custom_box.setVisible(key == 'custom')
        self.refresh_curve()
        self.af_state.setText('配置已保存：%s / %s / %ss'
                              % (self.af_curve.currentText(), self.af_source.currentText(),
                                 self.af_interval.value()))

    # ---------------- 交互：灯效 ----------------
    def sync_rgb_ui(self):
        s = self.rgb_state
        idx = self.rgb_mode.findData(s['mode'])
        self.rgb_mode.blockSignals(True)
        self.rgb_mode.setCurrentIndex(max(0, idx))
        self.rgb_mode.blockSignals(False)
        for i, b in enumerate(self.color_buttons):
            c = s['colors'][i] if i < len(s['colors']) else '#ffffff'
            b.setStyleSheet('background:%s;border:1px solid #2b3040;border-radius:5px;' % c)
        for sl, key in ((self.rgb_speed, 'speed'), (self.rgb_bright, 'brightness'),
                        (self.rgb_leds, 'leds')):
            sl.blockSignals(True)
            sl.setValue(int(s[key]))
            sl.blockSignals(False)
        self.rgb_dir.blockSignals(True)
        self.rgb_dir.setCurrentIndex(int(s['direction']))
        self.rgb_dir.blockSignals(False)
        for key in ('speed', 'brightness', 'leds'):
            self.rgb_vals[key].setText(str(s[key]))
        self.rgb_param_label.setText('速度 %s · 亮度 %s · %s 颗'
                                     % (s['speed'], s['brightness'], s['leds']))
        self.ledstrip.configure(s['colors'], s['leds'], s['speed'],
                                s['direction'], s['brightness'])

    def pick_preset(self, idx):
        p = core.RGB_PRESETS[idx]
        self.rgb_state = {'mode': p['mode'], 'colors': list(p['colors']),
                          'speed': p['speed'], 'brightness': p['brightness'],
                          'leds': p['leds'], 'direction': p['dir']}
        mark_active(self.preset_buttons, 'preset', idx)
        self.state['rgbPreset'] = idx
        self._save_rgb_ui()
        self.sync_rgb_ui()
        self.rgb_msg.setText('已载入「%s」，点「写入硬件」生效。' % p['name'])

    def _save_rgb_ui(self):
        """灯效参数 / 排针 / 预设选择统一一次落盘，退出再进入原样恢复。"""
        self.state['rgb'] = dict(self.rgb_state)
        core.save_state({'rgb': dict(self.rgb_state),
                         'rgbZones': list(self.rgb_zones),
                         'rgbPreset': self.state.get('rgbPreset')})

    def _clear_preset(self):
        """手动改参数 / 关灯后，不再把任何预设显示为选中（由 _save_rgb_ui 落盘）。"""
        for b in getattr(self, 'preset_buttons', []):
            set_active(b, False)
        self.state['rgbPreset'] = None

    def pick_color(self, idx):
        cur = QColor(self.rgb_state['colors'][idx])
        c = pick_color_dialog(self, cur, '选择颜色 %s' % (idx + 1))
        if c.isValid():
            self.rgb_state['colors'][idx] = c.name()
            self._clear_preset()
            self._save_rgb_ui()
            self.sync_rgb_ui()

    def on_rgb_mode(self, _=None):
        self.rgb_state['mode'] = self.rgb_mode.currentData()
        self._clear_preset()
        self._save_rgb_ui()

    def on_rgb_param(self, _=None):
        self.rgb_state.update({
            'speed': self.rgb_speed.value(),
            'brightness': self.rgb_bright.value(),
            'leds': self.rgb_leds.value(),
            'direction': self.rgb_dir.currentData()})
        for key in ('speed', 'brightness', 'leds'):
            self.rgb_vals[key].setText(str(self.rgb_state[key]))
        self.rgb_param_label.setText('速度 %s · 亮度 %s · %s 颗'
                                     % (self.rgb_state['speed'], self.rgb_state['brightness'],
                                        self.rgb_state['leds']))
        self.ledstrip.configure(self.rgb_state['colors'], self.rgb_state['leds'],
                                self.rgb_state['speed'], self.rgb_state['direction'],
                                self.rgb_state['brightness'])
        if self.rgb_state.get('mode') is not None:
            self._clear_preset()
            self._save_rgb_ui()

    def on_zone_change(self, _=None):
        self.rgb_zones = [a for a, cb in self.zone_boxes if cb.isChecked()]
        self._save_rgb_ui()

    def _rgb_payload(self):
        s = self.rgb_state
        zones = self.rgb_zones if len(self.rgb_zones) not in (0, 5) else 'all'
        return {'zones': zones, 'mode': s['mode'], 'colors': s['colors'],
                'speed': s['speed'], 'brightness': s['brightness'],
                'leds': s['leds'], 'direction': s['direction']}

    def do_apply_rgb(self):
        self.rgb_msg.setText('正在写入 ARGB 控制器…')
        payload = self._rgb_payload()
        self._pending_rgb = payload
        self.bg(lambda: core.apply_rgb(payload), self.on_rgb_result)

    def do_rgb_off(self):
        self.rgb_msg.setText('正在关闭全部灯效…')
        payload = {'zones': 'all', 'mode': 16, 'colors': ['#000000'],
                   'speed': 0, 'brightness': 0, 'leds': 30, 'direction': 0}
        self._pending_rgb = payload
        self._clear_preset()
        self.rgb_state = {'mode': 16, 'colors': ['#000000', '#000000', '#000000'],
                          'speed': 0, 'brightness': 0, 'leds': 30, 'direction': 0}
        self._save_rgb_ui()
        self.sync_rgb_ui()
        self.bg(lambda: core.apply_rgb(payload), self.on_rgb_result)

    def on_rgb_result(self, r):
        self.rgb_msg.setText('ARGB 灯效已写入硬件（%s 路）' % len(r.get('applied') or [])
                             if r.get('ok') else '写入失败：%s' % r.get('error'))
        if r.get('ok') and getattr(self, '_pending_rgb', None):
            # 只有真正写成功的参数才会在下次启动时被自动恢复到硬件
            self.state['rgbApplied'] = self._pending_rgb
            core.save_state({'rgbApplied': self._pending_rgb})

    def _led_step(self):
        try:
            self.ledstrip.step()
        except Exception:
            pass

    # ---------------- 交互：动态特效 ----------------
    def pick_live_color(self):
        c = pick_color_dialog(self, QColor(self.live_color), '选择律动基色')
        if c.isValid():
            self.live_color = c.name()
            self.live_color_btn.setStyleSheet(
                'background:%s;border:1px solid #2b3040;border-radius:5px;' % self.live_color)
            self.state['liveColor'] = self.live_color
            core.save_state({'liveColor': self.live_color})
            if hasattr(self, 'effect_preview'):
                self.effect_preview.configure(
                    self.live_mode, [self.live_color],
                    int(self.live_speed.value()) if hasattr(self, 'live_speed') else 90,
                    int(self.live_leds.value()) if hasattr(self, 'live_leds') else 30)

    def on_live_param(self, _=None):
        """仅保存参数；切换 / 重开时由 do_live 统一下发，避免拖动滑块狂写硬件。"""
        self.state['liveSpeed'] = int(getattr(self, 'live_speed', None).value() if
                                      hasattr(self, 'live_speed') else 90)
        core.save_state({'liveSpeed': self.state['liveSpeed']})
        if hasattr(self, 'effect_preview'):
            self.effect_preview.configure(
                self.live_mode, [self.live_color], self.state['liveSpeed'],
                int(self.live_leds.value()) if hasattr(self, 'live_leds') else 30)

    def do_live(self, mode):
        spd = int(self.live_speed.value()) if hasattr(self, 'live_speed') else 90
        cmd = {'mode': mode, 'zones': 'all', 'leds': int(self.live_leds.value()),
               'brightness': int(self.live_bright.value()), 'speed': spd,
               'colors': [self.live_color]}
        self.live_mode = mode
        patch = {'liveMode': mode, 'liveLeds': int(self.live_leds.value()),
                 'liveBrightness': int(self.live_bright.value()),
                 'liveSpeed': spd, 'liveColor': self.live_color}
        self.state.update(patch)
        core.save_state(patch)
        for b in getattr(self, 'live_buttons', []):
            set_active(b, b.property('mode') == mode)
        if hasattr(self, 'effect_preview'):
            self.effect_preview.configure(mode, [self.live_color], spd,
                                          int(self.live_leds.value()))
        self.live_state.setText('正在切换特效…（可能需要几秒启动守护进程）')
        self.bg(lambda: self.daemons.live_command(cmd), self.on_live_result)

    def on_live_result(self, r):
        mode = r.get('mode', 'off')
        names = LIVE_MODE_NAMES
        self.live_state.setText('当前：%s  ·  守护进程：%s  ·  %s'
                                % (names.get(mode, mode),
                                   '运行中' if r.get('running') else '未运行',
                                   r.get('message') or ''))
        for b in self.live_buttons:
            b.setProperty('active', 'true' if b.property('mode') == mode else 'false')
            b.style().unpolish(b)
            b.style().polish(b)

    # ---------------- 交互：场景 ----------------
    def sync_scene_ui(self):
        self.scene_active.setText('当前激活：%s'
                                  % (next((s.get('name') for s in self.scenes.scenes
                                           if s.get('id') == self.scenes.active), '无')))

    def do_scene(self, sid):
        self.scene_msg.setText('正在应用场景…')
        self.bg(lambda: self.scenes.apply(sid)[0], self.on_scene)

    def on_scene(self, r):
        self.scene_msg.setText('\n'.join(r.get('steps') or []) if r.get('ok')
                               else '应用失败：%s' % r.get('error'))
        self.sync_scene_ui()
        self.rebuild_scene_cards()   # 让当前生效场景的卡片高亮
        if r.get('ok'):
            self._sync_after_scene()

    def _sync_after_scene(self):
        """场景会同时改灯效 / 风扇 / 电源，把运行状态与各页按钮同步过来。"""
        s = next((x for x in self.scenes.scenes
                  if x.get('id') == self.scenes.active), None)
        if not s:
            return
        rgb = dict(s.get('rgb') or {})
        if rgb:
            rgb.setdefault('zones', 'all')
            cols = list(rgb.get('colors') or ['#ffffff'])[:3]
            while len(cols) < 3:
                cols.append('#ffffff')
            self.rgb_state = {'mode': rgb.get('mode', 27), 'colors': cols,
                              'speed': rgb.get('speed', 90),
                              'brightness': rgb.get('brightness', 255),
                              'leds': rgb.get('leds', 30),
                              'direction': rgb.get('direction', 0)}
            self._clear_preset()
            self._save_rgb_ui()
            self.state['rgbApplied'] = rgb
            core.save_state({'rgbApplied': rgb})
            self.sync_rgb_ui()
        if (s.get('autoFan') or {}).get('enabled'):
            self.fan_mode = 'auto'
            self.state['fanMode'] = 'auto'
            core.save_state({'fanMode': 'auto'})
            self.sync_fan_buttons()
        if s.get('power'):
            self.state['powerName'] = s['power']
            core.save_state({'powerName': s['power']})

    def do_scene_clear(self):
        self.scenes.clear_active()
        self.sync_scene_ui()
        self.rebuild_scene_cards()
        self.scene_msg.setText('已清除激活状态（未改动硬件）。')

    # ---------------- 交互：外设 ----------------
    def do_privacy(self, checked):
        self.daemons.periph_command({'enabled': bool(checked)})

    def do_periph(self, action):
        self.daemons.periph_command({'action': action})

    # ---------------- 交互：历史 / 系统 ----------------
    # ---------------- 新增交互：主题 / 快捷电源 / 曲线 / 场景 / 警报 ----------------
    # ---------------- 无线设备电量（外部只读引擎） ----------------
    def refresh_battery(self, force=False):
        """调用 --list 查询一次；耗时操作交给后台线程，避免卡住界面。"""
        if not hasattr(self, 'bat_status'):
            return
        if not force and not self.bat_cfg.get('enabled', True):
            return
        if not bat.find_exe():
            self.bat_engine = bat.engine_info()
            self.bat_status.setText('未找到 WirelessBattery.exe 引擎；'
                                    '点「安装 / 更新引擎」一键获取官方便携版。')
            self.render_battery_cards()
            return
        self.bat_status.setText('正在读取无线设备电量…')
        self.bg_once('battery', lambda: bat.poll(timeout=45), self.on_battery)

    def on_battery(self, r):
        if not isinstance(r, dict):
            return
        if not r.get('ok'):
            self.bat_status.setText('读取失败：%s' % r.get('error'))
            self.render_battery_cards()
            return
        self.bat_engine = bat.engine_info()
        self.bat_devices = r.get('devices') or []
        self.bat_notice = r.get('notice') or ''
        self.bat_cfg['lastDevices'] = self.bat_devices
        self.bat_cfg['lastPoll'] = r.get('time') or ''
        bat.save_config(self.bat_cfg)
        self.render_battery_cards()
        self._battery_warn()
        # 电量为低频轮询，立即把读数推到状态栏，不等下一次硬件刷新
        if hasattr(self, 'snapshot'):
            self.snapshot['battery'] = list(self.bat_devices)
            self.snapshot['bat_notice'] = self.bat_notice
            self.snapshot['time'] = time.strftime('%H:%M:%S')
            self.status_tray.update(self.snapshot)
            if hasattr(self, 'statusbar'):
                self.statusbar.set_snapshot(self.snapshot)

    def _battery_warn(self):
        """低电量只提醒一次，电量回到阈值 +10 以上才允许再次提醒。"""
        if not self.bat_cfg.get('warn', True):
            return
        th = int(self.bat_cfg.get('lowThreshold', 15))
        for d in self.bat_devices:
            key = d.get('key') or d.get('name')
            pct = d.get('percent')
            if pct is None or d.get('charging') or d.get('offline') or d.get('asleep'):
                continue
            if pct <= th and key not in self._bat_warned:
                self._bat_warned.add(key)
                msg = '%s 电量仅剩 %d%%' % (d.get('name'), pct)
                self.notify(msg)
                try:
                    self.tray.showMessage('无线设备电量不足', msg)
                except Exception:
                    pass
                core.log('battery 低电量提醒：%s' % msg)
            elif pct > th + 10:
                self._bat_warned.discard(key)

    def render_battery_cards(self):
        if not hasattr(self, 'bat_grid'):
            return
        while self.bat_grid.count():
            item = self.bat_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        devs = list(self.bat_devices or [])
        demo = not devs
        if demo:
            devs = bat.demo_devices()
        pcts = [] if demo else [d.get('percent') for d in devs
                               if isinstance(d.get('percent'), int)]
        self.bat_stats['total'].setText('0' if demo else str(len(devs)))
        self.bat_stats['lowest'].setText(('%d%%' % min(pcts)) if pcts else '--')
        self.bat_stats['low'].setText(str(sum(1 for x in pcts
                                              if x <= int(self.bat_cfg['lowThreshold']))))
        self.bat_stats['charging'].setText(
            '0' if demo else str(sum(1 for d in devs if d.get('charging'))))
        for i, d in enumerate(devs):
            card = theme.BatteryCard(accent=self.accent)
            card.set_data(d)
            self.bat_grid.addWidget(card, i // 4, i % 4)
        engine = self.bat_engine or bat.engine_info()
        if not engine.get('ready'):
            head = '引擎未就绪'
        elif demo:
            head = '%s · 下方为卡片样式预览（示例数据）' % (
                getattr(self, 'bat_notice', '') or '未检测到可读取电量的无线设备')
        else:
            head = '引擎已就绪 · 上次刷新 %s · %d 台设备' % (
                self.bat_cfg.get('lastPoll') or '刚刚', len(devs))
        self.bat_status.setText(head)

    def do_battery_cfg(self, _=None):
        if getattr(self, '_bat_building', False) or not hasattr(self, 'bat_auto'):
            return
        self.bat_cfg = bat.save_config({
            'enabled': bool(self.bat_auto.isChecked()),
            'warn': bool(self.bat_warn.isChecked()),
            'lowThreshold': int(self.bat_threshold.value()),
            'intervalSec': int(self.bat_cfg.get('intervalSec', 60))})
        if hasattr(self, 'timer_bat'):
            self.timer_bat.setInterval(int(self.bat_cfg['intervalSec']) * 1000)
            if self.bat_cfg['enabled']:
                self.timer_bat.start()
            else:
                self.timer_bat.stop()
        self.render_battery_cards()

    def do_battery_install(self):
        self.bat_status.setText('正在下载官方便携版引擎并校验 SHA256…')
        self.bg_once('battery_install', lambda: bat.install_portable(),
                     self.on_battery_install)

    def on_battery_install(self, r):
        self.bat_engine = bat.engine_info()
        if isinstance(r, dict) and r.get('ok'):
            self.notify('无线设备电量引擎已就绪')
            self.refresh_battery(True)
        else:
            err = r.get('error') if isinstance(r, dict) else str(r)
            self.bat_status.setText('安装失败：%s' % err)

    def do_battery_dump(self):
        self.bat_status.setText('正在枚举本机 HID 集合…')
        self.bg_once('battery_dump', lambda: bat.dump(timeout=45),
                     self.on_battery_dump)

    def on_battery_dump(self, r):
        if not (isinstance(r, dict) and r.get('ok')):
            err = r.get('error') if isinstance(r, dict) else str(r)
            self.bat_status.setText('HID 枚举失败：%s' % err)
            return
        try:
            with open(bat.F_DUMP, 'w', encoding='utf-8') as f:
                f.write(r.get('text') or '')
            QDesktopServices.openUrl(QUrl.fromLocalFile(bat.F_DUMP))
            self.notify('HID 集合已导出到 battery_hid_dump.txt')
        except Exception as e:
            self.bat_status.setText('导出失败：%s' % e)
        self.render_battery_cards()

    def do_accent(self, col):
        self.apply_theme(col)
        for b in self.accent_buttons:
            b.setProperty('active', 'true' if b.property('accent') == col else 'false')
            b.style().unpolish(b); b.style().polish(b)
        self.notify('界面主题已切换（不影响主板灯效）')

    def do_quick_power(self, name):
        if not name:
            return
        self.notify('正在切换电源计划：%s…' % name)
        def _run():
            ok, msg = core.set_power(name)
            return {'ok': ok, 'msg': msg, 'active': core.active_power()}
        def _done(r):
            if r.get('active'):
                self._power_name = r['active']
            self.hero_meta['power'].setText(self._power_name)
            self.power_now.setText('当前：%s' % self._power_name)
            if r.get('ok'):
                self.state['powerName'] = self._power_name
                core.save_state({'powerName': self._power_name})
                self.sync_power_buttons()
            self.notify('电源计划已切换为 %s' % self._power_name if r.get('ok')
                        else '切换失败：%s' % r.get('msg'))
        self.bg(_run, _done)

    def do_fan_preset(self, v):
        self.fan_slider.setValue(int(v))
        self.do_set_fan()

    def refresh_curve(self, temp=None, target=None):
        try:
            pts = self.autofan.points()
            self.curve_chart.set_points(pts)
            if temp is None:
                temp = self.autofan.temp_of(core.read_hwmon())
            if isinstance(temp, (int, float)):
                target = target if target is not None else core.AutoFan.target(temp, pts)
            self.curve_chart.set_current(temp, target)
        except Exception as e:
            core.log('refresh_curve: %r' % e)

    def do_curve_pick(self, key):
        idx = self.af_curve.findData(key)
        self.af_curve.blockSignals(True)
        self.af_curve.setCurrentIndex(max(0, idx))
        self.af_curve.blockSignals(False)
        self.custom_box.setVisible(key == 'custom')
        for b in self.curve_buttons:
            b.setProperty('active', 'true' if b.property('curve') == key else 'false')
            b.style().unpolish(b); b.style().polish(b)
        self.do_autofan_change()
        self.refresh_curve()
        self.notify('调速曲线：%s' % self.af_curve.currentText())

    def do_custom_point(self, _=None):
        pts = [[t, int(sl.value())] for t, sl in self.custom_sliders]
        self.autofan.update({'curve': 'custom', 'custom': pts})
        self.refresh_curve()

    def do_interval(self, ms):
        self.set_interval(ms)
        for b in self.interval_buttons:
            b.setProperty('active', 'true' if b.property('ms') == ms else 'false')
            b.style().unpolish(b); b.style().polish(b)
        self.interval_hint.setText('当前：%s 秒' % (int(ms) / 1000))

    def do_history_range(self, minutes):
        self.prefs['historyRange'] = int(minutes)
        core.save_prefs({'historyRange': int(minutes)})
        for b in self.range_buttons:
            b.setProperty('active', 'true' if b.property('minutes') == minutes else 'false')
            b.style().unpolish(b); b.style().polish(b)
        self.update_history_chart()
        self.notify('历史范围：%s' % dict(((60, '1 小时'), (360, '6 小时'),
                                          (1440, '24 小时'))).get(minutes, minutes))

    def update_history_chart(self):
        pts = self.history.range_points(int(self.prefs['historyRange']))
        series = [('处理器', '#ff3b30', [p.get('cpu') for p in pts]),
                  ('显卡', '#21d4fd', [p.get('gpu') for p in pts]),
                  ('主板', '#b16cff', [p.get('mobo') for p in pts])]
        self.hist_chart.set_series(series)

    def do_alert_save(self):
        patch = {
            'enabled': bool(self.alert_enabled.isChecked()),
            'source': self.alert_source.currentData(),
            'threshold': int(self.alert_threshold.value()),
            'durationSec': int(self.alert_duration.value()),
            'autoFan': bool(self.alert_fan.isChecked()),
        }
        self.history.set_config(patch)
        self.notify('警报设置已保存（阈值 %s°C / 持续 %s 秒）'
                    % (patch['threshold'], patch['durationSec']))

    def do_scene_save(self):
        name = self.scene_name.text().strip()
        mode = self.scene_rgb.currentData()
        preset = next((p for p in core.RGB_PRESETS if p['mode'] == mode), None)
        rgb = ({'mode': mode, 'colors': list(preset['colors']), 'speed': preset['speed'],
                'brightness': preset['brightness'], 'leds': preset['leds'], 'direction': preset['dir']}
               if preset else {'mode': 16, 'colors': ['#000000'], 'speed': 0,
                               'brightness': 0, 'leds': 30, 'direction': 0})
        power = self.scene_power.currentData() or None
        fan = self.scene_fan.currentData()
        scene = {
            'name': name, 'icon': '★',
            'desc': '%s · %s · %s' % (power or '保持电源',
                                     self.scene_fan.currentText(), self.scene_rgb.currentText()),
            'power': power,
            'autoFan': {'enabled': True, 'source': 'cpu_package',
                        'curve': fan, 'intervalMs': 3000},
            'rgb': rgb,
        }
        sel = self.scene_sel if self.scene_sel and self.scene_sel.startswith('custom-') else None
        if sel:
            scene['id'] = sel
        r = self.scenes.save_custom(scene)
        if not r.get('ok'):
            self.notify(r.get('error') or '保存失败')
            return
        self.scene_sel = r['id']
        self.rebuild_scene_cards()
        self.notify('场景「%s」已保存' % name)

    def do_scene_delete(self):
        sid = self.scene_del.currentData()
        if not sid:
            self.notify('没有可删除的自定义场景')
            return
        r = self.scenes.delete_custom(sid)
        if not r.get('ok'):
            self.notify(r.get('error') or '删除失败')
            return
        self.scene_sel = None
        self.rebuild_scene_cards()
        self.sync_scene_ui()
        self.notify('自定义场景已删除')

    def do_history_clear(self):
        self.history.clear()
        self.alert_list.clear()

    def do_start_hwmon(self):
        """启动本机 X99 硬件监控守护，让温度/转速/风扇控制恢复实时。"""
        if self._hwmon_starting:
            return
        self._hwmon_starting = True
        self.hwmon_msg.setText('正在启动 X99 硬件监控…')
        self.hwmon_btn.setText('正在启动硬件监控…')
        self.hwmon_btn.setEnabled(False)

        def _run():
            # 手动启动同样先保证提权任务存在，否则只能读到 GPU 温度
            self._ensure_daemon_task()
            r = core.start_hwmon_daemon()
            if not r.get('ok'):
                return r
            time.sleep(4)
            hw = core.read_hwmon()
            health = core.hwmon_health(hw, log_change=False)
            r.update({'fresh': hw.get('fresh'), 'ageSec': hw.get('ageSec'),
                      'health': health})
            return r

        def _done(r):
            self._hwmon_starting = False
            health = r.get('health') or {}
            if not r.get('ok'):
                self.hwmon_msg.setText('启动失败：%s' % r.get('error'))
            elif health.get('level') == 'degraded':
                self.hwmon_msg.setText(
                    '监控进程已启动，但未枚举到 CPU/Super I/O（%s）。'
                    '多为 PawnIO 驱动缺失，请到「设置关于 → 数据源与兼容性」一键检测修复。'
                    % health.get('reason', ''))
                core.log('启动后校验失败（假成功）: %s' % health.get('reason'))
            elif r.get('fresh'):
                self.hwmon_msg.setText('硬件监控已启动，数据已恢复实时。')
            else:
                self.hwmon_msg.setText('硬件监控已启动，正在等待首轮采集（约 10 秒）…')

        self.bg(_run, _done)

    # ---------------- 一键检测并修复（设置关于 → 数据源与兼容性） ----------------
    def do_selfcheck_fix(self):
        """四层自检 + 自动修复，结果一次性展示，可复制 / 导出报告。"""
        box = QMessageBox(self)
        box.setWindowTitle('一键检测并修复')
        box.setText(
            '将对本机做一次完整自检：\n'
            '① 系统与平台（系统版本 / CPU / 主板 / BIOS）\n'
            '② PawnIO 内核驱动状态\n'
            '③ 提权计划任务与采集进程令牌\n'
            '④ 传感器枚举（CPU 温度 / Super I/O / 风扇 / 控制通道）\n\n'
            '检测后会自动修复：部署采集守护程序、注册提权计划任务、'
            '结束普通权限实例并以提权身份重启采集。\n'
            '注册任务 / 提权启动可能出现 UAC 授权提示，点「是」即可。\n\n'
            '若判定缺少 PawnIO 驱动，会单独再问你一次是否安装（从官方源下载）。\n\n'
            '是否继续？')
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.Yes)
        box.setStyleSheet(self._dialog_qss())
        theme.style_top_level(box, self.accent)
        if box.exec() != QMessageBox.Yes:
            return

        self.selfcheck_btn.setEnabled(False)
        self.selfcheck_btn.setText('正在检测并修复（约 20~60 秒）…')
        self.pawnio_status.setText('一键检测：正在采集系统信息并检查驱动 / 任务 / 进程…')
        self.notify('一键检测已开始')
        core.log('用户触发一键检测并修复')

        def _run():
            try:
                return core.autofix(allow_driver=False, wait=45)
            except Exception as e:
                return {'ok': False, 'steps': [],
                        'error': '%r\n%s' % (e, traceback.format_exc())}

        def _done(r):
            self.selfcheck_btn.setEnabled(True)
            self.selfcheck_btn.setText('一键检测并修复（温度 / 风扇读不到）')
            try:
                self.refresh_pawnio_status()
            except Exception:
                pass
            self._show_selfcheck_result(r)

        self.bg(_run, _done)

    def _show_selfcheck_result(self, r):
        if r.get('error') and not r.get('after'):
            self.pawnio_status.setText('一键检测失败：%s' % r.get('error'))
            msgbox('一键检测失败：\n%s' % r.get('error'))
            return
        after = r.get('after') or {}
        summary = after.get('summary') or {}
        steps = r.get('steps') or []
        level = summary.get('level')
        head = {'ok': '全部通过：CPU 温度 / Super I/O / 风扇通道均正常。',
                'warn': '可用，但存在需要留意的项目（见下方「[注意]」）。',
                'fail': '仍存在阻断问题（见下方「[异常]」），按说明处理后可重试。'
                }.get(level, '检测完成。')

        lines = [head, '']
        lines.append('== 自动修复步骤 ==')
        if steps:
            for st in steps:
                lines.append('%s %s%s'
                             % ('[成功]' if st.get('ok') else '[失败]',
                                st.get('title'),
                                ('：%s' % st['detail']) if st.get('detail') else ''))
        else:
            lines.append('（未执行修复动作）')
        lines.append('')
        lines.append(core.selfcheck_report(after))
        driver = (after.get('driver') or {})
        if driver.get('needed') and not driver.get('installed'):
            lines.append('')
            lines.append('提示：尚缺 PawnIO 驱动。可在「数据源与兼容性」点'
                         '「检测 / 安装 PawnIO 驱动」，或直接重跑本功能并允许安装。')
        text = '\n'.join(lines)

        if level == 'ok':
            self.pawnio_status.setText('一键检测：全部通过，提权采集与传感器枚举均正常。')
        else:
            self.pawnio_status.setText(
                '一键检测：异常 %s 项 / 注意 %s 项。详见「一键检测并修复」结果窗口。'
                % (summary.get('fails'), summary.get('warns')))
        core.log('一键检测完成: level=%s fails=%s warns=%s'
                 % (level, summary.get('fails'), summary.get('warns')))

        dlg = QDialog(self)
        dlg.setWindowTitle('一键检测并修复 · 结果')
        dlg.setWindowIcon(make_icon())
        self._style_dialog(dlg)
        dlg.setMinimumSize(820, 620)
        v = QVBoxLayout(dlg)
        tip = QLabel('下面是从本机实采的结论，换其他 X99 主板同样适用。'
                     '需要反馈问题时点「复制报告」，提交前请自行删除主机名 / 用户名。')
        tip.setObjectName('dim')
        tip.setWordWrap(True)
        v.addWidget(tip)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        view.setStyleSheet(
            'QPlainTextEdit { background:#0a0d13; color:#cdd6e6; '
            'font-family:Consolas,monospace; font-size:11px; border:1px solid #2b3242; }')
        v.addWidget(view, 1)
        row = QHBoxLayout()
        b_copy = QPushButton('复制报告')
        b_copy.clicked.connect(lambda: (
            QApplication.clipboard().setText(text),
            self.notify('检测报告已复制到剪贴板')))
        b_tree = QPushButton('导出硬件检测报告')
        b_tree.setObjectName('ghost')
        b_tree.setToolTip('当温度/风扇仍读不到时，导出 LHM 原生硬件树反馈')
        b_tree.clicked.connect(lambda: (dlg.accept(), self.do_export_hw_report()))
        b_retry = QPushButton('再检测一次')
        b_retry.setObjectName('ghost')
        b_retry.clicked.connect(lambda: (dlg.accept(), self.do_selfcheck_fix()))
        b_close = QPushButton('关闭')
        b_close.clicked.connect(dlg.accept)
        row.addStretch(1)
        row.addWidget(b_copy); row.addWidget(b_tree)
        row.addWidget(b_retry); row.addWidget(b_close)
        v.addLayout(row)
        dlg.exec()

    # ---------------- PawnIO 内核驱动（LHM 0.9.5+ 依赖） ----------------
    def refresh_pawnio_status(self):
        try:
            st = pawnio.status()
            label = ('驱动类型：%s  ·  PawnIO：%s  ·  LHM：%s\n%s'
                     % (st['driverType'], '已安装' if st['installed'] else '未安装',
                        st['lhmPath'] or '未找到', st['message']))
        except Exception as e:
            label = 'PawnIO 状态检测失败：%r' % e
        self.pawnio_status.setText(label)

    def do_pawnio_fix(self):
        st = pawnio.status()
        if st.get('ready'):
            self.refresh_pawnio_status()
            msgbox('当前无需处理：\n' + st['message'])
            return
        box = QMessageBox(self)
        box.setWindowTitle('安装 PawnIO 驱动')
        box.setText(st['message'] +
                    '\n\n是否从官方 GitHub 下载安装包，并在随后弹出的 UAC 提示中'
                    '以管理员身份静默安装？（2.2.0 官方签名版，返回码 3010 按成功处理）')
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.Yes)
        box.setStyleSheet(self._dialog_qss())
        theme.style_top_level(box, self.accent)
        if box.exec() != QMessageBox.Yes:
            self.pawnio_status.setText(
                '已取消。也可自行从 pawnio.eu 下载 PawnIO_setup.exe，'
                '放到程序目录后点此按钮重试。')
            return

        self.pawnio_fix.setEnabled(False)
        self.pawnio_status.setText('正在下载官方安装包并静默安装（请留意 UAC 授权提示）…')

        def _run():
            return pawnio.repair(allow_download=True)

        def _done(r):
            self.pawnio_fix.setEnabled(True)
            if r.get('ok'):
                text = ('PawnIO 安装完成。' +
                        ('系统提示需要重启，重启后再启动硬件监控即可。'
                         if r.get('reboot') else
                         '点「总览 → 启动硬件监控」重新枚举 CPU / 风扇。'))
                self.hwmon_msg.setText(text)
                msgbox(text)
            else:
                self.pawnio_status.setText('PawnIO 安装失败：%s' % r.get('error'))
                msgbox('PawnIO 安装失败：%s\n\n可手动下载：https://pawnio.eu/'
                       % r.get('error'))
            self.refresh_pawnio_status()

        self.bg(_run, _done)

    def do_export_hw_report(self):
        """导出 LHM 原生硬件树 + hwmon 快照，供Issue定位 SuperIO 探测问题。"""
        self.tree_btn.setEnabled(False)
        self.tree_btn.setText('正在导出硬件检测报告…')

        def _done(report):
            self.tree_btn.setEnabled(True)
            self.tree_btn.setText('导出硬件检测报告（排查温度/风扇读不到）')
            dlg = QDialog(self)
            dlg.setWindowTitle('硬件检测报告 · 可复制提交到 Issue')
            dlg.setWindowIcon(make_icon())
            self._style_dialog(dlg)
            dlg.setMinimumSize(760, 560)
            v = QVBoxLayout(dlg)
            tip = QLabel('下面是 LibreHardwareMonitor 原生探测结果 + 数据快照。'
                         '若温度/风扇读不到，请把「硬件树」整段贴到 Issue——'
                         '它能直接显示 SuperIO 是否枚举、以及是否因 I/O 地址被丢弃。'
                         '提交前请自行删除主机名 / 用户名 / 路径。')
            tip.setObjectName('dim'); tip.setWordWrap(True)
            v.addWidget(tip)
            box = QPlainTextEdit()
            box.setReadOnly(True)
            box.setPlainText(report)
            box.setStyleSheet(
                'QPlainTextEdit { background:#0a0d13; color:#cdd6e6; '
                'font-family:Consolas,monospace; font-size:11px; border:1px solid #2b3242; }')
            v.addWidget(box, 1)
            row = QHBoxLayout()
            b_copy = QPushButton('全部复制')
            b_copy.clicked.connect(lambda: (
                QApplication.clipboard().setText(box.toPlainText()),
                self.notify('硬件检测报告已复制到剪贴板')))
            b_close = QPushButton('关闭')
            b_close.clicked.connect(dlg.accept)
            row.addStretch(1); row.addWidget(b_copy); row.addWidget(b_close)
            v.addLayout(row)
            dlg.exec()

        def _run():
            try:
                return core.hw_diagnostic_report()
            except Exception as e:
                return '导出失败: %s\n%s' % (e, traceback.format_exc())

        self.bg(_run, _done)

    def do_power(self):
        name = self.power_combo.currentText()
        self.power_now.setText('正在应用 %s…' % name)

        def _run():
            ok, msg = core.set_power(name)
            return {'ok': ok, 'msg': msg, 'active': core.active_power()}

        def _done(r):
            if r.get('active'):
                self._power_name = r['active']
            self.power_now.setText('当前：%s%s' % (
                self._power_name,
                '' if r.get('ok') else '（切换失败：%s）' % r.get('msg')))
            if r.get('ok'):
                self.state['powerName'] = self._power_name
                core.save_state({'powerName': self._power_name})
                self.sync_power_buttons()

        self.bg(_run, _done)

    def do_autostart(self, checked):
        fn = core.autostart_enable if checked else core.autostart_disable
        self.auto_msg.setText('正在设置开机自启…')
        def _run():
            r = fn()
            return r
        self.bg(_run, lambda r: self.auto_msg.setText(
            '开机自启已开启' if r.get('ok') and r.get('enabled') else
            ('开机自启已关闭' if r.get('ok') else '设置失败：%s' % r.get('error'))))

    def do_restore_toggle(self, checked):
        on = bool(checked)
        self.state['restoreHardware'] = on
        core.save_state({'restoreHardware': on})
        self.notify('启动时恢复上次硬件设置：%s' % ('开启' if on else '关闭'))

    # ---------------- 系统状态栏（托盘）设置 ----------------
    def _mini_payload(self, s):
        """统一快照 → 旧 OSD 悬浮窗字段（保留兼容入口，不再作为主信息载体）。"""
        return {
            'cpu': fmt(s.get('cpu_temp'), 0, '°C'),
            'gpu': fmt(s.get('gpu_temp'), 0, '°C'),
            'fan': fmt(s.get('fan'), 0, '%'),
            'kpm': fmt(s.get('kpm')),
            'cpm': fmt(s.get('cpm')),
            'ponline': s.get('ponline') if s.get('ponline') is not None else '--',
            'u_cpu': s.get('cpu'), 'u_gpu': s.get('gpu'), 'u_mem': s.get('mem'),
            'hist': s.get('hist'), 'live': bool(s.get('ok'))}

    def do_tray_metric(self, _=None):
        if hasattr(self, 'status_tray') and hasattr(self, 'tray_metric_combo'):
            key = self.tray_metric_combo.currentData()
            if key:
                self.status_tray.set_metric(key)

    def do_tray_dynamic(self, checked):
        if hasattr(self, 'status_tray') and self.status_tray.dynamic != bool(checked):
            self.status_tray.set_dynamic(checked)

    def do_tray_tip(self, checked):
        if hasattr(self, 'status_tray') and self.status_tray.detailed != bool(checked):
            self.status_tray.set_detailed(checked)

    def sync_tray_ui(self):
        """托盘菜单改动后反向同步设置页控件（避免信号回环用 blockSignals）。"""
        if not hasattr(self, 'tray_metric_combo') or not hasattr(self, 'status_tray'):
            return
        t = self.status_tray
        i = self.tray_metric_combo.findData(t.metric)
        if i >= 0 and i != self.tray_metric_combo.currentIndex():
            self.tray_metric_combo.blockSignals(True)
            self.tray_metric_combo.setCurrentIndex(i)
            self.tray_metric_combo.blockSignals(False)
        for chk, val in ((self.tray_dyn_chk, t.dynamic),
                         (self.tray_tip_chk, t.detailed)):
            if chk.isChecked() != val:
                chk.blockSignals(True)
                chk.setChecked(val)
                chk.blockSignals(False)

    def do_mini(self, checked):
        self.set_mini_visible(checked)

    def set_mini_visible(self, visible):
        """悬浮窗显隐统一入口：保证设置页开关与托盘菜单状态同步。"""
        visible = bool(visible)
        self.mini.setVisible(visible)
        try:
            self.settings.setValue('mini_visible', visible)
        except Exception:
            pass
        if hasattr(self, 'status_tray'):
            self.status_tray.sync_mini(visible)
        if hasattr(self, 'mini_chk') and self.mini_chk.isChecked() != visible:
            self.mini_chk.blockSignals(True)
            self.mini_chk.setChecked(visible)
            self.mini_chk.blockSignals(False)

    # ---------------- 关于 / 捐赠 / GitHub 自动更新 ----------------
    def _dialog_qss(self):
        """弹窗 overlay：主窗口 QSS 不负责 QDialog 底色，这里补深色背景。"""
        return self.styleSheet() + (
            '\nQDialog { background: #0d1016; color: #e9ecf4; }\n'
            'QDialog QLabel { color: #dfe4ee; }\n'
            'QDialog QLabel#dim { color: #9aa3b5; }\n'
            'QDialog QCheckBox { color: #c9d0dc; }\n'
            'QDialog QPlainTextEdit, QDialog QTextEdit { background: #0b0e14;'
            ' border: 1px solid #212632; border-radius: 6px; color: #dfe4ee; }\n'
            'QDialog QPushButton { min-height: 18px; }\n')

    def _style_dialog(self, dlg):
        """弹窗是独立顶层窗口：样式表 + 深色调色板 + 深色标题栏都要单独补。"""
        theme.style_top_level(dlg, self.accent, self._dialog_qss())
        return dlg

    def maybe_show_welcome(self):
        """首次启动展示作者 / 捐赠说明，之后只在偏好里记录一次。"""
        if bool(self.prefs.get('welcomeShown')):
            return
        # 验收 / 截图脚本用隔离实例，弹框会挡住自动化，直接跳过
        if (os.environ.get('WB_SKIP_WELCOME') == '1' or
                os.environ.get('WB_INSTANCE_KEY') or
                os.environ.get('WB_NATIVE_SMOKE_MS')):
            return

        dlg = QDialog(self)
        dlg.setWindowTitle('欢迎使用 ' + brandmod.APP_NAME)
        dlg.setWindowIcon(make_icon())
        self._style_dialog(dlg)
        dlg.setFixedSize(520, 430)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(9)

        title = QLabel('欢迎使用 ' + brandmod.APP_NAME)
        title.setObjectName('pageTitle')
        v.addWidget(title)
        sub = QLabel('v%s  ·  作者 %s  ·  GPL-3.0' %
                     (up.APP_VERSION, up.APP_AUTHOR))
        sub.setObjectName('dim')
        v.addWidget(sub)
        body = QLabel(
            '这个控制台是为 X99 本机硬件一行行写出来的：温度、风扇、ARGB、'
            '外设、状态栏托盘与自动更新，全部走真实硬件，不是模拟数据。\n\n'
            '从第一版到现在，作者已经消耗了 N 多 TOKEN（还有不少通宵）。'
            '如果它帮你省了时间，欢迎扫码捐赠，支持作者继续更新。')
        body.setObjectName('dim')
        body.setWordWrap(True)
        body.setStyleSheet('font-size: 12px;')
        v.addWidget(body)

        pm = QPixmap(getattr(self, '_donate_path', '') or '')
        if not pm.isNull():
            pic = QLabel()
            pic.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            pic.setPixmap(pm.scaled(260, 195, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))
            pic.setToolTip('点击放大收款码')
            pic.setCursor(Qt.CursorShape.PointingHandCursor)
            pic.mousePressEvent = lambda _e: self.show_donate()
            v.addWidget(pic, 0, Qt.AlignmentFlag.AlignHCenter)
        else:
            hint = QLabel('（捐赠码资源未找到，可在「设置关于」页查看）')
            hint.setObjectName('dim')
            hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            v.addWidget(hint)

        cb = QCheckBox('以后不再显示')
        cb.setChecked(True)
        v.addWidget(cb)

        row = QHBoxLayout(); row.setSpacing(8)
        b0 = QPushButton('捐赠码大图'); b0.setObjectName('ghost')
        b0.clicked.connect(self.show_donate)
        b1 = QPushButton('项目主页'); b1.setObjectName('ghost')
        b1.clicked.connect(self.open_homepage)
        b2 = QPushButton('开始使用'); b2.setObjectName('primary')
        b2.clicked.connect(dlg.accept)
        row.addWidget(b0); row.addWidget(b1); row.addStretch(1); row.addWidget(b2)
        v.addLayout(row)

        def _done(_):
            if cb.isChecked():
                self.prefs['welcomeShown'] = True
                core.save_prefs({'welcomeShown': True})

        dlg.finished.connect(_done)
        dlg.exec()

    def set_auto_update(self, checked):
        self.prefs['autoUpdate'] = bool(checked)
        core.save_prefs({'autoUpdate': bool(checked)})
        self.notify('启动自动检查更新：%s' % ('开启' if checked else '关闭'))

    def show_donate(self):
        """放大展示捐赠收款码（支付宝 / 微信），图片来自随包资源。"""
        pm = QPixmap(getattr(self, '_donate_path', '') or '')
        if pm.isNull():
            return
        dlg = QDialog(self)
        dlg.setWindowTitle('支持 %s · 捐赠' % up.APP_AUTHOR)
        dlg.setWindowIcon(make_icon())
        self._style_dialog(dlg)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(9)
        lab = QLabel()
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lab.setPixmap(pm.scaled(720, 540, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation))
        v.addWidget(lab)
        tip = QLabel('支付宝 / 微信扫码 · 感谢支持 %s 的开发维护'
                     % brandmod.APP_NAME)
        tip.setObjectName('dim')
        tip.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(tip)
        b = QPushButton('关闭')
        b.setObjectName('ghost')
        b.setFixedWidth(120)
        b.clicked.connect(dlg.accept)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        dlg.exec()

    def open_homepage(self):
        QDesktopServices.openUrl(QUrl(up.REPO_URL))

    # ---------------- 开源社区：问题反馈 / 捐赠名单 ----------------
    def _scrub(self, text):
        """诊断文本脱敏：去掉本机用户名目录、UNC 路径与主机名。"""
        s = str(text or '')
        # 盘符路径 / UNC 路径：从路径起点一直替换到行尾（日志里路径通常在末尾），
        # 避免 C:\Users\<用户名>\...\SYSTEM CONTROL 这类带空格目录被拆漏。
        s = re.sub(r'(?i)[a-z]:[\\/].*$', '<路径>', s)
        s = re.sub(r'\\\\.*$', '<路径>', s)
        try:
            host = (os.environ.get('COMPUTERNAME') or '').strip()
            if host:
                s = s.replace(host, '<主机>')
        except Exception:
            pass
        return s

    def _feedback_env(self):
        """只收集版本 / 系统 / 数据源状态与健康日志，不含主机名、用户名、路径。"""
        import platform
        try:
            import PySide6
            pv = PySide6.__version__
        except Exception:
            pv = '-'
        try:
            hw = core.read_hwmon()
            h = core.hwmon_health(hw, log_change=False)
            health = ('%s | CPU=%s SuperIO=%s 风扇=%s 控制=%s'
                      % (h.get('level', '?'), h.get('cpu', 0) or 0,
                         h.get('superio', '') or '-', h.get('fans', 0) or 0,
                         h.get('controls', 0) or 0))
        except Exception:
            health = '读取失败'
        try:
            st = pawnio.status()
            pio = ('%s · %s' % (st.get('driverType') or '未知',
                                '已安装' if st.get('installed') else '未安装'))
        except Exception:
            pio = '未知'
        lines = []
        try:
            if os.path.isfile(LOG):
                tail = open(LOG, encoding='utf-8', errors='replace').read().splitlines()[-80:]
                keys = ('数据源状态', 'PawnIO', '硬件检测', '自动更新', '旧目录整合')
                lines = [self._scrub(x) for x in tail if any(k in x for k in keys)]
        except Exception:
            pass
        return {'os': 'Windows %s' % platform.release(),
                'python': sys.version.split()[0], 'pyside': pv,
                'mode': '安装版' if core.FROZEN else '源码运行',
                'health': health, 'pawnio': pio, 'log': lines}

    def feedback_issue(self):
        """打开预填环境信息的 GitHub 新建 Issue 页；是否提交由用户决定。"""
        QDesktopServices.openUrl(QUrl(up.feedback_url(self._feedback_env())))
        self.notify('已打开 GitHub 新建 Issue 页（预填环境信息，是否提交由你决定）')

    def copy_diagnostics(self):
        txt = up.diagnostics(self._feedback_env())
        QApplication.clipboard().setText(txt)
        self.notify('诊断信息已复制到剪贴板（已脱敏，可直接粘贴到 Issue）')

    def show_donors(self):
        """弹窗展示 GitHub 社区维护的捐赠名单，后台拉取不阻塞界面。"""
        dlg = QDialog(self)
        dlg.setWindowTitle('捐赠名单 · 由开源社区维护')
        dlg.setWindowIcon(make_icon())
        self._style_dialog(dlg)
        dlg.setMinimumSize(500, 430)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(8)
        t = QLabel('感谢每一位支持者')
        t.setObjectName('pageTitle')
        v.addWidget(t)
        sub = QLabel('名单维护在仓库 docs/DONORS.md，通过 Issue / PR 上榜，'
                     '更新后无需升级软件。')
        sub.setObjectName('dim'); sub.setWordWrap(True)
        v.addWidget(sub)
        st = QLabel('正在从 GitHub 读取名单…')
        st.setObjectName('hint'); st.setWordWrap(True)
        v.addWidget(st)
        lst = QListWidget()
        lst.setAlternatingRowColors(True)
        lst.setMinimumHeight(180)
        v.addWidget(lst, 1)
        self._donors_dlg, self._donors_status, self._donors_list = dlg, st, lst

        def refresh():
            st.setText('正在从 GitHub 读取名单…')
            self.bg(up.fetch_donors, self.on_donors_result)

        row = QHBoxLayout(); row.setSpacing(8)
        br = QPushButton('刷新名单'); br.setObjectName('ghost')
        br.clicked.connect(refresh)
        bj = QPushButton('申请上榜'); bj.setObjectName('ghost')
        bj.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(up.DONORS_JOIN_URL)))
        bg_ = QPushButton('在 GitHub 查看'); bg_.setObjectName('ghost')
        bg_.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(up.DONORS_URL)))
        bc = QPushButton('关闭'); bc.setObjectName('primary')
        bc.clicked.connect(dlg.accept)
        for b in (br, bj, bg_):
            row.addWidget(b)
        row.addStretch(1); row.addWidget(bc)
        v.addLayout(row)

        def _closed(_):
            self._donors_dlg = None
        dlg.finished.connect(_closed)
        refresh()
        dlg.exec()

    def on_donors_result(self, r):
        dlg = getattr(self, '_donors_dlg', None)
        if dlg is None or not dlg.isVisible():
            return
        st, lst = self._donors_status, self._donors_list
        r = r or {}
        if not r.get('ok'):
            st.setText('读取失败：%s\n可点「在 GitHub 查看」打开名单文件。'
                       % r.get('error', '未知错误'))
            return
        entries = r.get('entries') or []
        st.setText('共 %d 位支持者 · 读取于 %s'
                   % (len(entries), r.get('fetched') or '-'))
        lst.clear()
        if not entries:
            lst.addItem('名单暂空 —— 欢迎成为第一位上榜的支持者')
            return
        for e in entries:
            note = ('  ·  ' + e['note']) if e.get('note') else ''
            lst.addItem('%s   %s%s' % (e.get('date') or '',
                                       e.get('name') or '', note))

    def open_release_page(self):
        QDesktopServices.openUrl(QUrl(getattr(self, '_upd_html', up.RELEASES_URL)))

    def _upd_style(self, new):
        """有新版本时把状态行切成青色高亮，其余情况用普通灰字。"""
        if not hasattr(self, 'upd_status'):
            return
        self.upd_status.setObjectName('updNew' if new else 'updIdle')
        self.upd_status.style().unpolish(self.upd_status)
        self.upd_status.style().polish(self.upd_status)

    def check_update(self, silent=False):
        """后台检查 GitHub 最新 Release；silent 时只在发现新版本后提示。"""
        w = getattr(self, '_upd_worker', None)
        if w is not None:
            try:
                if w.isRunning():
                    if not silent:
                        self.notify('正在检查更新，请稍候')
                    return
            except RuntimeError:
                pass
        self._upd_silent = bool(silent)
        self._upd_style(False)
        if not silent:
            self.upd_status.setText('更新：正在查询 GitHub Release…')
        # 保留引用直到下一次检查，避免线程仍在运行时对象被 Python 回收
        w = _UpdateCheck()
        self._upd_worker = w
        w.result.connect(self.on_update_result)
        w.start()

    def on_update_result(self, info):
        info = info or {}
        silent = getattr(self, '_upd_silent', False)
        self._upd_style(bool(info.get('ok') and info.get('newer')))
        if not info.get('ok'):
            self.upd_status.setText('更新：%s（点击「检查更新」重试）'
                                    % info.get('error', '未知错误'))
            self.upd_actions.hide()
            if not silent:
                self.notify('检查更新失败：%s' % info.get('error', ''))
            return
        self._upd_info = info
        self._upd_html = info.get('html_url') or up.RELEASES_URL
        tag = info.get('tag') or info.get('version') or ''
        pub = info.get('published') or ''
        if not info.get('newer'):
            self.upd_status.setText('更新：已是最新版本 v%s（%s）'
                                    % (up.APP_VERSION, pub or 'GitHub'))
            self.upd_actions.hide()
            if not silent:
                self.notify('已是最新版本 v%s' % up.APP_VERSION)
            return
        notes = ' '.join((info.get('body') or '').split())[:150]
        txt = '更新：发现新版本 %s%s' % (tag, (' · ' + pub) if pub else '')
        if info.get('installer'):
            txt += ' · %s' % up.human_size(info['installer']['size'])
        if notes:
            txt += '\n' + notes
        self.upd_status.setText(txt)
        self.upd_status.setToolTip(info.get('body') or '')
        self.upd_actions.show()
        self.set_status('发现新版本 %s' % tag, 'on')
        self.notify('发现新版本 %s，可在「设置关于」页下载' % tag)

    def download_update(self):
        info = getattr(self, '_upd_info', None) or {}
        asset = info.get('installer')
        if not asset:
            self.notify('该版本没有可下载的安装包，请打开发布页查看')
            self.open_release_page()
            return
        w = getattr(self, '_upd_dl_worker', None)
        if w is not None:
            try:
                if w.isRunning():
                    self.notify('正在下载中，请稍候')
                    return
            except RuntimeError:
                pass
        self.upd_dl.setEnabled(False)
        self.upd_status.setText('更新：正在下载 %s … 0%%' % asset['name'])
        w = _UpdateDownload(asset,
                            os.path.join(os.path.expanduser('~'), 'Downloads'),
                            cancel=lambda: bool(getattr(self, '_closing', False)))
        self._upd_dl_worker = w
        w.progress.connect(self.on_update_progress)
        w.result.connect(self.on_update_downloaded)
        w.start()

    def on_update_progress(self, p):
        self.upd_status.setText('更新：正在下载新版本 … %d%%' % int(p))

    def on_update_downloaded(self, r):
        r = r or {}
        self.upd_dl.setEnabled(True)
        if not r.get('ok'):
            self.upd_status.setText('更新：下载失败 %s' % r.get('error', ''))
            self.notify('下载失败')
            return
        path = r['path']
        self.upd_status.setText('更新：已下载 %s (%s)\n%s'
                                % (os.path.basename(path),
                                   up.human_size(r.get('size')), path))
        box = QMessageBox(self)
        box.setWindowTitle(brandmod.APP_NAME)
        box.setIcon(QMessageBox.Icon.Information)
        box.setText('新版本安装包已下载完成：\n%s\n\n是否现在打开？'
                    % os.path.basename(path))
        box.setStandardButtons(QMessageBox.StandardButton.Yes |
                               QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.Yes)
        box.setStyleSheet(self._dialog_qss())
        theme.style_top_level(box, self.accent)
        if box.exec() == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_log(self):
        try:
            if not os.path.isfile(LOG):
                open(LOG, 'a', encoding='utf-8').close()
            QDesktopServices.openUrl(QUrl.fromLocalFile(LOG))
        except Exception:
            pass

    def open_dir(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(core.ROOT))


# ---------------------------------------------------------------------------
# 关机 / 注销拦截
# ---------------------------------------------------------------------------
try:
    import ctypes as _ct
    import ctypes.wintypes as _wt

    class _WinMSG(_ct.Structure):
        _fields_ = [('hwnd', _wt.HWND), ('message', _wt.UINT),
                    ('wParam', _wt.WPARAM), ('lParam', _wt.LPARAM),
                    ('time', _wt.DWORD), ('pt', _wt.POINT)]
except Exception:                                    # 非 Windows 直接跳过
    _WinMSG = None


class _SessionEndFilter(QAbstractNativeEventFilter):
    """拦 Windows 关机 / 注销通知，先把采集停掉再放行。

    关机时 closeEvent 只是隐藏到托盘，进程会带着一堆定时器活到被系统强杀；
    这段时间里任何一次采集都会重新拉起 powershell.exe，创建失败就弹出系统
    「应用程序错误（0xc0000142）」框。所以要在 WM_QUERYENDSESSION 阶段收手。
    """

    WM_QUERYENDSESSION = 0x0011
    WM_ENDSESSION = 0x0016

    def __init__(self, win):
        super().__init__()
        self._win = win

    def nativeEventFilter(self, event_type, message):
        try:
            if _WinMSG is not None and bytes(event_type) in (
                    b'windows_generic_MSG', b'windows_dispatcher_MSG'):
                msg = _WinMSG.from_address(int(message))
                if msg.message == self.WM_QUERYENDSESSION:
                    self._win.prepare_system_shutdown()
                elif msg.message == self.WM_ENDSESSION:
                    if msg.wParam:
                        self._win.prepare_system_shutdown()
                        self._win.confirm_system_shutdown()
                    else:                       # 关机被取消
                        self._win.resume_after_shutdown_cancel()
        except Exception:
            pass
        return False, 0


# ---------------------------------------------------------------------------
# 单实例信号 / main
# ---------------------------------------------------------------------------
def msgbox(text):
    """通知类弹框：有 Qt 实例时走深色主题消息框，否则回退到 Win32。"""
    if core.is_shutting_down():
        # 关机流程中弹框只会把关机卡住等人点确定，直接记日志
        core.log('关机流程中，跳过弹框：%s' % text)
        return
    app = QApplication.instance()
    if app is not None:
        try:
            box = QMessageBox()
            box.setWindowTitle(brandmod.APP_NAME)
            box.setIcon(QMessageBox.Icon.Information)
            box.setText(str(text))
            box.setStandardButtons(QMessageBox.Ok)      # 先建出按钮，才能改成中文「确定」
            box.setStyleSheet(app.styleSheet() +
                              '\nQMessageBox { background: #0d1016; }\n'
                              'QMessageBox QLabel { color: #dfe4ee; font-size: 12px; }\n')
            theme.style_top_level(box, '#ff3b30')
            box.exec()
            return
        except Exception:
            pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, str(text), brandmod.APP_NAME, 0x40)
    except Exception:
        pass


def install_qt_translations(app):
    """加载 Qt 自带中文翻译，让内置对话框（QColorDialog / QFileDialog 等）
    的标准按钮显示中文，而不是 OK / Cancel / Pick Screen Color。"""
    loaded = []
    try:
        tr_mod = __import__('PySide6.QtCore', fromlist=['QTranslator', 'QLibraryInfo'])
        QTranslator = tr_mod.QTranslator
        QLibraryInfo = tr_mod.QLibraryInfo
        try:
            base = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        except Exception:
            base = QLibraryInfo.location(QLibraryInfo.TranslationsPath)
        here = os.path.dirname(os.path.abspath(__file__))
        cands = [base,
                 os.path.join(os.path.dirname(sys.executable), '_internal',
                              'PySide6', 'translations'),
                 os.path.join(here, 'PySide6', 'translations'),
                 os.path.join(here, 'translations')]
        for name in ('qtbase_zh_CN', 'qt_zh_CN'):
            tr = QTranslator(app)
            for d in cands:
                if d and os.path.isdir(d) and tr.load(name, d):
                    app.installTranslator(tr)
                    loaded.append(os.path.join(d, name))
                    break
        app._wb_translators = loaded          # 防 GC
        core.log('Qt 中文翻译: %s' % (loaded or '未找到 qtbase_zh_CN.qm'))
    except Exception as e:
        core.log('Qt 中文翻译加载失败: %r' % (e,))
    return loaded


def pick_color_dialog(parent, initial, title):
    """取色对话框：走主题 + 强制中文化，避免露出 Qt 英文按钮。"""
    try:
        dlg = QColorDialog(initial if initial is not None else QColor('#ff3b30'), parent)
        dlg.setWindowTitle(title)
        try:
            dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        except Exception:
            pass
        try:
            if isinstance(parent, NativeWindow):
                parent._style_dialog(dlg)
            else:
                theme.style_top_level(dlg, '#ff3b30')
        except Exception:
            pass
        theme.localize_deep(dlg)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.currentColor()
        return None
    except Exception as e:
        core.log('pick_color_dialog 回退: %r' % (e,))
        return QColorDialog.getColor(initial, parent, title)


def signal_existing():
    try:
        if QCoreApplication.instance() is None:
            _tmp = QCoreApplication(sys.argv)      # noqa: F841
        for _ in range(15):
            s = QLocalSocket()
            s.connectToServer(APP_KEY)
            if s.waitForConnected(250):
                s.write(b'ACTIVATE\n')
                s.flush()
                s.waitForBytesWritten(400)
                s.disconnectFromServer()
                return True
            time.sleep(0.2)
    except Exception as e:
        core.log('signal_existing 失败: %r' % e)
    return False


def main():
    core.log('---- 纯 Qt 客户端启动 ----')
    if not core.acquire_mutex():
        core.log('检测到已有实例，发送激活信号')
        if not signal_existing():
            msgbox(brandmod.APP_NAME + ' 已经在运行中（正在启动），请稍后再试。')
        return 0
    if _QT_ERR is not None:
        msgbox('Qt 运行时未就绪：%s\n请先执行 pip install PySide6' % _QT_ERR)
        return 1
    app = QApplication(sys.argv)
    app.setApplicationName(brandmod.APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    install_qt_translations(app)       # 内置对话框按钮中文化（OK/Cancel → 确定/取消）
    win = NativeWindow()
    app.setStyleSheet(win.styleSheet())
    # 关机 / 注销先停采集：否则关机阶段拉起 powershell 失败会弹 0xc0000142
    session_end_filter = _SessionEndFilter(win)
    app.installNativeEventFilter(session_end_filter)
    win.show()
    app.aboutToQuit.connect(win.cleanup)
    smoke = int(os.environ.get('WB_NATIVE_SMOKE_MS', '0') or 0)
    if smoke:
        def _smoke():
            core.log('SMOKE: pages=%d status=%s' % (win.stack.count(),
                                                    win.titlebar.status.text()))
            win.quit_app()
        QTimer.singleShot(smoke, _smoke)
    rc = app.exec()
    core.log('---- 纯 Qt 客户端退出 rc=%s ----' % rc)
    if core.FROZEN:
        # PyInstaller GUI 版在解释器析构阶段偶发 0xC0000409；
        # Qt 的 aboutToQuit 清理（守护进程等）此时已完成，直接结束进程更干净。
        try:
            os._exit(int(rc or 0))
        except Exception:
            pass
    return rc


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        core.log('未捕获异常:\n' + traceback.format_exc())
        # 无人值守冒烟模式下不弹模态框，避免进程挂住
        if not os.environ.get('WB_NATIVE_SMOKE_MS'):
            msgbox('客户端启动失败，详情见 native_client.log')
        sys.exit(1)
