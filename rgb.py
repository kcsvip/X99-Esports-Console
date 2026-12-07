"""JGINYUE / JIGUANG ARGB V2 硬件灯效写入工具（供本地控制台调用）。

协议来源：OpenRGB JGINYUEInternalUSBV2Controller（GPL-2.0）。
HID: VID 1A86 / PID E30B，64 字节报文。
"""
import os
import sys
import json
import time

VID, PID = 0x1A86, 0xE30B
HID_HDR, REQ_STATUS, DL_ARGB_SETTING = 1, 0x0F, 1
AREA_NAMES = {
    4: "ARGB 风扇 1", 8: "ARGB 风扇 2", 16: "ARGB 风扇 3",
    32: "ARGB 风扇 4", 64: "ARGB 排针 5",
}

if not getattr(sys, 'frozen', False):
    internal = os.path.join(os.environ.get("LOCALAPPDATA", ""), "X99控制台", "_internal")
    if os.path.isdir(internal) and internal not in sys.path:
        sys.path.insert(0, internal)
    vendor = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_vendor')
    if os.path.isdir(vendor) and vendor not in sys.path:
        sys.path.insert(0, vendor)


def open_device():
    import hid
    dev = hid.device()
    dev.open(VID, PID)
    dev.set_nonblocking(False)
    return dev


def xfer(dev, payload, timeout=500):
    buf = bytearray(64)
    n = min(len(payload), 64)
    buf[:n] = payload[:n]
    written = dev.write(bytes(buf))
    if written is None or written < 0:
        raise RuntimeError("USB 写入被拒绝")
    time.sleep(0.02)
    data = dev.read(64, timeout)
    return list(data) if data else []


def handshake(dev):
    r = xfer(dev, [HID_HDR, REQ_STATUS])
    if len(r) < 13 or r[1] != REQ_STATUS:
        raise RuntimeError("ARGB 控制器未应答")
    mask = r[4]
    zones = []
    for i in range(8):
        if mask & (1 << i):
            area = 1 << i
            zones.append({
                "area": area,
                "name": AREA_NAMES.get(area, "ARGB 排针 0x%02X" % area),
                "maxLeds": r[5 + i] or 100,
            })
    if not zones:
        raise RuntimeError("控制器未上报任何 ARGB 排针")
    return zones


def clamp(v, lo, hi, default=0):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def parse_color(c):
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        return [clamp(c[0], 0, 255), clamp(c[1], 0, 255), clamp(c[2], 0, 255)]
    if isinstance(c, str):
        s = c.lstrip("#")
        if len(s) == 6:
            return [int(s[i:i + 2], 16) for i in (0, 2, 4)]
    return [255, 255, 255]


def main():
    try:
        req = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {"action": "status"}
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "参数解析失败: %s" % exc}, ensure_ascii=False))
        return

    dev = None
    try:
        dev = open_device()
        zones = handshake(dev)
        if req.get("action") == "status":
            print(json.dumps({"ok": True, "zones": zones}, ensure_ascii=False))
            return

        areas = req.get("zones") or [z["area"] for z in zones]
        if areas == "all":
            areas = [z["area"] for z in zones]
        areas = [clamp(a, 1, 255, 0) for a in areas]
        areas = [a for a in areas if a]
        if not areas:
            raise RuntimeError("未选择任何 ARGB 排针")

        mode = clamp(req.get("mode", 0x11), 0, 255, 0x11)
        colors = [parse_color(c) for c in (req.get("colors") or [[255, 255, 255]])][:8]
        speed = clamp(req.get("speed", 60), 0, 255, 60)
        brightness = clamp(req.get("brightness", 100), 0, 255, 100)
        leds = clamp(req.get("leds", 30), 0, 255, 30)
        direction = clamp(req.get("direction", 0), 0, 1, 0)

        applied = []
        for area in areas:
            payload = [
                HID_HDR, DL_ARGB_SETTING, area, mode, leds,
                (len(colors) & 0x0F) | ((direction & 1) << 4),
                speed, brightness,
            ]
            for color in colors:
                payload.extend(color)
            xfer(dev, payload, 2000)
            time.sleep(0.01)
            applied.append(area)

        print(json.dumps({
            "ok": True,
            "applied": applied,
            "mode": mode,
            "zones": zones,
        }, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
    finally:
        if dev is not None:
            try:
                dev.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
