# -*- coding: utf-8 -*-
"""
外设守护进程（本机控制台）
- 通过 hidapi 实时枚举 USB HID 设备，识别鼠标/键盘接收器与拔插事件
- 通过 Windows Raw Input 采集真实输入并归因到具体接收器
  （Raw Input 不可用时自动回退到低级键盘/鼠标钩子）
- 每 1 秒把状态写入 peripherals.json，供本地控制台读取

隐私：只统计按键次数、键位使用频次、点击与移动量，
不记录按键顺序、文本内容、时间戳明细，不联网、不上传。
"""
import os
import sys
import json
import time
import re
import struct
import ctypes as C
from ctypes import wintypes as W
from collections import deque

ROOT = os.environ.get('WB_DATA_DIR') or os.path.dirname(os.path.abspath(__file__))
RES = os.environ.get('WB_RES_DIR') or os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, 'frozen', False):
    # 源码版用随项目附带的 hidapi；安装版由 PyInstaller 直接收集进 exe
    sys.path.insert(0, os.path.join(RES, '_vendor'))
    sys.path.insert(0, os.path.join(RES, '_serial'))
try:
    import hid
    HID_OK = True
    HID_ERR = ''
except Exception as e:  # pragma: no cover
    HID_OK = False
    HID_ERR = '%s: %s' % (type(e).__name__, e)

STATE_FILE = os.path.join(ROOT, 'peripherals.json')
CONFIG_FILE = os.path.join(ROOT, 'peripherals_config.json')
CMD_FILE = os.path.join(ROOT, 'peripherals_cmd.json')

# 本机 PnP 实测到的键鼠相关 USB 设备；未在线时仍列出并标注
KNOWN = [
    dict(vid='1A2C', pid='8FFF', vendor='Shinetek Technology', product='2.4 Wireless Device',
         label='2.4G 无线接收器 ①', kind='键鼠复合接收器',
         note='同一接收器承载键盘、鼠标、消费控制与厂商私有接口'),
    dict(vid='A8A5', pid='2255', vendor='YJX-CHIP', product='USB Receiver',
         label='2.4G 无线接收器 ②', kind='键鼠复合接收器',
         note='含 3 条厂商自定义通道（32 / 62 / 64 字节）'),
    dict(vid='046D', pid='C547', vendor='Logitech', product='LIGHTSPEED Receiver',
         label='罗技 LIGHTSPEED 接收器', kind='历史设备',
         note='PnP 有记录，当前未连接；本机未安装 G HUB'),
    dict(vid='320F', pid='50D5', vendor='未上报', product='Wireless Gaming Keyboard',
         label='无线游戏键盘', kind='历史设备', note='PnP 有记录，当前未连接'),
    dict(vid='A8A4', pid='2255', vendor='YJX-CHIP', product='USB MOUSE',
         label='YJX 无线鼠标', kind='历史设备', note='PnP 有记录，当前未连接'),
]
KNOWN_KEYS = {('%s:%s' % (d['vid'], d['pid'])): d for d in KNOWN}

# 用途页 → 中文名
PAGE_NAMES = {
    0x01: '桌面设备', 0x0C: '消费控制', 0x0B: '电话', 0x0D: '数字化仪',
    0x84: '电源设备', 0x85: '电池系统', 0x08: 'LED',
}
USAGE_NAMES = {
    (0x01, 0x02): '鼠标', (0x01, 0x06): '键盘', (0x01, 0x80): '系统控制',
    (0x0C, 0x01): '多媒体键',
}


def usage_label(page, usage):
    key = (page, usage)
    if key in USAGE_NAMES:
        return USAGE_NAMES[key]
    if page and page >= 0xFF00:
        return '厂商自定义 0x%02X' % page
    return '%s 0x%02X' % (PAGE_NAMES.get(page, '用途页 0x%02X' % page if page else '未知'), usage)


def usage_text(page, usage):
    k = (page, usage)
    if k in USAGE_NAMES:
        return USAGE_NAMES[k]
    if page and page >= 0xFF00:
        return '厂商自定义 0x%02X' % page
    return '%s / 0x%02X' % (PAGE_NAMES.get(page, '用途页'), usage)


# ---------------------------------------------------------------- HID 能力
u32 = C.windll.user32
k32 = C.windll.kernel32
hid_dll = C.WinDLL('hid.dll', use_last_error=True)


class HIDP_CAPS(C.Structure):
    _fields_ = [
        ('Usage', W.USHORT), ('UsagePage', W.USHORT),
        ('InputReportByteLength', W.USHORT), ('OutputReportByteLength', W.USHORT),
        ('FeatureReportByteLength', W.USHORT), ('Reserved', W.USHORT * 17),
        ('NumberLinkCollectionNodes', W.USHORT),
        ('NumberInputButtonCaps', W.USHORT), ('NumberInputValueCaps', W.USHORT),
        ('NumberInputDataIndices', W.USHORT), ('NumberOutputButtonCaps', W.USHORT),
        ('NumberOutputValueCaps', W.USHORT), ('NumberOutputDataIndices', W.USHORT),
        ('NumberFeatureButtonCaps', W.USHORT), ('NumberFeatureValueCaps', W.USHORT),
        ('NumberFeatureDataIndices', W.USHORT),
    ]


hid_dll.HidD_GetPreparsedData.argtypes = [W.HANDLE, C.POINTER(C.c_void_p)]
hid_dll.HidD_GetPreparsedData.restype = W.BOOLEAN
hid_dll.HidD_FreePreparsedData.argtypes = [C.c_void_p]
hid_dll.HidP_GetCaps.argtypes = [C.c_void_p, C.POINTER(HIDP_CAPS)]
hid_dll.HidP_GetCaps.restype = C.c_ulong
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
k32.CreateFileW.restype = W.HANDLE
k32.CloseHandle.argtypes = [W.HANDLE]


def report_lengths(path_text):
    """读取某个 HID 接口的输入/输出/特性报告长度；系统独占时返回 None"""
    h = k32.CreateFileW(path_text, 0xC0000000, 3, None, 3, 0, None)
    if not h or h == 0xFFFFFFFFFFFFFFFF:
        return None
    ppd = C.c_void_p()
    try:
        if not hid_dll.HidD_GetPreparsedData(h, C.byref(ppd)):
            return None
        caps = HIDP_CAPS()
        try:
            if hid_dll.HidP_GetCaps(ppd, C.byref(caps)) != 0x110000:  # HIDP_STATUS_SUCCESS
                return None
            return dict(inLen=caps.InputReportByteLength,
                        outLen=caps.OutputReportByteLength,
                        featLen=caps.FeatureReportByteLength)
        finally:
            hid_dll.HidD_FreePreparsedData(ppd)
    finally:
        k32.CloseHandle(h)


def enumerate_devices():
    """返回 (在线设备列表, 其他 USB 设备列表, 在线键集合)"""
    if not HID_OK:
        return [], [], set()
    try:
        all_devs = hid.enumerate()
    except Exception:
        return [], [], set()
    groups = {}
    for d in all_devs:
        vid, pid = d.get('vendor_id') or 0, d.get('product_id') or 0
        key = '%04X:%04X' % (vid, pid)
        p = d.get('path')
        path_text = p.decode('utf-8', 'replace') if isinstance(p, bytes) else str(p)
        g = groups.setdefault(key, dict(vid='%04X' % vid, pid='%04X' % pid,
                                        vendor=d.get('manufacturer_string') or '',
                                        product=d.get('product_string') or '',
                                        serial=d.get('serial_number') or '',
                                        interfaces=[]))
        page, usage = d.get('usage_page') or 0, d.get('usage') or 0
        iface = d.get('interface_number')
        entry = dict(page=page, usage=usage, iface=iface, name=usage_text(page, usage))
        caps = report_lengths(path_text)
        if caps:
            entry.update(caps)
        g['interfaces'].append(entry)
    online, other = [], []
    online_keys = set()
    for key, g in sorted(groups.items()):
        # 排除系统虚拟设备
        if key in ('5E2A:71B4', 'DEED:FEED') or not g['vendor'] or 'Virtual' in g['vendor']:
            continue
        pages = [i['page'] for i in g['interfaces']]
        usages = [(i['page'], i['usage']) for i in g['interfaces']]
        is_input = any(p == 0x01 and x in (0x02, 0x06) for p, x in usages) or \
                   any(p == 0x0C for p in pages)
        is_argb = key == '1A86:E30B'
        g['interfaceCount'] = len(g['interfaces'])
        g['vendorChannels'] = sorted(set('0x%02X' % p for p in pages if p and p >= 0xFF00))
        g['hasStandardInput'] = any(p == 0x01 and x in (0x02, 0x06) for p, x in usages)
        g['hasBattery'] = any(p in (0x84, 0x85) for p in pages)
        g['hasLed'] = any(p == 0x08 for p in pages)
        g['maxIn'] = max([i.get('inLen') or 0 for i in g['interfaces']] or [0])
        g['maxOut'] = max([i.get('outLen') or 0 for i in g['interfaces']] or [0])
        if is_argb:
            other.append(dict(g, label='JIGUANG ARGB V2 主板灯控', kind='已接入灯效页',
                              note='精粤主板 ARGB 控制器，控制通道见「灯效」页'))
            continue
        if is_input or key in KNOWN_KEYS:
            known = KNOWN_KEYS.get(key)
            g['label'] = known['label'] if known else '%s %s' % (g['vendor'] or 'USB 设备', g['product'])
            g['kind'] = known['kind'] if known else '新接入设备'
            g['note'] = known['note'] if known else '实时检测到此前未记录的输入设备'
            online.append(dict(g, online=True))
            online_keys.add('%s|%s' % (key, g['serial']))
    # 把所有已知设备都带上：在线的用实时信息，未连接的明确标注
    devices = []
    by_key = {('%s:%s' % (d['vid'], d['pid'])): d for d in online}
    for k in KNOWN:
        key = '%s:%s' % (k['vid'], k['pid'])
        live = by_key.get(key)
        if live:
            devices.append(dict(k, **live))
        else:
            devices.append(dict(k, online=False, interfaces=[], interfaceCount=0,
                                vendorChannels=[], hasStandardInput=False,
                                hasBattery=False, hasLed=False, maxIn=0, maxOut=0,
                                serial='', vendor=k['vendor'], product=k['product']))
    for d in online:
        if ('%s:%s' % (d['vid'], d['pid'])) not in KNOWN_KEYS:
            devices.append(d)
    return devices, other, online_keys


# ---------------------------------------------------------------- 状态
started = time.time()
stats = dict(keys=0, clicks=0, left=0, right=0, middle=0, wheel=0, moveRaw=0)
heatmap = {}
per_device = {}
sources = {}
key_times = deque()
click_times = deque()
activity = deque(maxlen=60)
last_input = 0.0
events = deque(maxlen=24)
prev_online = None
last_devices, last_other = [], []
enabled = True
hook_mode = 'none'


def log_event(text):
    events.append(dict(ts=time.strftime('%H:%M:%S'), text=text))
    try:
        sys.stdout.write('[event] %s\n' % text)
        sys.stdout.flush()
    except Exception:
        pass


def device_key_from_name(name):
    m = re.search(r'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})', name or '')
    if not m:
        return 'UNKNOWN'
    return '%s:%s' % (m.group(1).upper(), m.group(2).upper())


def bump_device(key, field, value=1):
    d = per_device.setdefault(key, dict(keys=0, clicks=0, moveRaw=0, lastSec=0, lastAt=0.0))
    d[field] += value
    d['lastAt'] = time.time()


def note_source(name, field=None, value=1):
    """记录真实输入来源（Raw Input 设备接口路径），用于诊断与设备归因展示"""
    name = name or '系统/模拟输入'
    s = sources.setdefault(name, dict(count=0, keys=0, clicks=0, moveRaw=0,
                                      lastAt=time.time()))
    s['count'] += 1
    s['lastAt'] = time.time()
    if field:
        s[field] += value


def on_key(vk, dev_key):
    global last_input
    if not enabled:
        return
    now = time.time()
    stats['keys'] += 1
    key_times.append(now)
    heatmap[str(vk)] = heatmap.get(str(vk), 0) + 1
    bump_device(dev_key, 'keys')
    last_input = now


def on_click(button, dev_key):
    global last_input
    if not enabled:
        return
    now = time.time()
    stats['clicks'] += 1
    if button in ('left', 'right', 'middle'):
        stats[button] += 1
    click_times.append(now)
    bump_device(dev_key, 'clicks')
    last_input = now


def on_wheel(dev_key):
    global last_input
    if not enabled:
        return
    stats['wheel'] += 1
    bump_device(dev_key, 'keys', 0)
    last_input = time.time()


def on_move(dx, dy, dev_key):
    global last_input
    if not enabled:
        return
    amount = abs(dx) + abs(dy)
    stats['moveRaw'] += amount
    bump_device(dev_key, 'moveRaw', amount)
    last_input = time.time()


# ---------------------------------------------------------------- Raw Input
class RAWINPUTDEVICE(C.Structure):
    _fields_ = [('usUsagePage', W.USHORT), ('usUsage', W.USHORT),
                ('dwFlags', W.DWORD), ('hwndTarget', C.c_void_p)]


class WNDCLASSEXW(C.Structure):
    _fields_ = [('cbSize', C.c_uint), ('style', C.c_uint), ('lpfnWndProc', C.c_void_p),
                ('cbClsExtra', C.c_int), ('cbWndExtra', C.c_int), ('hInstance', C.c_void_p),
                ('hIcon', C.c_void_p), ('hCursor', C.c_void_p), ('hbrBackground', C.c_void_p),
                ('lpszMenuName', C.c_wchar_p), ('lpszClassName', C.c_wchar_p),
                ('hIconSm', C.c_void_p)]


WNDPROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t)
WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDEV_INPUTSINK = 0x00000100
HWND_MESSAGE = C.c_void_p(-3)
RIM_TYPEMOUSE, RIM_TYPEKEYBOARD, RIM_TYPEHID = 0, 1, 2

raw_dev_names = {}
raw_hwnd = None
raw_wndproc_ref = None
raw_class_name = 'WBPeripheralRawInput'
raw_hmod = None

u32.GetRawInputData.argtypes = [C.c_void_p, C.c_uint, C.c_void_p, C.POINTER(C.c_uint), C.c_uint]
u32.GetRawInputData.restype = C.c_uint
u32.GetRawInputDeviceInfoW.argtypes = [C.c_void_p, C.c_uint, C.c_void_p, C.POINTER(C.c_uint)]
u32.GetRawInputDeviceInfoW.restype = C.c_uint
u32.RegisterRawInputDevices.argtypes = [C.POINTER(RAWINPUTDEVICE), C.c_uint, C.c_uint]
u32.RegisterRawInputDevices.restype = C.c_int
u32.DefWindowProcW.argtypes = [C.c_void_p, C.c_uint, C.c_size_t, C.c_ssize_t]
u32.DefWindowProcW.restype = C.c_ssize_t
u32.RegisterClassExW.argtypes = [C.POINTER(WNDCLASSEXW)]
u32.RegisterClassExW.restype = W.ATOM
k32.GetModuleHandleW.argtypes = [W.LPCWSTR]
k32.GetModuleHandleW.restype = C.c_void_p
u32.CreateWindowExW.argtypes = [W.DWORD, C.c_wchar_p, C.c_wchar_p, W.DWORD, C.c_int,
                                C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p,
                                C.c_void_p, C.c_void_p]
u32.CreateWindowExW.restype = C.c_void_p
u32.PeekMessageW.argtypes = [C.POINTER(W.MSG), C.c_void_p, C.c_uint, C.c_uint, C.c_uint]
u32.PeekMessageW.restype = C.c_int
u32.TranslateMessage.argtypes = [C.POINTER(W.MSG)]
u32.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
u32.GetAsyncKeyState.argtypes = [C.c_int]
u32.GetAsyncKeyState.restype = C.c_short
u32.GetKeyState.argtypes = [C.c_int]
u32.GetKeyState.restype = C.c_short


def device_name(hdev):
    if hdev in raw_dev_names:
        return raw_dev_names[hdev]
    size = C.c_uint(0)
    u32.GetRawInputDeviceInfoW(C.c_void_p(hdev), RIDI_DEVICENAME, None, C.byref(size))
    if not size.value:
        return ''
    buf = C.create_unicode_buffer(size.value)
    u32.GetRawInputDeviceInfoW(C.c_void_p(hdev), RIDI_DEVICENAME, buf, C.byref(size))
    name = buf.value or ''
    raw_dev_names[hdev] = name
    return name


def wndproc(hwnd, msg, wparam, lparam):
    if msg == WM_INPUT and enabled:
        try:
            size = C.c_uint(0)
            r = u32.GetRawInputData(C.c_void_p(lparam), RID_INPUT, None,
                                    C.byref(size), C.sizeof(C.c_uint) * 6)
            if r == 0 and size.value:
                buf = C.create_string_buffer(size.value)
                got = u32.GetRawInputData(C.c_void_p(lparam), RID_INPUT, buf,
                                          C.byref(size), C.sizeof(C.c_uint) * 6)
                if got and got != 0xFFFFFFFF and got >= 24:
                    raw = buf.raw[:got]
                    dw_type, dw_size, hdev = struct.unpack_from('<IIQ', raw, 0)
                    dev_name = device_name(hdev)
                    dev_key = device_key_from_name(dev_name)
                    if dw_type == RIM_TYPEKEYBOARD and len(raw) >= 40:
                        make, flags, reserved, vkey = struct.unpack_from('<HHHH', raw, 24)
                        message = struct.unpack_from('<I', raw, 32)[0]
                        if message in (0x0100, 0x0104):  # WM_KEYDOWN / WM_SYSKEYDOWN
                            on_key(vkey, dev_key)
                            note_source(dev_name, 'keys')
                    elif dw_type == RIM_TYPEMOUSE and len(raw) >= 48:
                        us_flags = struct.unpack_from('<H', raw, 24)[0]
                        btn_flags = struct.unpack_from('<H', raw, 28)[0]
                        # RAWMOUSE: usFlags(24) + 按钮联合(28) + ulRawButtons(32)
                        #            + lLastX(36) + lLastY(40) + Extra(44)
                        lx, ly = struct.unpack_from('<ii', raw, 36)
                        if btn_flags & 0x0001:
                            on_click('left', dev_key); note_source(dev_name, 'clicks')
                        if btn_flags & 0x0004:
                            on_click('right', dev_key); note_source(dev_name, 'clicks')
                        if btn_flags & 0x0010:
                            on_click('middle', dev_key); note_source(dev_name, 'clicks')
                        if btn_flags & (0x0400 | 0x0800):
                            on_wheel(dev_key); note_source(dev_name)
                        if lx or ly:
                            on_move(lx, ly, dev_key)
                            note_source(dev_name, 'moveRaw', abs(lx) + abs(ly))
        except Exception:
            pass
    return u32.DefWindowProcW(C.c_void_p(hwnd), msg, wparam, lparam)


def init_raw_input():
    global raw_hwnd, raw_wndproc_ref, raw_hmod
    raw_wndproc_ref = WNDPROC(wndproc)
    raw_hmod = k32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = C.sizeof(WNDCLASSEXW)
    wc.style = 0
    wc.lpfnWndProc = C.cast(raw_wndproc_ref, C.c_void_p)
    wc.hInstance = raw_hmod
    wc.lpszClassName = raw_class_name
    if not u32.RegisterClassExW(C.byref(wc)):
        return False
    raw_hwnd = u32.CreateWindowExW(0, raw_class_name, raw_class_name, 0,
                                   0, 0, 0, 0, HWND_MESSAGE, None, raw_hmod, None)
    if not raw_hwnd:
        return False
    arr = (RAWINPUTDEVICE * 2)()
    arr[0].usUsagePage, arr[0].usUsage, arr[0].dwFlags = 1, 6, RIDEV_INPUTSINK
    arr[0].hwndTarget = C.c_void_p(raw_hwnd)
    arr[1].usUsagePage, arr[1].usUsage, arr[1].dwFlags = 1, 2, RIDEV_INPUTSINK
    arr[1].hwndTarget = C.c_void_p(raw_hwnd)
    return bool(u32.RegisterRawInputDevices(arr, 2, C.sizeof(RAWINPUTDEVICE)))


# ---------------------------------------------------------------- 低级钩子回退
WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
LLPROC = C.WINFUNCTYPE(C.c_int, C.c_int, W.WPARAM, W.LPARAM)


class KBDLLHOOKSTRUCT(C.Structure):
    _fields_ = [('vkCode', W.DWORD), ('scanCode', W.DWORD), ('flags', W.DWORD),
                ('time', W.DWORD), ('dwExtraInfo', C.POINTER(W.ULONG))]


class POINT(C.Structure):
    _fields_ = [('x', W.LONG), ('y', W.LONG)]


class MSLLHOOKSTRUCT(C.Structure):
    _fields_ = [('pt', POINT), ('mouseData', W.DWORD), ('flags', W.DWORD),
                ('time', W.DWORD), ('dwExtraInfo', C.POINTER(W.ULONG))]


u32.SetWindowsHookExW.argtypes = [C.c_int, LLPROC, C.c_void_p, W.DWORD]
u32.SetWindowsHookExW.restype = C.c_void_p
u32.CallNextHookEx.argtypes = [C.c_void_p, C.c_int, W.WPARAM, W.LPARAM]
u32.CallNextHookEx.restype = C.c_int
u32.UnhookWindowsHookEx.argtypes = [C.c_void_p]
ll_refs, ll_handles, ll_last_pt = [], [], None


def k_hook(n, w, l):
    if n == 0 and (w == 0x0100 or w == 0x0104) and enabled:
        try:
            on_key(C.cast(l, C.POINTER(KBDLLHOOKSTRUCT)).contents.vkCode, 'UNKNOWN')
        except Exception:
            pass
    return u32.CallNextHookEx(None, n, w, l)


def m_hook(n, w, l):
    global ll_last_pt
    if n == 0 and enabled:
        try:
            s = C.cast(l, C.POINTER(MSLLHOOKSTRUCT)).contents
            if w == 0x0200:
                p = (s.pt.x, s.pt.y)
                if ll_last_pt:
                    on_move(p[0] - ll_last_pt[0], p[1] - ll_last_pt[1], 'UNKNOWN')
                ll_last_pt = p
            elif w in (0x0201, 0x0204, 0x0207):
                on_click({0x0201: 'left', 0x0204: 'right', 0x0207: 'middle'}[w], 'UNKNOWN')
            elif w == 0x020A:
                on_wheel('UNKNOWN')
        except Exception:
            pass
    return u32.CallNextHookEx(None, n, w, l)


def init_lowlevel():
    kp, mp = LLPROC(k_hook), LLPROC(m_hook)
    hk = u32.SetWindowsHookExW(WH_KEYBOARD_LL, kp, raw_hmod or k32.GetModuleHandleW(None), 0)
    hm = u32.SetWindowsHookExW(WH_MOUSE_LL, mp, raw_hmod or k32.GetModuleHandleW(None), 0)
    if not (hk and hm):
        return False
    ll_refs.extend([kp, mp])
    ll_handles.extend([hk, hm])
    return True


# ---------------------------------------------------------------- 主循环
def read_config():
    """返回统计开关是否发生变化，便于立即刷新状态文件"""
    global enabled
    try:
        cfg = json.load(open(CONFIG_FILE, encoding='utf-8'))
        new = bool(cfg.get('enabled', True))
    except Exception:
        return False
    changed = new != enabled
    enabled = new
    return changed


def apply_command():
    global stats, heatmap, per_device, key_times, click_times, last_input, sources
    if not os.path.exists(CMD_FILE):
        return False
    try:
        cmd = json.load(open(CMD_FILE, encoding='utf-8'))
    except Exception:
        cmd = {}
    try:
        os.remove(CMD_FILE)
    except Exception:
        pass
    action = cmd.get('action')
    if action == 'reset':
        stats = dict(keys=0, clicks=0, left=0, right=0, middle=0, wheel=0, moveRaw=0)
        heatmap.clear(); per_device.clear(); sources.clear()
        key_times.clear(); click_times.clear()
        last_input = 0.0
        log_event('输入统计已归零')
    elif action == 'clear':
        heatmap.clear()
        log_event('键位热力图已清空')
    elif action == 'exit':
        raise SystemExit(0)
    if action in ('reset', 'clear'):
        write_state(snapshot(last_devices, last_other))
        return True
    return False


def prune_times(now):
    cut = now - 60
    while key_times and key_times[0] < cut:
        key_times.popleft()
    while click_times and click_times[0] < cut:
        click_times.popleft()


def snapshot(online, other):
    now = time.time()
    prune_times(now)
    for d in per_device.values():
        d['lastSec'] = int(now - d['lastAt']) if d.get('lastAt') else -1
    src_out = []
    for name, s in sorted(sources.items(), key=lambda x: -x[1]['count'])[:8]:
        m = re.search(r'(VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4})', name)
        src_out.append(dict(
            name=name,
            id=m.group(1) if m else '系统/模拟输入',
            keys=s['keys'], clicks=s['clicks'], moveRaw=s['moveRaw'],
            count=s['count'], lastSec=int(now - s['lastAt']),
        ))
    return dict(
        ok=True, ts=now, time=time.strftime('%H:%M:%S'),
        running=True, enabled=enabled, hookMode=hook_mode,
        hidOk=HID_OK, hidErr=HID_ERR,
        sessionSec=int(now - started),
        stats=dict(
            keys=stats['keys'], kpm=len(key_times),
            clicks=stats['clicks'], left=stats['left'], right=stats['right'],
            middle=stats['middle'], cpm=len(click_times),
            wheel=stats['wheel'], moveRaw=stats['moveRaw'],
            lastActivitySec=int(now - last_input) if last_input else -1,
        ),
        heatmap=dict(heatmap),
        perDevice={k: dict(v) for k, v in per_device.items()},
        sources=src_out,
        locks=dict(
            caps=bool(u32.GetKeyState(0x14) & 1),
            num=bool(u32.GetKeyState(0x90) & 1),
            scroll=bool(u32.GetKeyState(0x91) & 1),
        ),
        devices=online,
        otherUsb=other,
        events=list(events),
        activity=list(activity),
        privacy='仅统计次数与键位频次，不记录按键顺序、文本内容或上传；数据仅存于本机。',
    )


def write_state(data):
    tmp = STATE_FILE + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass


def main():
    global hook_mode, prev_online, last_devices, last_other
    # 单实例互斥：服务被强制重启时，避免多个守护进程同时挂钩导致统计翻倍
    _k32 = C.WinDLL('kernel32', use_last_error=True)
    _k32.CreateMutexW.argtypes = [C.c_void_p, C.c_int, C.c_wchar_p]
    _k32.CreateMutexW.restype = C.c_void_p
    C.set_last_error(0)
    _mutex = _k32.CreateMutexW(None, 0, 'Local\\WBPeripheralDaemon')
    if C.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return
    read_config()
    try:
        ok = init_raw_input()
    except Exception as e:
        log_event('Raw Input 初始化异常：%s' % e)
        ok = False
    if ok:
        hook_mode = 'rawinput'
        log_event('输入采集已启动（Raw Input，可归因到设备）')
    else:
        try:
            ok = init_lowlevel()
        except Exception:
            ok = False
        if ok:
            hook_mode = 'lowlevel'
            log_event('输入采集已启动（低级钩子，无设备归因）')
        else:
            hook_mode = 'none'
            log_event('输入采集不可用，仅提供设备枚举')

    log_event('外设守护已启动')
    msg = W.MSG()
    last_tick = 0.0
    last_cfg = 0.0
    sec_keys = sec_clicks = 0
    last_keys = last_clicks = 0
    while True:
        while u32.PeekMessageW(C.byref(msg), None, 0, 0, 1):
            u32.TranslateMessage(C.byref(msg))
            u32.DispatchMessageW(C.byref(msg))
        now = time.time()
        if apply_command():
            write_state(snapshot(last_devices, last_other))
        if now - last_cfg >= 0.3:           # 统计开关等配置热更新
            if read_config():
                write_state(snapshot(last_devices, last_other))
            last_cfg = now
        if now - last_tick >= 1.0:
            last_tick = now
            sec_keys = stats['keys'] - last_keys
            sec_clicks = stats['clicks'] - last_clicks
            last_keys, last_clicks = stats['keys'], stats['clicks']
            activity.append(dict(t=time.strftime('%H:%M:%S'), keys=sec_keys, clicks=sec_clicks))
            devices, other, keys = enumerate_devices()
            last_devices, last_other = devices, other
            live_devices = [x for x in devices if x.get('online')]
            if prev_online is None:
                for d in live_devices:
                    log_event('检测到 %s（%s:%s）' % (d['label'], d['vid'], d['pid']))
            else:
                for kk in keys - prev_online:
                    vid, pid = kk.split('|')[0].split(':')
                    d = next((x for x in live_devices if x['vid'] == vid and x['pid'] == pid), None)
                    log_event('设备已连接：%s' % (d['label'] if d else kk))
                for kk in prev_online - keys:
                    log_event('设备已断开：%s' % kk.split('|')[0])
            prev_online = keys
            write_state(snapshot(devices, other))
        time.sleep(0.01)


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        pass
    except Exception as e:
        try:
            write_state(dict(ok=False, error='%s: %s' % (type(e).__name__, e),
                             ts=time.time(), running=False))
        except Exception:
            pass
