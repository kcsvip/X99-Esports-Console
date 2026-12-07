# -*- coding: utf-8 -*-
"""X99电竞控制台 · 系统状态栏（Windows 通知区域 / 托盘）集成模块。

把历代「性能悬浮窗」承载的全部信息收敛到状态栏，不再依赖独立浮动窗口：
  · 托盘图标：QPainter 自绘的实时数值（主指标可切换）
  · 悬停提示：多行文本，覆盖 CPU/GPU/内存/温度/风扇/键鼠/外设/电量/电源/灯效/网络
  · 右键菜单：主窗口、主指标切换、快捷控制、旧悬浮窗显隐、电量刷新、退出

纯 PySide6，零 Web / 零 Node / 零 HTTP。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QRect, QRectF, QTimer
from PySide6.QtGui import (QColor, QIcon, QPixmap, QPainter, QFont, QPen,
                           QBrush, QActionGroup)
from PySide6.QtWidgets import QSystemTrayIcon, QMenu

import native_core as core
import native_brand as brandmod

# 状态栏图标可显示的主指标
METRICS = (
    ('cpu_temp', '处理器温度'),
    ('cpu', '处理器占用'),
    ('gpu_temp', '显卡温度'),
    ('gpu', '显卡占用'),
    ('mem', '内存占用'),
    ('fan', '风扇占空比'),
    ('battery', '最低无线电量'),
    ('off', '仅品牌图标'),
)
METRIC_NAMES = dict(METRICS)

MENU_QSS = (
    'QMenu{background:#141821;color:#dfe4ee;border:1px solid #2b3140;'
    'border-radius:8px;padding:5px;}'
    'QMenu::item{padding:5px 18px;border-radius:4px;font-size:11px;}'
    'QMenu::item:selected{background:#252c3b;color:#fff;}'
    'QMenu::separator{height:1px;background:#2b3140;margin:4px 6px;}'
    'QMenu::item:checked{color:#ff6b5e;}'
)


# ---------------------------------------------------------------------------
# 数值工具
# ---------------------------------------------------------------------------
def _num(v):
    if v is None or v == '':
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _short(v):
    n = _num(v)
    return '--' if n is None else '%d' % round(n)


def _bps(v):
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        return '--'
    if v >= 1024 ** 3:
        return '%.1fG' % (v / 1024 ** 3)
    if v >= 1024 ** 2:
        return '%.0fM' % (v / 1024 ** 2)
    if v >= 1024:
        return '%.0fK' % (v / 1024)
    return '%dB' % v


def metric_value(snap, key):
    """返回 (短文本, 单位, 进度 0..1, 等级 ok/warn/crit)。"""
    if key == 'battery':
        pcts = [d.get('percent') for d in (snap.get('battery') or [])
                if isinstance(d.get('percent'), (int, float))
                and not d.get('charging') and not d.get('offline')
                and not d.get('asleep')]
        v = min(pcts) if pcts else None
        n = _num(v)
        level = ('crit' if (n is not None and n <= 15) else
                 'warn' if (n is not None and n <= 30) else 'ok')
        return _short(v), '%', (n / 100.0 if n is not None else 0.0), level
    conf = {
        'cpu_temp': ('cpu_temp', '°', 100, 80, 90),
        'cpu':      ('cpu',      '%', 100, 85, 95),
        'gpu_temp': ('gpu_temp', '°', 100, 80, 90),
        'gpu':      ('gpu',      '%', 100, 85, 95),
        'mem':      ('mem',      '%', 100, 85, 95),
        'fan':      ('fan',      '%', 100, 101, 102),
    }.get(key)
    if not conf:
        return '', '', 0.0, 'ok'
    field, unit, mx, warn, crit = conf
    n = _num(snap.get(field))
    level = ('crit' if (n is not None and n >= crit) else
             'warn' if (n is not None and n >= warn) else 'ok')
    ratio = max(0.0, min(1.0, n / mx)) if n is not None else 0.0
    return _short(n), unit, ratio, level


# ---------------------------------------------------------------------------
# 托盘图标（QPainter 自绘）
# ---------------------------------------------------------------------------
def _render_full(snap, accent='#ff3b30', metric='cpu_temp', size=64):
    """完整版：深色圆角卡片 + 大数值 + 单位角标 + 底部进度条；告警自动变色。"""
    text, unit, ratio, level = metric_value(snap, metric)
    brand = (metric == 'off')
    if brand:
        text, unit, ratio, level = 'X99', '', 0.0, 'ok'
    main = {'ok': QColor(accent), 'warn': QColor('#ffb020'),
            'crit': QColor('#ff2d55')}.get(level, QColor(accent))

    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # 底片
    path = QRectF(2, 2, size - 4, size - 4)
    p.setPen(QPen(QColor(main.red(), main.green(), main.blue(), 210), max(2, size * 0.035)))
    p.setBrush(QBrush(QColor('#0d1118')))
    p.drawRoundedRect(path, size * 0.22, size * 0.22)

    # 顶部主题色短条
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(main)
    p.drawRoundedRect(QRectF(size * 0.24, size * 0.075, size * 0.52,
                             max(2, size * 0.055)), 2, 2)

    # 主数值
    f = QFont('Segoe UI')
    f.setBold(True)
    if brand:
        f.setPixelSize(int(size * 0.40))
    elif len(text) >= 3:
        f.setPixelSize(int(size * 0.44))
    else:
        f.setPixelSize(int(size * 0.52))
    p.setFont(f)
    p.setPen(QColor('#f2f5fb') if level == 'ok' else main)
    p.drawText(QRect(0, int(size * 0.10), size, int(size * 0.56)),
               Qt.AlignmentFlag.AlignCenter, text)

    # 单位角标（右下，避开数字主体）
    if unit:
        fu = QFont('Segoe UI')
        fu.setBold(True)
        fu.setPixelSize(int(size * 0.17))
        p.setFont(fu)
        p.setPen(main)
        p.drawText(QRect(int(size * 0.58), int(size * 0.62),
                         int(size * 0.34), int(size * 0.17)),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   unit + 'C' if unit == '°' else unit)

    # 底部进度条
    bx = size * 0.14
    by = size * 0.82
    bw = size * 0.72
    bh = max(3.0, size * 0.065)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 28))
    p.drawRoundedRect(QRectF(bx, by, bw, bh), bh / 2, bh / 2)
    if ratio > 0:
        p.setBrush(main)
        p.drawRoundedRect(QRectF(bx, by, max(bh, bw * ratio), bh), bh / 2, bh / 2)
    p.end()
    return pm


def _render_compact(snap, accent, metric, size):
    """任务栏小尺寸专用：深色底 + 主题色描边 + 占满的大数字，装饰全部省略。"""
    text, unit, ratio, level = metric_value(snap, metric)
    brand = (metric == 'off')
    if brand:
        text, unit, ratio, level = 'X99', '', 0.0, 'ok'
    main = {'ok': QColor(accent), 'warn': QColor('#ffb020'),
            'crit': QColor('#ff2d55')}.get(level, QColor(accent))

    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(QPen(main, max(1.0, size * 0.07)))
    p.setBrush(QBrush(QColor('#0d1118')))
    p.drawRoundedRect(QRectF(0.8, 0.8, size - 1.6, size - 1.6),
                      size * 0.18, size * 0.18)
    f = QFont('Segoe UI')
    f.setBold(True)
    f.setPixelSize(int(size * (0.40 if brand else
                              0.52 if len(text) >= 3 else 0.68)))
    p.setFont(f)
    p.setPen(QColor('#ffffff') if level == 'ok' else main)
    p.drawText(QRectF(0, -size * 0.02, size, size * 1.04),
               Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return pm


def render_icon(snap, accent='#ff3b30', metric='cpu_temp', size=64):
    """返回含 16/20/24/32/48/64 多尺寸 pixmap 的 QIcon。

    Windows 通知区域实际只有 16~32px，小尺寸改用高对比简化版，
    避免圆角 / 进度条 / 单位角标在缩放后糊成一团。size 仅为兼容旧调用。
    """
    if metric == 'off':
        return brandmod.brand_icon(accent)
    icon = QIcon()
    for s in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(_render_compact(snap, accent, metric, s) if s <= 32
                       else _render_full(snap, accent, metric, s))
    return icon


# ---------------------------------------------------------------------------
# 悬停提示（全部信息）
# ---------------------------------------------------------------------------
def build_tooltip(snap, detailed=True):
    """把两代悬浮窗的全部字段 + 无线电量压进托盘悬停提示。"""
    s = snap or {}
    cpu, gpu, mem = _short(s.get('cpu')), _short(s.get('gpu')), _short(s.get('mem'))
    ct, gt, fan = _short(s.get('cpu_temp')), _short(s.get('gpu_temp')), _short(s.get('fan'))
    kpm, cpm, online = _short(s.get('kpm')), _short(s.get('cpm')), _short(s.get('ponline'))
    power = str(s.get('power') or '--')
    live = str(s.get('live') or '--')

    devs = [d for d in (s.get('battery') or []) if isinstance(d, dict)]
    pcts = [d.get('percent') for d in devs
            if isinstance(d.get('percent'), (int, float)) and not d.get('charging')]
    if pcts:
        bat = '最低 %d%%' % min(pcts)
        charging = sum(1 for d in devs if d.get('charging'))
        if charging:
            bat += '，%d 台充电中' % charging
    else:
        bat = str(s.get('bat_notice') or '未查询')
        if len(bat) > 26:
            bat = bat[:26] + '…'

    lines = [
        brandmod.APP_NAME + ' · 本机实时状态',
        f'处理器  {cpu}%  ·  {ct}°C       显卡  {gpu}%  ·  {gt}°C',
        f'内存  {mem}%        风扇  {fan}%',
        f'按键 {kpm}/分  ·  点击 {cpm}/分  ·  外设 {online} 台在线',
    ]
    if detailed:
        lines += [
            f'电源 {power}  ·  动态特效 {live}',
            f'无线设备 {len(devs)} 台  ·  {bat}',
            f'网络 ↓{_bps(s.get("rx"))} ↑{_bps(s.get("tx"))}  ·  '
            f'磁盘 R{_bps(s.get("dr"))} W{_bps(s.get("dw"))}',
            '%s  ·  %s' % (
                ('数据实时（%ss 前）' % s.get('age')) if s.get('fresh')
                else '监控快照已过期',
                s.get('time') or ''),
        ]
    else:
        lines.append(f'电源 {power}  ·  {s.get("time") or ""}')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# 状态栏控制器
# ---------------------------------------------------------------------------
class StatusTray:
    """系统通知区域（状态栏）控制器：图标 / 提示 / 菜单 / 配置持久化。"""

    def __init__(self, owner):
        self.owner = owner
        self.accent = getattr(owner, 'accent', '#ff3b30')
        st = owner.settings
        self.metric = str(st.value('tray_metric', 'cpu_temp') or 'cpu_temp')
        if self.metric not in METRIC_NAMES:
            self.metric = 'cpu_temp'
        self.dynamic = bool(st.value('tray_dynamic', True, type=bool))
        self.detailed = bool(st.value('tray_tooltip', True, type=bool))
        self.snap = {}
        self._icon_key = None

        self.tray = QSystemTrayIcon(render_icon({}, self.accent, self.metric), owner)
        self.tray.setToolTip(brandmod.APP_NAME + ' · 正在采集硬件数据…')
        self.tray.activated.connect(self._activated)
        self._build_menu()
        self.tray.show()

        # 首次启用时给一次引导：Windows 11 默认把新托盘图标收进「^」溢出区
        if not bool(st.value('tray_hint_shown', False, type=bool)):
            try:
                st.setValue('tray_hint_shown', True)
                st.sync()
            except Exception:
                pass
            QTimer.singleShot(3500, self._first_hint)

    def _first_hint(self):
        try:
            self.tray.showMessage(
                brandmod.APP_NAME + ' · 状态栏已集成',
                '悬停托盘图标查看全部监控数据，右键切换指标与快捷控制。'
                '若图标未显示，请点任务栏「^」把它拖出，或在系统设置中设为始终显示。')
        except Exception:
            pass

    # ---------------- 菜单 ----------------
    def _build_menu(self):
        o = self.owner
        m = QMenu()
        m.setStyleSheet(MENU_QSS)
        a = m.addAction('显示主窗口')
        a.triggered.connect(o.show_main)
        m.addSeparator()

        sub = m.addMenu('状态栏图标显示')
        sub.setStyleSheet(MENU_QSS)
        group = QActionGroup(sub)
        group.setExclusive(True)
        self._metric_actions = {}
        for key, name in METRICS:
            act = sub.addAction(name)
            act.setCheckable(True)
            act.setChecked(key == self.metric)
            act.triggered.connect(lambda _=False, k=key: self.set_metric(k))
            group.addAction(act)
            self._metric_actions[key] = act
        self._group = group

        self._dyn_action = m.addAction('图标显示实时数值')
        self._dyn_action.setCheckable(True)
        self._dyn_action.setChecked(self.dynamic)
        self._dyn_action.triggered.connect(self.set_dynamic)
        self._tip_action = m.addAction('悬停显示全部信息')
        self._tip_action.setCheckable(True)
        self._tip_action.setChecked(self.detailed)
        self._tip_action.triggered.connect(self.set_detailed)

        q = m.addMenu('快捷控制')
        q.setStyleSheet(MENU_QSS)
        try:
            schemes = core.power_schemes() or []
        except Exception:
            schemes = []
        for sch in schemes:
            name = sch.get('name')
            if name:
                act = q.addAction('电源 · %s' % name)
                act.triggered.connect(lambda _=False, n=name: o.do_quick_power(n))
        if schemes:
            q.addSeparator()
        for label, val in (('风扇 · 静音 35%', 35), ('风扇 · 均衡 60%', 60),
                           ('风扇 · 狂暴 100%', 100)):
            act = q.addAction(label)
            act.triggered.connect(lambda _=False, v=val: o.do_fan_preset(v))
        q.addSeparator()
        act = q.addAction('灯效 · 关闭全部')
        act.triggered.connect(o.do_rgb_off)
        act = q.addAction('动态特效 · 关闭')
        act.triggered.connect(lambda: o.do_live('off'))
        act = q.addAction('启动硬件监控')
        act.triggered.connect(o.do_start_hwmon)

        m.addSeparator()
        self._mini_action = m.addAction('显示桌面悬浮窗（旧版）')
        self._mini_action.setCheckable(True)
        self._mini_action.setChecked(bool(getattr(o, 'mini', None) and o.mini.isVisible()))
        self._mini_action.triggered.connect(
            lambda checked=False: o.set_mini_visible(checked))
        a = m.addAction('刷新无线设备电量')
        a.triggered.connect(lambda: o.refresh_battery(True))
        m.addSeparator()
        x = m.addAction('退出 ' + brandmod.APP_NAME)
        x.triggered.connect(o.quit_app)

        self.tray.setContextMenu(m)
        self._menu = m

    def _activated(self, reason):
        # PySide6 6.x 的 ActivationReason 是纯 enum.Enum，int(reason) 会抛
        # TypeError 导致槽函数静默中断（表现为「双击托盘不弹主窗口」）。
        # 统一取 .value 的整型值比较，兼容各版本枚举实现。
        try:
            val = int(getattr(reason, 'value', reason))
        except Exception:
            return
        if val == 1:            # Context：右键交给 Qt 自动弹出菜单
            return
        if val in (2, 3):       # DoubleClick / Trigger：左键单击与双击都唤起主窗口
            self.owner.show_main()

    # ---------------- 数据 / 配置 ----------------
    def update(self, snap):
        self.snap = snap or {}
        if self.dynamic:
            text, unit, ratio, level = metric_value(self.snap, self.metric)
            key = (text, unit, round(ratio, 2), level, self.accent, self.metric)
            if key != self._icon_key:
                self._icon_key = key
                self.tray.setIcon(render_icon(self.snap, self.accent, self.metric))
        self.tray.setToolTip(build_tooltip(self.snap, self.detailed))

    def _refresh_icon(self):
        self._icon_key = None
        self.tray.setIcon(render_icon(self.snap, self.accent,
                                      self.metric if self.dynamic else 'off'))

    def _sync_owner(self):
        sync = getattr(self.owner, 'sync_tray_ui', None)
        if callable(sync):
            sync()

    def set_metric(self, key):
        if key not in METRIC_NAMES:
            return
        self.metric = key
        try:
            self.owner.settings.setValue('tray_metric', key)
        except Exception:
            pass
        for k, act in self._metric_actions.items():
            act.setChecked(k == key)
        self._refresh_icon()
        self._sync_owner()
        self.owner.notify('状态栏图标已切换为「%s」' % METRIC_NAMES[key])

    def set_dynamic(self, on):
        self.dynamic = bool(on)
        try:
            self.owner.settings.setValue('tray_dynamic', self.dynamic)
        except Exception:
            pass
        self._refresh_icon()
        self._sync_owner()

    def set_detailed(self, on):
        self.detailed = bool(on)
        try:
            self.owner.settings.setValue('tray_tooltip', self.detailed)
        except Exception:
            pass
        self.tray.setToolTip(build_tooltip(self.snap, self.detailed))
        self._sync_owner()

    def set_accent(self, c):
        self.accent = c
        self._refresh_icon()

    def sync_mini(self, visible):
        """桌面悬浮窗显隐由主窗口统一入口调用，避免菜单勾选态失步。"""
        act = getattr(self, '_mini_action', None)
        if act is None:
            return
        act.blockSignals(True)
        act.setChecked(bool(visible))
        act.blockSignals(False)
