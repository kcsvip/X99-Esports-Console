# -*- coding: utf-8 -*-
"""无线设备电量接入层（纯标准库，不依赖 Qt）。

上游项目：https://github.com/lanseria/Wireless-Device-Battery-Monitor
许可证：GPL-3.0-or-later（可执行文件与 LICENSE.txt 一并放在 _battery/）。

集成方式：只调用官方便携版 `WirelessBattery.exe --list / --dump`。
这两个命令是只读查询，打印结果后立即退出，不启动托盘组件、不写注册表、
不安装驱动或服务。本模块不内嵌、不修改上游 C++ 源码，也不解析其私有协议，
因此 SYSTEM CONTROL 客户端仍是纯 PySide6 桌面程序。
"""
import io
import os
import re
import time
import json
import hashlib
import shutil
import zipfile
import subprocess
import urllib.request

import native_core as core

# ---- 上游信息 ---------------------------------------------------------------
UPSTREAM = 'https://github.com/lanseria/Wireless-Device-Battery-Monitor'
VERSION = '1.0.1'
LICENSE = 'GPL-3.0-or-later'
PORTABLE_URL = (
    'https://github.com/lanseria/Wireless-Device-Battery-Monitor/releases/'
    'download/v1.0.1/WirelessBattery-1.0.1-portable.zip')
PORTABLE_SHA256 = ('ed74fc1fc3a77ffc22314f03cf9224a829865bbf6683d1a8780cdcf93b223385')

DIR = os.path.join(core.RES_ROOT, '_battery')       # 安装包内置引擎（只读）
USER_DIR = os.path.join(core.ROOT, '_battery')      # 用户更新/安装的引擎（可写）
F_CONFIG = os.path.join(core.ROOT, 'battery.json')
F_DUMP = os.path.join(core.ROOT, 'battery_hid_dump.txt')
EXE_NAMES = ('WirelessBattery.exe', 'BatteryHub.exe')
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)

DEFAULT_CONFIG = {
    'enabled': True,          # 自动轮询
    'intervalSec': 60,        # 与上游托盘程序一致
    'lowThreshold': 15,       # 低电量提醒阈值
    'warn': True,             # 低电量提醒开关
    'exe': '',                # 自定义引擎路径，留空则自动查找
    'lastDevices': [],
    'lastPoll': '',
}

# 输出格式（UTF-8）：
#   <名称> [<连接方式>] <状态文本>，充电中，3900 mV (<key>)
#   未找到可显示电量的设备。
LINE_RE = re.compile(
    r'^\s*(?P<name>.*?)\s*\[(?P<via>[^\]]*)\]\s*(?P<status>.*?)\s*'
    r'\((?P<key>[^()]*)\)\s*$')
PCT_RE = re.compile(r'(\d{1,3})\s*%')
MV_RE = re.compile(r'(\d+)\s*mV', re.IGNORECASE)
EMPTY_RE = re.compile(r'未找到|no devices', re.IGNORECASE)

KIND_RULES = (
    ('headset', ('headset', 'headphone', 'earbud', 'buds', 'airpods', '耳机', '耳麦',
                 'inzone', 'arctis', 'wh-', 'xm4', 'xm5', 'jabra', 'jbl',
                 'cloud ', 'void', 'hs80', 'g533', 'g733')),
    ('mouse', ('mouse', 'mice', '鼠标', 'superlight', 'mx master', 'g502', 'g703',
               'model o', 'model d', 'viper', 'deathadder', 'aerox', 'rival',
               'pulsar', 'lamzu', 'atk', 'vxe', 'rapoo', 'redragon')),
    ('keyboard', ('keyboard', '键盘', 'azoth', 'falchion', 'keychron', 'scope',
                  'f75', 'f87', 'f99')),
    ('gamepad', ('gamepad', 'controller', '手柄', 'dualsense', 'dualshock',
                 'xbox', 'gamesir', 'nova lite')),
)
KIND_LABEL = {'mouse': '鼠标', 'headset': '耳机', 'keyboard': '键盘',
              'gamepad': '手柄', 'other': '设备'}


# ---- 配置 -------------------------------------------------------------------
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    saved = core.read_json(F_CONFIG, {}) or {}
    if isinstance(saved, dict):
        cfg.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
    cfg['intervalSec'] = core.clamp(cfg['intervalSec'], 20, 600, 60)
    cfg['lowThreshold'] = core.clamp(cfg['lowThreshold'], 5, 40, 15)
    cfg['lastDevices'] = cfg['lastDevices'] if isinstance(cfg['lastDevices'], list) else []
    return cfg


def save_config(patch):
    cfg = load_config()
    cfg.update(patch or {})
    core.write_json(F_CONFIG, cfg)
    return cfg


# ---- 引擎定位 ---------------------------------------------------------------
def find_exe():
    """按优先级定位官方引擎：配置路径 → 随项目便携版 → PATH → 常见安装目录。"""
    cfg = load_config()
    custom = (cfg.get('exe') or '').strip()
    if custom and os.path.isfile(custom):
        return custom
    for d in (USER_DIR, DIR):
        for name in EXE_NAMES:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    for name in EXE_NAMES:
        p = shutil.which(name)
        if p and os.path.isfile(p):
            return p
    local = os.environ.get('LOCALAPPDATA', '')
    pf = os.environ.get('ProgramFiles', '')
    roots = [os.path.join(local, 'Programs', 'WirelessBattery'),
             os.path.join(local, 'Programs', 'BatteryHub'),
             os.path.join(local, 'WirelessBattery'),
             os.path.join(pf, 'WirelessBattery'),
             os.path.join(pf, 'BatteryHub')]
    for root in roots:
        for name in EXE_NAMES:
            p = os.path.join(root, name)
            if os.path.isfile(p):
                return p
    return None


def engine_info():
    exe = find_exe()
    return {'ready': bool(exe), 'path': exe or '', 'version': VERSION,
            'license': LICENSE, 'upstream': UPSTREAM,
            'hasLicense': any(os.path.isfile(os.path.join(d, 'LICENSE.txt'))
                              for d in (USER_DIR, DIR))}


def _run(exe, arg, timeout):
    """GUI 子系统程序把 UTF-8 文本写到 stdout 管道；用 PIPE 捕获即可。"""
    try:
        from native_core import is_shutting_down
    except ImportError:
        is_shutting_down = None
    if is_shutting_down is not None and is_shutting_down():
        raise RuntimeError('系统正在关机，已跳过采集')
    proc = subprocess.run(
        [exe, arg], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, creationflags=CREATE_NO_WINDOW)
    out = proc.stdout.decode('utf-8', 'replace')
    err = proc.stderr.decode('utf-8', 'replace')
    if proc.returncode != 0:
        raise RuntimeError('引擎退出码 %s：%s' % (proc.returncode, err.strip()[:200]))
    return out


# ---- 解析 -------------------------------------------------------------------
def _kind(name):
    low = (name or '').lower()
    if 'superlight' in low:          # G Pro X Superlight 是鼠标，别被 G PRO X 耳机误导
        return 'mouse'
    for kind, words in KIND_RULES:
        if any(w in low for w in words):
            return kind
    return 'other'


def parse_list(text):
    """把 --list 的 UTF-8 文本解析成结构化设备列表。"""
    devices, notice = [], ''
    for raw in (text or '').splitlines():
        line = raw.strip()
        if not line:
            continue
        if EMPTY_RE.search(line) and '[' not in line:
            notice = line
            continue
        m = LINE_RE.match(line)
        if not m:
            # 非设备行（提示 / 警告）不伪造为设备
            if not notice:
                notice = line
            continue
        name = m.group('name').strip()
        via = m.group('via').strip()
        status = m.group('status').strip()
        key = m.group('key').strip()
        pct = PCT_RE.search(status)
        mv = MV_RE.search(status)
        level = status
        level = re.sub(r'，?\s*充电中', '', level)
        level = re.sub(r'，?\s*\d+\s*mV', '', level, flags=re.IGNORECASE)
        level = level.strip(' ，,')
        devices.append({
            'key': key,
            'name': name,
            'via': via,
            'kind': _kind(name),
            'kindLabel': KIND_LABEL[_kind(name)],
            'percent': int(pct.group(1)) if pct else None,
            'levelText': level,
            'charging': '充电中' in status,
            'asleep': '休眠中' in status,
            'offline': ('关机' in status or '未连接' in status),
            'millivolts': int(mv.group(1)) if mv else None,
            'raw': line,
        })
    return devices, notice


def poll(exe=None, timeout=45):
    """只读查询一次所有无线设备电量。可能耗时数秒，务必放在后台线程。"""
    exe = exe or find_exe()
    if not exe:
        return {'ok': False, 'devices': [], 'error': '未找到 WirelessBattery.exe 引擎'}
    try:
        out = _run(exe, '--list', timeout)
        devices, notice = parse_list(out)
        result = {'ok': True, 'devices': devices, 'notice': notice,
                  'raw': out, 'engine': exe,
                  'time': time.strftime('%Y-%m-%d %H:%M:%S')}
        core.log('battery --list -> %d 台设备%s'
                 % (len(devices), ('，' + notice) if notice else ''))
        return result
    except Exception as e:
        core.log('battery --list 失败：%r' % (e,))
        return {'ok': False, 'devices': [], 'error': str(e)}


def dump(exe=None, timeout=45):
    """--dump 输出全部 HID 集合，供排查新设备支持情况。"""
    exe = exe or find_exe()
    if not exe:
        return {'ok': False, 'text': '', 'error': '未找到 WirelessBattery.exe 引擎'}
    try:
        return {'ok': True, 'text': _run(exe, '--dump', timeout)}
    except Exception as e:
        return {'ok': False, 'text': '', 'error': str(e)}


# ---- 便携版安装（带 SHA256 校验） -------------------------------------------
def install_portable(timeout=120):
    """从用户指定仓库的官方 Release 下载便携版，校验哈希后解压到 _battery/。"""
    try:
        req = urllib.request.Request(PORTABLE_URL,
                                     headers={'User-Agent': 'SYSTEM CONTROL/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != PORTABLE_SHA256:
            raise RuntimeError('SHA256 校验失败：%s' % digest)
        os.makedirs(USER_DIR, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                parts = n.replace('\\', '/').split('/')
                if n.startswith('/') or '..' in parts:
                    raise RuntimeError('压缩包包含非法路径：%s' % n)
            z.extractall(USER_DIR)
        exe = find_exe()
        if not exe:
            raise RuntimeError('解压后未找到可执行文件')
        core.log('battery 便携版已安装 %s (%d bytes, sha256 校验通过)' % (exe, len(data)))
        return {'ok': True, 'path': exe, 'bytes': len(data), 'sha256': digest}
    except Exception as e:
        core.log('battery 便携版安装失败：%r' % (e,))
        return {'ok': False, 'error': str(e)}


# ---- 无设备时的样式预览（明确标注，不写入配置、不冒充真实数据） -------------
def demo_devices():
    return [
        {'key': 'demo-mouse', 'name': '示例无线鼠标', 'via': '2.4 GHz 接收器',
         'kind': 'mouse', 'kindLabel': '鼠标', 'percent': 93, 'levelText': '93%',
         'charging': True, 'asleep': False, 'offline': False,
         'millivolts': 4120, 'demo': True},
        {'key': 'demo-headset', 'name': '示例无线耳机', 'via': '蓝牙',
         'kind': 'headset', 'kindLabel': '耳机', 'percent': 14, 'levelText': '14%',
         'charging': False, 'asleep': False, 'offline': False,
         'millivolts': None, 'demo': True},
        {'key': 'demo-keyboard', 'name': '示例无线键盘', 'via': '2.4 GHz 接收器',
         'kind': 'keyboard', 'kindLabel': '键盘', 'percent': None, 'levelText': '休眠中',
         'charging': False, 'asleep': True, 'offline': False,
         'millivolts': None, 'demo': True},
    ]
