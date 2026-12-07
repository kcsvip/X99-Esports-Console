"""逐灯珠动态特效守护进程：音乐律动 / 屏幕取色 / 开源软件灯效。

由 server.js 拉起，通过 live_cmd.json 接收指令，live_status.json 回报状态。
协议来自本机 X99 控制台（OpenRGB JGINYUE V2 上游）：
  HID  写硬件模式（含 MODE_DIRECT=32 进入直控）
  CDC  写逐颗颜色： [16, 1, area, 32, n, 0,0,0, r,g,b ...]（RGB 从偏移 8 开始）
"""
import os, sys, json, time, math, ctypes, random, colorsys

ROOT = os.environ.get('WB_DATA_DIR') or os.path.dirname(os.path.abspath(__file__))
RES = os.environ.get('WB_RES_DIR') or os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, 'frozen', False):
    # 源码版用随项目附带的 pyserial / hidapi；安装版由 PyInstaller 直接收集进 exe
    sys.path.insert(0, os.path.join(RES, '_serial'))
    sys.path.insert(0, os.path.join(RES, '_vendor'))

VID, PID = 0x1A86, 0xE30B
CDC_HDR, CDC_FUNC_ARGB, CDC_SUB, MODE_DIRECT = 16, 1, 32, 32
MODE_STATIC = 17
AREAS = [4, 8, 16, 32, 64]
CMD = os.path.join(ROOT, 'live_cmd.json')
STATUS = os.path.join(ROOT, 'live_status.json')

CMD_STATE = {'mode': 'off', 'zones': 'all', 'leds': 30, 'brightness': 255,
             'speed': 90, 'colors': ['#ff3b30']}


def log(msg):
    try:
        with open(os.path.join(ROOT, 'live_rgb.log'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('%H:%M:%S ') + str(msg) + '\n')
    except Exception:
        pass


def write_status(**kw):
    d = {'ts': int(time.time()), 'pid': os.getpid(), **kw}
    try:
        with open(STATUS, 'w', encoding='utf-8') as f:
            json.dump(d, f)
    except Exception:
        pass


def find_port():
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            hwid = (p.hwid or '').upper()
            if ('%04X:%04X' % (VID, PID)) in hwid or ('VID_%04X&PID_%04X' % (VID, PID)) in hwid:
                return p.device
    except Exception as e:
        log('find_port: ' + str(e))
    return None


def open_serial():
    import serial
    port = find_port()
    if not port:
        raise RuntimeError('未找到 CDC 串口')
    return serial.Serial(port, 115200, timeout=0.02, write_timeout=0.5)


def hw_mode(dev, area, mode, num_led, colors, speed=128, brightness=255, direction=0):
    payload = [1, 1, area, mode, num_led,
               (min(len(colors), 8) & 15) | ((direction & 1) << 4),
               speed & 255, brightness & 255]
    for c in colors[:8]:
        payload.extend([int(c[0]) & 255, int(c[1]) & 255, int(c[2]) & 255])
    buf = bytearray(64)
    buf[:len(payload)] = payload[:64]
    dev.write(bytes(buf))


def direct(dev, area, colors):
    n = min(len(colors), 100)
    buf = bytearray(512)
    buf[0], buf[1], buf[2], buf[3], buf[4] = CDC_HDR, CDC_FUNC_ARGB, area, CDC_SUB, n
    for i, c in enumerate(colors[:n]):
        buf[8 + i * 3] = int(c[0]) & 255
        buf[9 + i * 3] = int(c[1]) & 255
        buf[10 + i * 3] = int(c[2]) & 255
    tx = 10 + n * 3
    if tx % 64 == 0:
        tx += 2
    dev.write(bytes(buf[:tx]))


def hex_rgb(s):
    s = str(s).lstrip('#')
    if len(s) != 6:
        return (255, 255, 255)
    try:
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return (255, 255, 255)


# ---------------------------------------------------------------------------
# 软件动态灯效（Direct Mode 逐帧生成，灵感来自 OpenRGB Effects / WS2812FX /
# FastLED 的经典效果）。这些不是固件预设，而是每帧算出每颗灯珠的 RGB 后经
# CDC 直控写入，真实生效；用户选的基色 / 速度 / 亮度都会参与运算。
# ---------------------------------------------------------------------------
EFFECT_MODES = ('comet', 'fire', 'twinkle', 'chase',
                'rainbow', 'breath', 'sparkle', 'wave')


def _palette(n, base):
    """把 1~3 个基色在灯带上插值成平滑渐变色板。"""
    base = [hex_rgb(c) if isinstance(c, str) else tuple(c) for c in (base or [])]
    if not base:
        base = [(255, 59, 48)]
    if len(base) == 1:
        return [base[0]] * n
    out = []
    seg = (n - 1) / (len(base) - 1)
    for i in range(n):
        x = i / max(1.0, seg)
        j = min(int(x), len(base) - 2)
        k = x - j
        a, b = base[j], base[j + 1]
        out.append(tuple(int(a[c] + (b[c] - a[c]) * k) for c in range(3)))
    return out


def _hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def render_effect(mode, t, n, base, speed=90):
    """返回 n 颗灯珠的 RGB 列表；所有效果都只用数学运算，不依赖外部数据。"""
    n = max(1, int(n))
    pal = _palette(n, base)
    sp = 0.35 + (int(speed) & 255) / 255.0 * 2.6
    q = t * sp
    out = []

    if mode == 'rainbow':
        # Rainbow Wave：色相沿灯带铺开并随时间流动，叠加少量用户基色
        for i in range(n):
            h = (i / max(1, n - 1)) * 0.85 + q * 0.12
            c = _hsv(h, 0.92, 1.0)
            out.append(tuple(int(c[x] * 0.78 + pal[i][x] * 0.22) for x in range(3)))
        return out

    if mode == 'fire':
        # Fire Flicker：暖色噪声 + 上暗下亮，基色作为火焰色调偏移
        for i in range(n):
            z = i / max(1, n - 1)
            f = 0.52 + 0.48 * math.sin(q * 8.1 + i * 1.9) * math.sin(q * 3.7 + i * 0.7)
            f = max(0.10, min(1.0, f)) * (1.0 - 0.38 * z)
            warm = (255, int(150 - 110 * z), int(24 + 26 * math.sin(q * 2 + i * 0.4)))
            out.append(tuple(int(warm[x] * 0.62 * f + pal[i][x] * 0.38 * f)
                             for x in range(3)))
        return out

    k = [0.0] * n
    if mode == 'comet':
        # Comet / Larson Scanner：亮点带指数拖尾来回扫
        u = (q % 2.4) / 2.4
        head = (1.0 - abs(u * 2 - 1)) * (n - 1)
        tail = max(3.0, n * 0.24)
        for i in range(n):
            k[i] = max(0.0, 1.0 - abs(i - head) / tail) ** 1.7
    elif mode == 'twinkle':
        # TwinkleFOX：稀疏尖峰随机点亮并渐隐
        for i in range(n):
            spike = max(0.0, math.sin(q * 2.3 + i * 2.399)) ** 8
            k[i] = 0.05 + 0.95 * spike * (0.55 + 0.45 * random.random())
    elif mode == 'chase':
        # Theater Chase / Running Lights：每 3 颗亮一颗，整列前移
        off = int(q * 9) % 3
        for i in range(n):
            k[i] = 1.0 if (i + off) % 3 == 0 else 0.06
    elif mode == 'breath':
        # Breathing：整体正弦呼吸 + 沿灯带的相位差
        for i in range(n):
            k[i] = 0.06 + 0.94 * ((math.sin(q * 1.7 - i * 0.10) + 1) / 2) ** 1.6
    elif mode == 'sparkle':
        # Hyper Sparkle：随机白点火花
        for i in range(n):
            if random.random() < 0.06:
                out.append((255, 255, 255))
            else:
                out.append(tuple(int(pal[i][x] * 0.16) for x in range(3)))
        return out
    elif mode == 'wave':
        # 多彩波浪：多个频率正弦叠加
        for i in range(n):
            v = (math.sin(q * 2.6 - i * 0.42) + math.sin(q * 1.3 + i * 0.21)) / 2
            k[i] = 0.05 + 0.95 * max(0.0, (v + 1) / 2) ** 1.4
    else:
        k = [1.0] * n

    return [tuple(int(pal[i][x] * min(1.0, k[i])) for x in range(3)) for i in range(n)]


class ScreenSampler:
    """GDI 抓屏，把画面缩到小网格取平均色。"""
    def __init__(self, cols=8, rows=1):
        self.cols, self.rows = cols, rows
        self.u = ctypes.windll.user32
        self.g = ctypes.windll.gdi32
        self.w = self.u.GetSystemMetrics(0)
        self.h = self.u.GetSystemMetrics(1)

    def sample(self):
        dc = self.u.GetDC(0)
        mem = self.g.CreateCompatibleDC(dc)
        cw, ch = self.cols, self.rows
        bmp = self.g.CreateCompatibleBitmap(dc, cw, ch)
        old = self.g.SelectObject(mem, bmp)
        self.g.StretchBlt(mem, 0, 0, cw, ch, dc, 0, 0, self.w, self.h, 0x00CC0020)
        colors = []
        for y in range(ch):
            for x in range(cw):
                v = self.g.GetPixel(mem, x, y) & 0xFFFFFF
                colors.append(((v >> 0) & 255, (v >> 8) & 255, (v >> 16) & 255))
        self.g.SelectObject(mem, old)
        self.g.DeleteObject(bmp)
        self.g.DeleteDC(mem)
        self.u.ReleaseDC(0, dc)
        return colors


class AudioSampler:
    """WASAPI 回路捕获，计算低频频段能量，输出 0..1。"""
    def __init__(self):
        self.ok = False
        self.rec = None
        try:
            import soundcard as sc
            spk = sc.default_speaker()
            mic = sc.get_microphone(id=str(spk.id), include_loopback=True)
            self.rec = mic.recorder(samplerate=48000, channels=2, blocksize=1024)
            self.rec.__enter__()
            self.ok = True
            self.name = spk.name
        except Exception as e:
            log('audio init: ' + str(e))

    def level(self):
        if not self.ok:
            return 0.0
        try:
            import numpy as np
            d = self.rec.record(numframes=1024)
            if d is None or not len(d):
                return 0.0
            mono = d.mean(axis=1)
            rms = float(np.sqrt((mono * mono).mean()))
            return min(1.0, rms * 220)
        except Exception:
            return 0.0

    def close(self):
        if self.ok:
            try:
                self.rec.__exit__(None, None, None)
            except Exception:
                pass


def read_command():
    try:
        with open(CMD, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def main():
    dev = None
    scr = None
    aud = None
    cur_mode = 'off'
    peak = 0.0
    try:
        dev = open_serial()
        log('serial ready')
    except Exception as e:
        write_status(ok=False, error=str(e))
        log('serial fail: ' + str(e))
        return

    write_status(ok=True, mode='off', message='特效引擎就绪')
    last_status = 0
    try:
        while True:
            cmd = read_command()
            if cmd and cmd.get('mode') != CMD_STATE['mode']:
                new_mode = cmd.get('mode', 'off')
                if new_mode == 'off':
                    for area in areas_of(CMD_STATE):
                        try:
                            hw_mode(dev, area, MODE_STATIC, CMD_STATE['leds'],
                                    [hex_rgb(c) for c in CMD_STATE['colors']], 60, 255)
                        except Exception:
                            pass
                    write_status(ok=True, mode='off', message='已恢复硬件灯效')
                elif new_mode != 'off' and cur_mode == 'off':
                    for area in areas_of(cmd):
                        try:
                            hw_mode(dev, area, MODE_DIRECT, cmd.get('leds', 30), [], 128, 255)
                        except Exception as e:
                            log('enter direct: ' + str(e))
                CMD_STATE.update({
                    'mode': new_mode,
                    'zones': cmd.get('zones', 'all'),
                    'leds': int(cmd.get('leds', 30)),
                    'brightness': int(cmd.get('brightness', 255)),
                    'speed': int(cmd.get('speed', 90)),
                    'colors': cmd.get('colors') or ['#ff3b30']
                })
                cur_mode = new_mode
                write_status(ok=True, mode=cur_mode, message='特效已切换为 ' + cur_mode)
                log('mode -> ' + cur_mode)

            if cur_mode == 'off':
                time.sleep(0.15)
                continue

            if cur_mode in EFFECT_MODES:
                # 纯软件生成，无需音频 / 屏幕采样器
                colors = render_effect(cur_mode, time.time(), CMD_STATE['leds'],
                                       CMD_STATE['colors'], CMD_STATE.get('speed', 90))

            elif cur_mode == 'screen':
                if scr is None:
                    scr = ScreenSampler(cols=min(CMD_STATE['leds'], 16))
                colors = scr.sample()
                n = CMD_STATE['leds']
                if len(colors) < n:
                    colors = [colors[i % len(colors)] for i in range(n)] if colors else [(255, 255, 255)] * n
                colors = colors[:n]

            else:
                if aud is None:
                    aud = AudioSampler()
                lv = aud.level()
                peak = max(lv, peak * 0.90)
                n = CMD_STATE['leds']
                base = [hex_rgb(c) for c in CMD_STATE['colors']]
                # 低频能量映射到亮度与色彩扩散
                cols = []
                for i in range(n):
                    ph = i / max(1, n - 1)
                    c = base[i % len(base)]
                    band = max(0.0, 1.0 - abs(ph - 0.5) * 2.0)
                    k = max(0.10, peak * (0.35 + band * 1.3))
                    cols.append(tuple(min(255, int(v * k)) for v in c))
                colors = cols

            bright = CMD_STATE['brightness'] / 255.0
            colors = [tuple(min(255, int(v * bright)) for v in c) for c in colors]
            for area in areas_of(CMD_STATE):
                try:
                    direct(dev, area, colors)
                except Exception as e:
                    log('direct: ' + str(e))
                    break
            time.sleep(0.045 if cur_mode == 'audio' else 0.055)

            if time.time() - last_status > 2:
                write_status(ok=True, mode=cur_mode, level=round(peak, 3))
                last_status = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        if aud:
            aud.close()
        if dev:
            try:
                dev.close()
            except Exception:
                pass


def areas_of(state):
    z = state.get('zones', 'all')
    if z == 'all' or not z:
        return AREAS
    try:
        return [int(x) for x in z if int(x) in AREAS]
    except Exception:
        return AREAS


if __name__ == '__main__':
    main()
