# -*- coding: utf-8 -*-
"""SYSTEM CONTROL · X99 电竞风品牌徽标（唯一绘制源）。

所有入口共用同一套 QPainter 绘制：
  * native_client.make_icon()   窗口 / 任务栏图标
  * TitleBar.logo               标题栏角标
  * theme.HexBrand              侧边栏六边形徽标
  * native_tray 品牌模式        托盘「仅品牌图标」
  * build_installer / build_onefile 的 .ico 与 PE 图标资源

设计：斜切六边形盾 → 深色金属底 + 斜向霓虹高光 + 扫描线 →
红/青双层发光描边 → 顶部能量条 → 渐变双斜杠 X + 霓虹 99 → CONTROL 副标。
小尺寸（<=32px）自动切换高对比简化版，保证 16px 托盘里仍可读。
"""
import os
import struct

from PySide6.QtCore import Qt, QRectF, QPointF, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import (QColor, QPainter, QPixmap, QIcon, QFont, QFontMetrics,
                           QPen, QBrush, QLinearGradient, QPainterPath, QPolygonF)

BRAND = 'X99'
# 应用显示名（唯一来源）：窗口标题、标题栏、托盘、关于页、单实例提示等统一引用。
# 注意：EXE 文件名 / 安装目录 / AppId / 数据目录 / 单实例 key 属于内部标识，
# 为保证升级兼容与既有配置不丢失，保持 'SYSTEM CONTROL' 不变。
APP_NAME = 'X99电竞控制台'
ACCENT_DEFAULT = '#ff3b30'
CYAN = QColor('#21d4fd')
MAGENTA = QColor('#ff3ba7')
WHITE = QColor('#f2f6ff')


def _a(c, alpha):
    q = QColor(c)
    q.setAlpha(int(alpha))
    return q


def _shield(s):
    """左上 / 右下大切角的六边形，电竞速度感轮廓。"""
    k = s * 0.30
    path = QPainterPath()
    path.moveTo(k, 0)
    path.lineTo(s, 0)
    path.lineTo(s, s - k)
    path.lineTo(s - k, s)
    path.lineTo(0, s)
    path.lineTo(0, k)
    path.closeSubpath()
    return path


def _quad(ax, ay, bx, by, width):
    """以 (ax,ay)->(bx,by) 为中心线、法向等宽的平行四边形。"""
    dx, dy = bx - ax, by - ay
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    return QPolygonF([QPointF(ax + nx, ay + ny), QPointF(bx + nx, by + ny),
                      QPointF(bx - nx, by - ny), QPointF(ax - nx, ay - ny)])


def draw_brand(p, size, accent=ACCENT_DEFAULT, compact=None):
    """在 size×size 的透明画布上绘制 X99 徽标。compact=None 时按尺寸自动判断。"""
    s = float(size)
    if compact is None:
        compact = s <= 32
    red = QColor(accent)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    path = _shield(s)

    # --- 底片：深色金属 + 斜向霓虹高光 ---
    g = QLinearGradient(0, 0, s, s)
    g.setColorAt(0.0, QColor('#171d2c'))
    g.setColorAt(0.55, QColor('#0a0e17'))
    g.setColorAt(1.0, QColor('#04060b'))
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(path, QBrush(g))

    if not compact:
        hg = QLinearGradient(0, 0, s, s)
        hg.setColorAt(0.0, _a(red, 82))
        hg.setColorAt(0.48, _a(MAGENTA, 18))
        hg.setColorAt(1.0, _a(CYAN, 0))
        p.fillPath(path, QBrush(hg))
        # 扫描线（限制在盾形内）
        p.save()
        p.setClipPath(path)
        p.setPen(QPen(QColor(255, 255, 255, 13), max(0.6, s * 0.011)))
        y = s * 0.06
        while y < s:
            p.drawLine(QPointF(0, y), QPointF(s, y - s * 0.20))
            y += s * 0.115
        p.restore()

    # --- 发光描边：外红晕 + 红亮线 + 青细线 ---
    p.setBrush(Qt.BrushStyle.NoBrush)
    if compact:
        # 16px 下粗描边会把三个字符挤没，按尺寸分档收细
        p.setPen(QPen(red, max(0.9, s * (0.062 if s <= 20 else 0.082))))
        p.drawPath(path)
    else:
        p.setPen(QPen(_a(red, 66), max(1.0, s * 0.11)))
        p.drawPath(path)
        p.setPen(QPen(red, max(1.0, s * 0.030)))
        p.drawPath(path)
        p.setPen(QPen(_a(CYAN, 155), max(0.7, s * 0.011)))
        p.drawPath(path)

    # --- 顶部能量条（红 → 青） ---
    bar = QRectF(s * 0.30, s * 0.115, s * 0.52, max(1.0, s * 0.05))
    bg = QLinearGradient(bar.left(), 0, bar.right(), 0)
    bg.setColorAt(0.0, red)
    bg.setColorAt(1.0, CYAN)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(bg))
    p.drawRect(bar)

    if compact:
        # 16~32px：只留高对比 X99，一切装饰省略
        f = QFont('Segoe UI')
        f.setBold(True)
        f.setPixelSize(max(5, int(s * (0.375 if s <= 20 else 0.43))))
        p.setFont(f)
        p.setPen(QColor('#ffffff'))
        p.drawText(QRectF(s * 0.03, -s * 0.01, s * 0.94, s * 1.02),
                   Qt.AlignmentFlag.AlignCenter, BRAND)
        return

    # --- 主体 X：双斜杠，红→洋红→青渐变 + 外发光 ---
    x0, x1 = s * 0.145, s * 0.455
    y0, y1 = s * 0.315, s * 0.715
    w = s * 0.088
    p.setPen(QPen(_a(red, 95), w * 1.9, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.FlatCap))
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    p.drawLine(QPointF(x1, y0), QPointF(x0, y1))
    xg = QLinearGradient(x0, y0, x1, y1)
    xg.setColorAt(0.0, red)
    xg.setColorAt(0.52, MAGENTA)
    xg.setColorAt(1.0, CYAN)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(xg))
    p.drawPolygon(_quad(x0, y0, x1, y1, w))
    p.drawPolygon(_quad(x1, y0, x0, y1, w))

    # --- 霓虹 99：文字路径 + 渐变填充 + 红色描边 ---
    f = QFont('Segoe UI')
    f.setBold(True)
    f.setWeight(QFont.Weight.Black)
    f.setPixelSize(max(6, int(s * 0.355)))
    fm = QFontMetrics(f)
    box = QRectF(s * 0.495, s * 0.255, s * 0.455, s * 0.49)
    r = fm.boundingRect('99')
    tx = box.center().x() - r.width() / 2 - r.left()
    ty = box.center().y() + (fm.ascent() - fm.descent()) / 2
    tp = QPainterPath()
    tp.addText(QPointF(tx, ty), f, '99')
    ng = QLinearGradient(0, box.top(), 0, box.bottom())
    ng.setColorAt(0.0, QColor('#ffffff'))
    ng.setColorAt(0.55, QColor('#cdf4ff'))
    ng.setColorAt(1.0, CYAN)
    p.setPen(QPen(_a(red, 190), max(0.8, s * 0.012)))
    p.setBrush(QBrush(ng))
    p.drawPath(tp)

    # --- 底部副标 + 独立渐变细线（不与文字重叠） ---
    f2 = QFont('Segoe UI')
    f2.setBold(True)
    f2.setPixelSize(max(4, int(s * 0.086)))
    p.setFont(f2)
    p.setPen(QColor(226, 234, 248, 155))
    p.drawText(QRectF(0, s * 0.775, s, s * 0.135),
               Qt.AlignmentFlag.AlignCenter, 'CONTROL')
    line = QRectF(s * 0.32, s * 0.925, s * 0.36, max(0.8, s * 0.014))
    lg = QLinearGradient(line.left(), 0, line.right(), 0)
    lg.setColorAt(0.0, _a(red, 30))
    lg.setColorAt(0.5, red)
    lg.setColorAt(1.0, _a(CYAN, 40))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(lg))
    p.drawRect(line)


def brand_pixmap(size, accent=ACCENT_DEFAULT, compact=None):
    pm = QPixmap(int(size), int(size))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    draw_brand(p, size, accent, compact)
    p.end()
    return pm


def brand_icon(accent=ACCENT_DEFAULT):
    """多尺寸 QIcon（16/20/24/32/48/64/128/256），任务栏与窗口通用。"""
    icon = QIcon()
    for s in (16, 20, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(brand_pixmap(s, accent))
    return icon


def brand_png(size, accent=ACCENT_DEFAULT):
    pm = brand_pixmap(size, accent)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pm.save(buf, 'PNG')
    buf.close()
    return bytes(ba.data())


def write_ico(path, sizes=(16, 20, 24, 32, 48, 64, 128, 256),
              accent=ACCENT_DEFAULT):
    """生成多尺寸 Windows .ico（供安装包图标与 PyInstaller --icon 使用）。"""
    imgs = [(int(s), brand_png(s, accent)) for s in sizes]
    hdr = struct.pack('<HHH', 0, 1, len(imgs))
    off = 6 + 16 * len(imgs)
    ents, body = b'', b''
    for s, data in imgs:
        w = 0 if s >= 256 else s
        ents += struct.pack('<BBBBHHII', w, w, 0, 0, 1, 32, len(data), off)
        body += data
        off += len(data)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(hdr + ents + body)
    return path
