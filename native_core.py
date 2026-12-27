# -*- coding: utf-8 -*-
"""SYSTEM CONTROL 纯 Qt 客户端 · 数据层

本模块直接与本机硬件/系统交互，不依赖任何 Web 服务、Node 进程或浏览器：
  * 温度/转速/风扇占空比：X99 硬件监控的 hwmon.json / hwmon_cmd.json
  * ARGB 灯效：rgb.py（USB HID 1A86:E30B）
  * 逐灯珠动态特效：live_rgb.py 守护进程（CDC 串口）
  * 键鼠统计：peripherals.py 守护进程（Raw Input）
  * 系统指标：PowerShell 性能计数器（EncodedCommand，避免中文编码问题）
  * 智能风扇 / 历史 / 警报 / 场景 / 电源 / 开机自启：全部本地 JSON + Win32 API
"""
import os
import sys
import re
import json
import time
import base64
import subprocess
import threading
import ctypes
from ctypes import wintypes

# 是否运行在 PyInstaller 打包后的安装版中
FROZEN = bool(getattr(sys, 'frozen', False))

# 只读资源根：源码版 = 源码目录；安装版 = PyInstaller 的 _internal 资源目录
# APP_ROOT 始终是 exe 所在目录（用于快捷方式工作目录与界面展示）
if FROZEN:
    APP_ROOT = os.path.dirname(os.path.abspath(sys.executable))
    RES_ROOT = getattr(sys, '_MEIPASS', APP_ROOT)
else:
    APP_ROOT = os.path.dirname(os.path.abspath(__file__))
    RES_ROOT = APP_ROOT

# 可写数据根：安装版统一放 %LOCALAPPDATA%\SYSTEM CONTROL，源码版沿用源码目录
_env_data = os.environ.get('WB_DATA_DIR', '').strip()
if _env_data:
    DATA_ROOT = _env_data
elif FROZEN:
    DATA_ROOT = os.path.join(os.environ.get('LOCALAPPDATA') or
                             os.path.expanduser('~'), 'SYSTEM CONTROL')
else:
    DATA_ROOT = RES_ROOT
try:
    os.makedirs(DATA_ROOT, exist_ok=True)
except Exception:
    pass


def _migrate_legacy():
    """安装版首次启动：把随程序附带的配置复制到可写数据目录（不覆盖已有）。"""
    if not FROZEN or DATA_ROOT == RES_ROOT:
        return
    import shutil as _sh
    names = ('hardware.json', 'autofan.json', 'history.json', 'scenes.json',
             'scene-active.json', 'telemetry.json', 'live_cmd.json',
             'live_status.json', 'peripherals.json', 'peripherals_config.json',
             'peripherals_cmd.json', 'native_prefs.json', 'native_client.ini',
             'battery.json', 'battery_hid_dump.txt')
    for n in names:
        src, dst = os.path.join(RES_ROOT, n), os.path.join(DATA_ROOT, n)
        try:
            if os.path.isfile(src) and not os.path.exists(dst):
                _sh.copy2(src, dst)
        except Exception:
            pass


_migrate_legacy()

LOCALAPP = os.environ.get('LOCALAPPDATA', '')
# 数据源统一收拢到本控制台的可写数据根，不再单开「X99控制台」目录。
# 守护程序把 data 写在「exe 所在目录的父目录\data」，因此 hwmon 部署在
# DATA_ROOT\hwmon\ 时，data 自然落到 DATA_ROOT\data\，两边路径一致。
HW_DATA = os.path.join(DATA_ROOT, 'data')
X99_DATA = HW_DATA  # 兼容别名：历史代码/验证脚本仍引用该名字

# 旧版遗留目录（历史「X99控制台」软件），仅用于升级时识别与清理，运行时不读写。
LEGACY_ROOT = os.path.join(LOCALAPP, 'X99控制台')
LEGACY_DATA = os.path.join(LEGACY_ROOT, 'data')
LEGACY_HWMON = os.path.join(LEGACY_ROOT, 'hwmon')

# ROOT 保持为「可写数据根」的兼容别名：现有所有配置读写代码无需改动
ROOT = DATA_ROOT

F_HW = os.path.join(HW_DATA, 'hwmon.json')
F_CMD = os.path.join(HW_DATA, 'hwmon_cmd.json')
F_RES = os.path.join(HW_DATA, 'hwmon_result.json')
F_TREE = os.path.join(HW_DATA, 'hwmon_tree.txt')

F_HARDWARE = os.path.join(ROOT, 'hardware.json')
F_AUTOFAN = os.path.join(ROOT, 'autofan.json')
F_HISTORY = os.path.join(ROOT, 'history.json')
F_SCENES = os.path.join(ROOT, 'scenes.json')
F_ACTIVE = os.path.join(ROOT, 'scene-active.json')
F_TELEMETRY = os.path.join(ROOT, 'telemetry.json')
F_LIVE_CMD = os.path.join(ROOT, 'live_cmd.json')
F_LIVE_STATUS = os.path.join(ROOT, 'live_status.json')
F_PERIPH_CMD = os.path.join(ROOT, 'peripherals_cmd.json')
F_PERIPH_STATE = os.path.join(ROOT, 'peripherals.json')
F_PERIPH_CONFIG = os.path.join(ROOT, 'peripherals_config.json')

# 只读资源根下的脚本路径（仅源码版直接执行；安装版走 --worker 子命令）
F_RGB_PY = os.path.join(RES_ROOT, 'rgb.py')
F_LIVE_PY = os.path.join(RES_ROOT, 'live_rgb.py')
F_PERIPH_PY = os.path.join(RES_ROOT, 'peripherals.py')
F_PREFS = os.path.join(ROOT, 'native_prefs.json')
F_STATE = os.path.join(ROOT, 'runtime_state.json')

CREATE_NO_WINDOW = 0x08000000
RGB_ZONES = [4, 8, 16, 32, 64]
RGB_ZONE_NAMES = {4: 'ARGB 风扇 1', 8: 'ARGB 风扇 2', 16: 'ARGB 风扇 3',
                  32: 'ARGB 风扇 4', 64: 'ARGB 排针 5'}

# ---------------------------------------------------------------------------
# 关机 / 注销保护
# ---------------------------------------------------------------------------
# 关机流程启动后本进程可能仍在采集，此时 CreateProcess 会失败（典型
# 0xc0000142 STATUS_DLL_INIT_FAILED），而子进程默认错误模式会让系统弹出
# 「powershell.exe - 应用程序错误」对话框，把关机卡住等人点「确定」。
# 所以这里做两件事：
#   1. 把本进程错误模式设为「不弹框」，之后创建的子进程继承该模式；
#   2. 维护全局关机标志，关机开始后所有外部采集入口直接短路。
SEM_FAILCRITICALERRORS = 0x0001
SEM_NOGPFAULTERRORBOX = 0x0002
SEM_NOOPENFILEERRORBOX = 0x8000

_SHUTTING_DOWN = threading.Event()


def _suppress_error_dialogs():
    """关掉本进程及此后创建子进程的系统错误弹窗（0xc0000142 之类）。"""
    try:
        ctypes.windll.kernel32.SetErrorMode(
            SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX)
    except Exception:
        pass


_suppress_error_dialogs()


def mark_shutting_down(reason='系统关机 / 注销'):
    """系统开始关机或注销：停止一切采集，不再拉起任何子进程。"""
    if not _SHUTTING_DOWN.is_set():
        _SHUTTING_DOWN.set()
        log('检测到%s，已停止全部后台采集' % reason)


def is_shutting_down():
    return _SHUTTING_DOWN.is_set()


def clear_shutting_down():
    """关机 / 注销被用户取消，恢复采集。"""
    if _SHUTTING_DOWN.is_set():
        _SHUTTING_DOWN.clear()
        log('关机已取消，恢复采集')

# 与 Web 版 index.html 完全一致的 JIGUANG ARGB V2 硬件模式表
RGB_MODES = [
    (17, '静态单色'), (18, '呼吸'), (20, '循环跑动'), (21, '随机闪烁'),
    (22, '弹簧'), (23, '波浪'), (25, '流水'), (26, '彩虹'),
    (27, '多彩波浪'), (28, '多彩循环'), (29, '日出'), (30, '旋转星芒'),
    (31, '流星'), (33, '循环呼吸'), (34, '落雨'), (35, '多彩流水 2'),
    (36, '多彩流水 1'), (37, '沙漏'), (15, '同步（全区）'), (16, '关闭'),
]

PREFS_DEFAULT = {
    'intervalMs': 2000,        # 主刷新周期
    'accent': '#ff3b30',       # 界面强调色
    'historyRange': 60,        # 历史范围（分钟）
    'autoUpdate': True,        # 启动时静默检查 GitHub Release
    'welcomeShown': False,     # 首次启动的作者 / 捐赠说明是否已展示
    # 采集守护提权计划任务：用户拒绝过 UAC 授权后不再每次启动打扰
    'daemonTaskDeclined': False,
}


def load_prefs():
    d = read_json(F_PREFS, {}) or {}
    out = dict(PREFS_DEFAULT)
    out.update({k: v for k, v in d.items() if k in PREFS_DEFAULT})
    return out


def save_prefs(patch):
    d = load_prefs()
    d.update({k: v for k, v in (patch or {}).items() if k in PREFS_DEFAULT})
    write_json(F_PREFS, d)
    return d


# ---------------------------------------------------------------------------
# 运行状态：退出前记住「灯效 / 风扇 / 动态特效 / 场景 / 页面」，
# 下次启动既能还原界面选项，也能按开关把设置重新写回硬件。
# 与 native_prefs.json（纯界面偏好）分开，避免互相污染。
# ---------------------------------------------------------------------------
STATE_DEFAULT = {
    'rgb': None,            # 界面当前灯效参数（含用户手动调过的颜色 / 速度）
    'rgbApplied': None,     # 最后一次真正写入硬件的参数
    'rgbPreset': None,      # 选中的预设序号；None = 自定义 / 关灯
    'rgbZones': [4, 8, 16, 32, 64],
    'fanMode': 'auto',      # auto = 智能调速 / manual = 手动占空比 / default = 主板默认
    'fanDuty': 60,
    'liveMode': 'off',      # off / audio / screen
    'liveLeds': 30,
    'liveBrightness': 200,
    'liveSpeed': 90,
    'liveColor': '#ff3b30',
    'powerName': None,
    'page': 0,
    'restoreHardware': True,  # 启动时把上次的灯效 / 风扇 / 特效重新写回硬件
}


def load_state():
    d = read_json(F_STATE, {}) or {}
    out = dict(STATE_DEFAULT)
    for k, v in d.items():
        out[k] = v
    # 防御：灯效参数可能被手工改坏，缺字段时补齐默认值
    for key in ('rgb', 'rgbApplied'):
        if isinstance(out.get(key), dict):
            base = {'mode': 27, 'colors': ['#b16cff', '#ff3ba7', '#21d4fd'],
                    'speed': 90, 'brightness': 255, 'leds': 30,
                    'direction': 0, 'zones': 'all'}
            base.update(out[key])
            out[key] = base
    return out


def save_state(patch):
    d = load_state()
    d.update(patch or {})
    write_json(F_STATE, d)
    return d


def log(msg):
    try:
        with open(os.path.join(ROOT, 'native_client.log'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('[%m-%d %H:%M:%S] ') + str(msg) + '\n')
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------
def read_json(path, fallback=None):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return fallback


def write_json(path, obj, bom=False):
    try:
        text = json.dumps(obj, ensure_ascii=False, indent=2)
        with open(path, 'w', encoding='utf-8-sig' if bom else 'utf-8') as f:
            f.write(text)
        return True
    except Exception as e:
        log('write_json %s: %r' % (path, e))
        return False


def clamp(v, lo, hi, default=0):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def python_exe():
    """优先用当前解释器；pythonw 环境下子进程同样无黑窗。"""
    return sys.executable or 'python.exe'


def worker_cmd(script):
    """构造 worker 完整命令行。

    安装版（PyInstaller frozen）没有独立 Python 解释器，改用同一份 exe 的
    `--worker <模块名>` 子命令；源码版仍直接执行 .py 脚本。
    """
    name = os.path.splitext(os.path.basename(script))[0]
    if FROZEN:
        return [sys.executable, '--worker', name]
    return [sys.executable, script]


def worker_env(extra=None):
    """给 worker 传递可写数据目录 / 资源目录 / 输出文件，避免写入只读安装目录。"""
    e = os.environ.copy()
    e['WB_DATA_DIR'] = DATA_ROOT
    e['WB_RES_DIR'] = RES_ROOT
    if extra:
        e.update(extra)
    return e


# 启动瞬间指标 / 遥测 / 电源 / 硬件重采集可能同时拉起 PowerShell，
# 并发进程会互相拖慢并触发超时（日志里大量「采集结果为空或格式异常」）。
# 所有 PowerShell 调用串行化，既能消除竞争，也便于定位真实错误。
_PS_LOCK = threading.Lock()

# -EncodedCommand 只解决了「传进去」的编码，回程仍按控制台代码页输出：
# PowerShell 5.1 会把含中文的路径 / 进程名按 GBK 写出，Python 侧按 UTF-8 解
# 就成了 U+FFFD（X99硬件监控.exe -> X99?????.exe），于是 daemon_task_status()
# 的路径比对永远不相等、任务被判成「未提权」。内联脚本统一先把输出编码切到
# UTF-8，解码端再留一次 GBK 兜底。
_PS_UTF8_PREFIX = (
    "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "$OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}; "
)


def _ps_wrap(script):
    """给内联 PowerShell 脚本套上 UTF-8 输出前缀。"""
    return _PS_UTF8_PREFIX + script


def _ps_decode(raw):
    """优先按 UTF-8 解码 PowerShell 输出，失败时回退系统代码页 GBK。"""
    if isinstance(raw, str):
        return raw
    raw = raw or b''
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('gbk', 'replace')


def ps_run(script, timeout=20):
    """执行 PowerShell 并把脚本中的 JSON 结果解析出来。

    用 -EncodedCommand（UTF-16LE base64）传递，彻底避开命令行中文编码问题。
    """
    with _PS_LOCK:
        if _SHUTTING_DOWN.is_set():
            # 关机阶段再起 powershell 只会得到一个起不来的进程 + 系统错误弹窗
            raise RuntimeError('系统正在关机，已跳过采集')
        enc = base64.b64encode(_ps_wrap(script).encode('utf-16le')).decode('ascii')
        proc = subprocess.run(
            ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-EncodedCommand', enc],
            capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        out = _ps_decode(proc.stdout)
        a, b = out.find('{'), out.rfind('}')
        if a < 0 or b <= a:
            raise RuntimeError('采集结果为空或格式异常（rc=%s, stdout=%r）'
                               % (proc.returncode, out[:120]))
        return json.loads(out[a:b + 1])


# ---------------------------------------------------------------------------
# 硬件监控（温度 / 转速 / 占空比）
# ---------------------------------------------------------------------------
HWMON_DAEMON = os.path.join(DATA_ROOT, 'hwmon', 'X99硬件监控.exe')
HWMON_MAIN = os.path.join(DATA_ROOT, 'hwmon', 'X99控制台.exe')
# 随包资源：安装包 / 单文件版内嵌的监控守护程序与依赖（只读）
HWMON_BUNDLED = os.path.join(RES_ROOT, 'hwmon')


def ensure_hwmon_deployed():
    """本机缺监控守护程序时，把随包组件部署到 DATA_ROOT\\hwmon 的标准目录。

    安装包 / 单文件版都内嵌 `_vendor/hwmon`；守护程序会在其父目录（DATA_ROOT）
    下建 data 子目录写 hwmon.json，因此数据源与配置全部统一在 SYSTEM CONTROL 目录。
    """
    if os.path.isfile(HWMON_DAEMON):
        return {'ok': True, 'deployed': False, 'path': HWMON_DAEMON}
    src = os.path.join(HWMON_BUNDLED, 'X99硬件监控.exe')
    if not os.path.isfile(src):
        return {'ok': False, 'deployed': False,
                'error': '随包资源未包含 X99硬件监控.exe', 'path': None}
    try:
        import shutil as _sh
        dest_dir = os.path.dirname(HWMON_DAEMON)
        os.makedirs(dest_dir, exist_ok=True)
        os.makedirs(HW_DATA, exist_ok=True)
        for name in os.listdir(HWMON_BUNDLED):
            s, d = os.path.join(HWMON_BUNDLED, name), os.path.join(dest_dir, name)
            if os.path.isfile(s) and not os.path.exists(d):
                _sh.copy2(s, d)
        log('已从随包资源部署 X99 硬件监控: %s' % dest_dir)
        return {'ok': True, 'deployed': True, 'path': HWMON_DAEMON}
    except Exception as e:
        return {'ok': False, 'deployed': False, 'error': str(e), 'path': None}


def read_hwmon():
    d = read_json(F_HW, {}) or {}
    ts = d.get('ts') or 0
    d['ageSec'] = max(0, int(time.time() - float(ts)))
    d['fresh'] = d['ageSec'] <= 15
    return d


def hwmon_health(hw=None, log_change=True):
    """校验 hwmon 快照是否真的枚举到了硬件，避免「进程活着但读不到传感器」。

    PawnIO 驱动缺失时，LibreHardwareMonitor 0.9.5+ 的 c.Open() 会静默降级：
    日志写「采集已启动」、GPU 走 IGCL 仍能读到温度，但 CPU/Super IO 全空。
    只看 fresh（快照时间新鲜）会把这种假成功判成正常，因此必须校验枚举结果。
    """
    hw = hw if hw is not None else read_hwmon()
    fresh = bool(hw.get('fresh'))
    cpu_vals = [hw.get(k) for k in ('cpu_package', 'cpu_max', 'cpu_avg', 'cpu_mhz')]
    cpu_n = sum(1 for v in cpu_vals if isinstance(v, (int, float)) and v > 0)
    sio = str(hw.get('superio') or '').strip()
    fans = [str(f.get('n') or '') for f in (hw.get('fans') or []) if isinstance(f, dict)]
    ctrls = [str(c.get('n') or '') for c in (hw.get('controls') or []) if isinstance(c, dict)]
    gpu = hw.get('gpu') or {}
    gpu_name = str(gpu.get('name') or '')
    gpu_temp = gpu.get('temp')

    if not fresh:
        level = 'off'
        reason = '快照已过期，硬件监控未刷新'
    elif cpu_n == 0 and not sio:
        level = 'degraded'
        reason = '监控进程在跑，但没有枚举到 CPU / Super I/O（常见于 PawnIO 驱动缺失）'
    else:
        level = 'ok'
        reason = '已枚举到 CPU / Super I/O，传感器数据可信'

    health = {
        'level': level, 'reason': reason, 'fresh': fresh,
        'counts': {'cpu': cpu_n, 'superio': 1 if sio else 0,
                   'fans': len(fans), 'controls': len(ctrls),
                   'gpu': 1 if (gpu_name or isinstance(gpu_temp, (int, float))) else 0},
        'names': {'superio': sio, 'fans': fans, 'controls': ctrls, 'gpu': gpu_name},
        'gpuTemp': gpu_temp,
    }
    # 只记录状态变化，避免每 2 秒刷屏
    if log_change and _HWMON_STATE.get('level') != level:
        _HWMON_STATE['level'] = level
        log('数据源状态: %s | %s | 枚举 CPU=%s SuperIO=%s(%s) 风扇=%s[%s] 控制=%s GPU=%s(%s°C)'
            % (level, reason, cpu_n, 1 if sio else 0, sio or '-', len(fans),
               ','.join(fans) or '-', len(ctrls), gpu_name or '-', gpu_temp))
    return health


_HWMON_STATE = {'level': None}


def hwmon_daemon_path():
    for p in (HWMON_DAEMON, HWMON_MAIN):
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------------------
# 高权限采集守护的计划任务
# ---------------------------------------------------------------------------
# X99硬件监控.exe 通过 PawnIO 读 MSR / Super I/O，而 PawnIO 设备对象
# （ROOT\PAWNIO\0000）的 DACL 只给 SYSTEM 与 Administrators 完全访问权。
# 控制台若用普通权限 Popen 拉起它，LHM 的 c.Open() 会静默降级：进程活着、
# GPU 走 IGCL 仍有温度，但 CPU 温度/时钟/功耗全空、Super I/O 枚举为空。
# 因此守护程序必须跑在提权上下文。为避免控制台整体提权（界面/托盘不宜提权），
# 用「RunLevel=Highest 的计划任务」承载提权：任务由管理员注册一次，
# 之后普通用户用 schtasks /Run 启动它，由任务计划服务发放提权令牌，不再弹 UAC。
HWMON_TASK = 'SYSTEM CONTROL-硬件监控'
HWMON_TASK_OLD = 'X99控制台-硬件监控'
DAEMON_PROC = 'X99硬件监控.exe'


def _psq(s):
    """PowerShell 单引号字符串字面量转义。"""
    return "'" + str(s).replace("'", "''") + "'"


def is_admin():
    """当前进程是否已提权。"""
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def daemon_running():
    """守护程序是否已有实例在跑（它是全局单实例，只要有实例即可复用）。"""
    script = ("$p = @(Get-CimInstance Win32_Process -Filter "
              "\"name='%s'\"); "
              "@{'count'=$p.Count;'pids'=@($p.ProcessId)} | ConvertTo-Json -Compress"
              % DAEMON_PROC)
    try:
        r = ps_run(script, timeout=15)
    except Exception as e:
        log('查询守护程序进程失败: %r' % e)
        return {'running': False, 'count': 0, 'error': str(e)}
    pids = r.get('pids') or []
    if not isinstance(pids, list):
        pids = [pids]
    return {'running': int(r.get('count') or 0) > 0,
            'count': int(r.get('count') or 0), 'pids': pids}


def kill_daemon():
    """结束所有守护实例。

    守护程序的单实例锁是全局的（不按目录、不按会话）：换实例前不清场，
    新起的进程会直接「已有实例在跑」退出，提权重启就永远不生效。
    """
    script = (
        "$k = @(); "
        "Get-CimInstance Win32_Process -Filter \"name='%s'\" | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
        "-ErrorAction SilentlyContinue; $k += $_.ProcessId }; "
        "@{'killed'=@($k)} | ConvertTo-Json -Compress" % DAEMON_PROC)
    try:
        r = ps_run(script, timeout=25)
    except Exception as e:
        log('结束守护程序失败: %r' % e)
        return {'ok': False, 'error': str(e), 'killed': []}
    killed = r.get('killed') or []
    if not isinstance(killed, list):
        killed = [killed]
    log('已结束守护程序实例: %s' % (killed or '（无）'))
    return {'ok': True, 'killed': killed}


def daemon_task_status():
    """读取计划任务状态，判断能否用它承载提权启动。"""
    exe = os.path.join(DATA_ROOT, 'hwmon', DAEMON_PROC)
    script = (
        "$r = @{'exists'=$false;'runLevel'='';'state'='';'exe'='';'error'=''}; "
        "try { $t = Get-ScheduledTask -TaskName %s -ErrorAction Stop; "
        "  $r.exists = $true; "
        "  $r.runLevel = [string]$t.Principal.RunLevel; "
        "  $r.state = [string]$t.State; "
        "  foreach($a in @($t.Actions)) { "
        "    if ($a.Execute) { $r.exe = [string]$a.Execute; break } } "
        "} catch { $r.error = $_.Exception.Message }; "
        "$r | ConvertTo-Json -Compress" % _psq(HWMON_TASK))
    try:
        r = ps_run(script, timeout=20)
    except Exception as e:
        return {'exists': False, 'runLevel': '', 'exe': '',
                'error': '查询计划任务失败: %r' % e}
    exists = bool(r.get('exists'))
    run_level = str(r.get('runLevel') or '')
    task_exe = str(r.get('exe') or '').strip('"')
    matches = bool(task_exe) and \
        os.path.normcase(os.path.abspath(task_exe)) == os.path.normcase(exe)
    return {
        'name': HWMON_TASK, 'exists': exists, 'runLevel': run_level,
        'state': str(r.get('state') or ''), 'exe': task_exe,
        'expectedExe': exe, 'matchesExe': matches,
        # 只有 Highest 且指向当前守护程序的任务才能真正拿到 Ring0
        'elevated': exists and run_level.lower() == 'highest' and matches,
        'error': str(r.get('error') or ''),
    }


def _task_register_ps():
    """生成注册/覆盖计划任务的 PowerShell（RunLevel=Highest，登录后 20s 启动）。"""
    exe = os.path.join(DATA_ROOT, 'hwmon', DAEMON_PROC)
    return (
        "$name = %s; $exe = %s; "
        "$u = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name; "
        "$a = New-ScheduledTaskAction -Execute ('\"' + $exe + '\"') "
        "-WorkingDirectory (Split-Path -Parent $exe); "
        "$tr = New-ScheduledTaskTrigger -AtLogOn; $tr.Delay = 'PT20S'; "
        "$p = New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive "
        "-RunLevel Highest; "
        "$s = New-ScheduledTaskSettingsSet "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 72) "
        "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-MultipleInstances IgnoreNew -StartWhenAvailable; "
        "Register-ScheduledTask -TaskName $name -Action $a -Trigger $tr "
        "-Principal $p -Settings $s -Force -ErrorAction Stop | Out-Null; "
        "@{'ok'=$true;'name'=$name} | ConvertTo-Json -Compress"
        % (_psq(HWMON_TASK), _psq(exe)))


def install_daemon_task(elevate=True, timeout=120):
    """注册承载提权的采集守护计划任务。

    已提权时直接注册；未提权时可用 elevate=True 通过 UAC 提权一次性注册
    （会弹一次 UAC，之后启动守护不再需要提权）。
    """
    dep = ensure_hwmon_deployed()
    if not dep.get('ok'):
        return {'ok': False, 'error': dep.get('error') or '守护程序未部署'}
    script = _task_register_ps()
    elevated = is_admin()
    try:
        if elevated:
            enc = base64.b64encode(_ps_wrap(script).encode('utf-16le')).decode('ascii')
            proc = subprocess.run(
                ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                 '-EncodedCommand', enc],
                capture_output=True, timeout=timeout,
                creationflags=CREATE_NO_WINDOW)
            rc = proc.returncode
            out = _ps_decode(proc.stdout)
            err = _ps_decode(proc.stderr)[-400:]
        elif elevate:
            # 通过 RunAs 提权执行同一段脚本，等待结果退出码
            inner = (
                "$p = Start-Process -FilePath 'powershell.exe' "
                "-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass',"
                "'-EncodedCommand',%s) -Verb RunAs -Wait -PassThru; "
                "exit $p.ExitCode" % _psq(enc_of(_ps_wrap(script))))
            enc2 = base64.b64encode(_ps_wrap(inner).encode('utf-16le')).decode('ascii')
            proc = subprocess.run(
                ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                 '-EncodedCommand', enc2],
                capture_output=True, timeout=timeout,
                creationflags=CREATE_NO_WINDOW)
            rc = proc.returncode
            out = _ps_decode(proc.stdout)
            err = _ps_decode(proc.stderr)[-400:]
        else:
            return {'ok': False, 'error': '注册计划任务需要管理员权限',
                    'needsAdmin': True}
    except Exception as e:
        return {'ok': False, 'error': '注册计划任务异常: %r' % e}
    ok = rc == 0
    log('注册采集守护计划任务: rc=%s ok=%s %s'
        % (rc, ok, (err or out)[:300]))
    return {'ok': ok, 'returncode': rc, 'elevated': elevated,
            'task': daemon_task_status(),
            'error': '' if ok else (err or out or 'rc=%s' % rc)}


def enc_of(script):
    """把 PowerShell 脚本文本编码成 -EncodedCommand 可用的 base64。"""
    return base64.b64encode(script.encode('utf-16le')).decode('ascii')


def run_daemon_task(timeout=20):
    """用任务计划服务启动采集守护（提权令牌由服务发放，客户端不提权、不弹 UAC）。"""
    script = (
        "$r = @{'ok'=$false;'error'=''}; "
        "try { schtasks.exe /Run /TN %s | Out-Null; $r.ok = $true } "
        "catch { $r.error = $_.Exception.Message }; "
        "$r | ConvertTo-Json -Compress" % _psq(HWMON_TASK))
    try:
        r = ps_run(script, timeout=timeout)
    except Exception as e:
        return {'ok': False, 'error': '启动计划任务失败: %r' % e}
    ok = bool(r.get('ok'))
    log('通过计划任务启动采集守护: ok=%s %s' % (ok, r.get('error') or ''))
    return {'ok': ok, 'error': str(r.get('error') or '')}


# ---------------------------------------------------------------------------
# 一键检测并修复（设置关于 → 数据源与兼容性）
# ---------------------------------------------------------------------------
# 面向「换了主板 / 换了机器 / 重装系统」的用户：把 平台 → 驱动 → 提权通道 →
# 传感器枚举 四层一次查清，并把能自动修的修掉。所有结论都来自本机实采，
# 不依赖主板型号白名单，因此别的 X99 平台（Nuvoton / ITE / Fintek 各家
# Super I/O）也能直接跑，不会因为「不是 X99M GAMING D3/ARGB」就罢工。
KNOWN_SUPERIO = (
    'NCT6776', 'NCT6779', 'NCT6791', 'NCT6792', 'NCT6793', 'NCT6795',
    'NCT6796', 'NCT6797', 'NCT6798', 'NCT5532', 'NCT6106', 'NCT6683',
    'IT8620', 'IT8628', 'IT8686', 'IT8688', 'IT8728', 'IT8732', 'IT8772',
    'F71808', 'F71868', 'F71869', 'F71882', 'F71889',
)

# 判断某个进程是否跑在提权令牌下：OpenProcess(TokenElevation) 是唯一可靠口径，
# tasklist 的「用户名」列在高完整性/低完整性之间分不出来。
_TOKEN_ELEV_PS = r"""
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class TokChk {
  [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(int access, bool inherit, int pid);
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool OpenProcessToken(IntPtr proc, int access, out IntPtr token);
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool GetTokenInformation(IntPtr token, int cls, out int info, int len, out int ret);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  public static string Check(int pid) {
    IntPtr ph = OpenProcess(0x1000, false, pid);
    if (ph == IntPtr.Zero) return "open:" + Marshal.GetLastWin32Error();
    IntPtr th;
    if (!OpenProcessToken(ph, 0x0008, out th)) { CloseHandle(ph); return "token:" + Marshal.GetLastWin32Error(); }
    int info, ret;
    bool ok = GetTokenInformation(th, 20, out info, 4, out ret);
    CloseHandle(th); CloseHandle(ph);
    if (!ok) return "info:" + Marshal.GetLastWin32Error();
    return info != 0 ? "yes" : "no";
  }
}
'@
@{'result'=[TokChk]::Check(%d)} | ConvertTo-Json -Compress
"""


def pid_elevated(pid):
    """'yes' / 'no' / 'open:5' 这类错误前缀。用于区分「在跑」和「跑对了」。"""
    try:
        r = ps_run(_TOKEN_ELEV_PS % int(pid), timeout=40)
    except Exception as e:
        return 'error:%r' % e
    return str(r.get('result') or 'unknown')


def daemon_elevated():
    """守护实例是否跑在提权上下文；没有实例时 elevated 为 None。"""
    r = daemon_running()
    if not r.get('running'):
        return {'running': False, 'elevated': None, 'pids': [], 'detail': {}}
    detail, pids = {}, []
    for pid in (r.get('pids') or [])[:4]:
        try:
            pid = int(pid)
        except Exception:
            continue
        pids.append(pid)
        detail[pid] = pid_elevated(pid)
    return {'running': True,
            'elevated': any(v == 'yes' for v in detail.values()),
            'pids': pids, 'detail': detail}


def system_profile():
    """读取系统与平台信息，供体检报告与 Issue 反馈使用。"""
    script = (
        "$o = Get-CimInstance Win32_OperatingSystem; "
        "$p = Get-CimInstance Win32_Processor | Select-Object -First 1; "
        "$b = Get-CimInstance Win32_BaseBoard | Select-Object -First 1; "
        "$f = Get-CimInstance Win32_BIOS | Select-Object -First 1; "
        "@{'os'=('' + $o.Caption); 'build'=('' + $o.BuildNumber); "
        "'arch'=('' + $o.OSArchitecture); 'cpu'=('' + $p.Name); "
        "'cores'=$p.NumberOfCores; 'threads'=$p.NumberOfLogicalProcessors; "
        "'board'=((('' + $b.Manufacturer) + ' ' + ('' + $b.Product)).Trim()); "
        "'bios'=('' + $f.SMBIOSBIOSVersion)} | ConvertTo-Json -Compress")
    try:
        r = ps_run(script, timeout=30)
    except Exception as e:
        return {'error': '读取系统信息失败: %r' % e}
    prof = {}
    for k in ('os', 'build', 'arch', 'cpu', 'cores', 'threads', 'board', 'bios'):
        v = r.get(k)
        prof[k] = v.strip() if isinstance(v, str) else v
    prof['x99'] = is_x99_platform(prof)
    return prof


def is_x99_platform(prof=None):
    """粗判是否 X99 / C610 平台：只影响措辞，不作为功能门槛。"""
    txt = ('%s %s' % ((prof or {}).get('cpu') or '', (prof or {}).get('board') or '')).upper()
    for m in ('X99', 'C610', 'E5-16', 'E5-26', 'E5-46', 'XEON E5', 'I7-58', 'I7-59'):
        if m in txt:
            return True
    return False


def selfcheck():
    """四层体检。返回 {items, profile, health, summary}。"""
    items = []

    def add(key, title, level, detail, fixable=False):
        items.append({'key': key, 'title': title, 'level': level,
                      'detail': detail, 'fixable': bool(fixable)})

    prof = system_profile()
    if prof.get('error'):
        add('platform', '系统与平台', 'warn', prof['error'])
    else:
        add('platform', '系统与平台', 'ok',
            '%s（%s）· CPU：%s（%s 核 %s 线程）· 主板：%s · BIOS：%s'
            % (prof.get('os') or '-', prof.get('arch') or '-',
               prof.get('cpu') or '-', prof.get('cores'), prof.get('threads'),
               prof.get('board') or '未读取到', prof.get('bios') or '-'))
        if not prof.get('x99'):
            add('platform_x99', '平台识别', 'warn',
                '未识别为 X99 / C610 平台，功能仍会尽量启用；'
                'Super I/O 与风扇通道取决于主板芯片是否被监控组件收录。')

    # ---- 驱动层 ----
    drv_state = {'needed': False, 'installed': True, 'message': ''}
    try:
        import native_pawnio as _pawnio
        drv_state = _pawnio.status()
        if (not drv_state.get('needed')) or drv_state.get('installed'):
            add('driver', '内核驱动（PawnIO）', 'ok', drv_state.get('message') or '已就绪')
        else:
            add('driver', '内核驱动（PawnIO）', 'fail',
                '未安装 PawnIO：监控进程会「假成功」——快照在刷新、显卡温度正常，'
                '但 CPU 温度 / 频率 / Super I/O 全空。', fixable=True)
    except Exception as e:
        add('driver', '内核驱动（PawnIO）', 'warn', '驱动状态检测失败：%r' % e)

    # ---- 守护文件 ----
    if os.path.isfile(HWMON_DAEMON):
        add('daemon_file', '采集守护程序', 'ok', HWMON_DAEMON)
    else:
        add('daemon_file', '采集守护程序', 'fail',
            '未找到 %s，请先部署随包组件。' % HWMON_DAEMON, fixable=True)

    # ---- 提权通道 ----
    task = daemon_task_status()
    if not task.get('exists'):
        add('task', '提权计划任务', 'fail',
            '未注册「%s」：守护只能以普通权限启动，读不到 MSR / Super I/O。' % HWMON_TASK,
            fixable=True)
    elif not task.get('elevated'):
        add('task', '提权计划任务', 'fail',
            '任务存在但不符合要求（RunLevel=%s，指向 %s）；需要 RunLevel=Highest 且指向 %s。'
            % (task.get('runLevel') or '-', task.get('exe') or '-', HWMON_DAEMON),
            fixable=True)
    else:
        add('task', '提权计划任务', 'ok',
            'RunLevel=Highest，状态 %s，指向 %s' % (task.get('state') or '-',
                                                   task.get('exe') or '-'))

    # ---- 进程层 ----
    de = daemon_elevated()
    if not de.get('running'):
        add('proc', '采集进程', 'warn', '当前未运行（启动监控时会自动拉起）。', fixable=True)
    elif de.get('elevated') is True:
        add('proc', '采集进程', 'ok',
            'PID %s 运行在提权令牌下。' % ', '.join(str(p) for p in de.get('pids') or []))
    elif de.get('elevated') is False:
        add('proc', '采集进程', 'fail',
            'PID %s 仍在普通权限下运行：能刷新快照、能读显卡，但 CPU / Super I/O 为空。'
            % ', '.join(str(p) for p in de.get('pids') or []), fixable=True)
    else:
        add('proc', '采集进程', 'warn',
            '无法确认守护进程令牌（%s），可尝试用计划任务重启。' % (de.get('detail') or {}),
            fixable=True)

    # ---- 传感器枚举 ----
    hw = read_hwmon()
    health = hwmon_health(hw, log_change=False)
    lvl = health.get('level')
    counts = health.get('counts') or {}
    detail = ('CPU=%s 项 · Super I/O=%s · 风扇=%s · 控制=%s · GPU=%s · 封装温度=%s°C · 频率=%sMHz'
              % (counts.get('cpu'), counts.get('superio'), counts.get('fans'),
                 counts.get('controls'), counts.get('gpu'),
                 hw.get('cpu_package'), hw.get('cpu_mhz')))
    add('snapshot', '传感器枚举',
        {'ok': 'ok', 'degraded': 'fail', 'off': 'warn'}.get(lvl, 'warn'),
        (health.get('reason') or '') + '｜' + detail,
        fixable=(lvl != 'ok'))

    # ---- Super I/O 型号（不白名单化，只提示是否已收录）----
    sio = (hw.get('superio') or '').strip()
    if sio:
        known = any(k in sio.upper() for k in KNOWN_SUPERIO)
        add('superio', 'Super I/O 芯片', 'ok' if known else 'warn',
            ('%s（监控组件已收录，温控与风扇可直接使用）' % sio) if known else
            ('%s（已枚举但不在已知列表内；读数若缺失，请「导出硬件检测报告」反馈，'
             '可据此补支持）' % sio))

    fails = [i for i in items if i['level'] == 'fail']
    warns = [i for i in items if i['level'] == 'warn']
    summary = {
        'level': 'fail' if fails else ('warn' if warns else 'ok'),
        'fails': len(fails), 'warns': len(warns),
        'fixable': len([i for i in items if i['fixable']]),
    }
    return {'items': items, 'profile': prof, 'health': health,
            'summary': summary, 'driver': drv_state}


def autofix(progress=None, allow_driver=False, wait=45):
    """按「部署 → 任务 → 进程 → 复检」顺序修掉能自动修的部分。

    驱动安装会弹 UAC 并从官方源下载，因此默认不在自动流程里做，
    需要调用方显式传 allow_driver=True（界面会先征得用户同意）。
    """
    steps = []

    def note(key, title, ok, detail=''):
        steps.append({'key': key, 'title': title, 'ok': bool(ok),
                      'detail': detail})
        log('[自检修复] %s -> %s | %s' % (title, 'OK' if ok else 'FAIL', detail))
        if progress:
            try:
                progress(title, bool(ok), detail)
            except Exception:
                pass

    before = selfcheck()

    # 1) 守护程序就位
    try:
        dep = ensure_hwmon_deployed()
        note('deploy', '部署采集守护程序', bool(dep.get('ok')),
             ('已从随包资源部署到 %s' % os.path.dirname(HWMON_DAEMON))
             if dep.get('deployed') else
             (os.path.dirname(HWMON_DAEMON) if dep.get('ok')
              else str(dep.get('error') or '未知错误')))
    except Exception as e:
        note('deploy', '部署采集守护程序', False, repr(e))

    # 2) 提权计划任务
    try:
        task = daemon_task_status()
        if task.get('elevated'):
            note('task', '提权计划任务', True, '已存在且合规，跳过重注册。')
        else:
            r = install_daemon_task(elevate=True)
            note('task', '注册提权计划任务', bool(r.get('ok')),
                 ('已注册「%s」（RunLevel=Highest）' % HWMON_TASK) if r.get('ok')
                 else ('注册失败：%s' % (r.get('error') or '未知错误')))
    except Exception as e:
        note('task', '注册提权计划任务', False, repr(e))

    # 3) 重启守护到提权上下文（全局单实例，必须先清场）
    try:
        de = daemon_elevated()
        if de.get('running') and de.get('elevated') is True:
            note('proc', '采集进程', True,
                 'PID %s 已在提权上下文运行。'
                 % ', '.join(str(p) for p in de.get('pids') or []))
        else:
            if de.get('running'):
                k = kill_daemon()
                note('proc_stop', '结束普通权限实例', bool(k.get('ok')),
                     'PIDs %s' % (k.get('killed') or []))
                time.sleep(1.2)
            r = run_daemon_task()
            note('proc', '以提权身份启动采集', bool(r.get('ok')),
                 '已通过计划任务启动（不提权、不弹 UAC）' if r.get('ok')
                 else ('启动失败：%s' % (r.get('error') or '未知错误')))
    except Exception as e:
        note('proc', '以提权身份启动采集', False, repr(e))

    # 4) 驱动（需用户同意）
    if allow_driver:
        try:
            import native_pawnio as _pawnio
            st = _pawnio.status()
            if st.get('needed') and not st.get('installed'):
                r = _pawnio.repair(allow_download=True)
                note('driver', '安装 PawnIO 驱动', bool(r.get('ok')),
                     '已安装%s' % ('（需重启生效）' if r.get('reboot') else '')
                     if r.get('ok') else
                     ('安装失败：%s' % (r.get('error') or '未知错误')))
            else:
                note('driver', '安装 PawnIO 驱动', True, '当前无需安装，跳过。')
        except Exception as e:
            note('driver', '安装 PawnIO 驱动', False, repr(e))

    # 5) 等首轮采集后复检
    deadline = time.time() + max(10, int(wait))
    while time.time() < deadline:
        hw = read_hwmon()
        if hw.get('fresh') and hw.get('ok'):
            break
        time.sleep(2)

    after = selfcheck()
    ok = (after.get('summary') or {}).get('level') != 'fail'
    return {'ok': ok, 'steps': steps, 'before': before, 'after': after}


def selfcheck_report(res=None):
    """把体检结果渲染成可复制的纯文本（Issue / 反馈用）。"""
    res = res or selfcheck()
    prof = res.get('profile') or {}
    lines = ['== 一键检测报告 ==',
             '系统：%s %s (%s)' % (prof.get('os') or '-', prof.get('build') or '',
                              prof.get('arch') or '-'),
             'CPU：%s（%sC/%sT）' % (prof.get('cpu') or '-', prof.get('cores'),
                                  prof.get('threads')),
             '主板：%s' % (prof.get('board') or '-'),
             'BIOS：%s' % (prof.get('bios') or '-'),
             '提权计划任务：%s' % HWMON_TASK,
             '守护程序：%s' % HWMON_DAEMON,
             '']
    mark = {'ok': '[OK]  ', 'warn': '[注意]', 'fail': '[异常]'}
    for it in res.get('items') or []:
        lines.append('%s %s：%s' % (mark.get(it['level'], '[?]'),
                                   it['title'], it['detail']))
    s = res.get('summary') or {}
    lines.append('')
    lines.append('汇总：%s（异常 %s 项 / 注意 %s 项 / 可自动修复 %s 项）'
                 % ({'ok': '全部通过', 'warn': '可用但有提示',
                     'fail': '存在阻断问题'}.get(s.get('level'), '-'),
                    s.get('fails'), s.get('warns'), s.get('fixable')))
    return '\n'.join(lines)


def start_hwmon_daemon():
    """启动本机 X99 硬件监控（写 hwmon.json、响应风扇命令的那个程序）。

    启动顺序（优先保证提权上下文，否则 CPU/Super I/O 会「假成功」为空）：
      1. 已有实例在跑 → 直接复用（全局单实例）；
      2. 计划任务存在且 RunLevel=Highest → 用 schtasks /Run 启动，不提权、不弹 UAC；
      3. 回退直接 Popen。此时若自身未提权，CPU 温度/风扇仍会读不到，
         返回值里给出 needsElevation 供界面提示用户注册计划任务。
    """
    dep = ensure_hwmon_deployed()
    p = hwmon_daemon_path()
    if not p:
        return {'ok': False, 'error': dep.get('error') or '未找到 X99 硬件监控程序'}

    running = daemon_running()
    if running.get('running'):
        log('采集守护已在运行，复用现有实例: pids=%s' % running.get('pids'))
        return {'ok': True, 'already': True, 'path': p,
                'pids': running.get('pids'),
                'deployed': bool(dep.get('deployed')), 'via': 'existing'}

    task = daemon_task_status()
    if task.get('elevated'):
        r = run_daemon_task()
        if r.get('ok'):
            return {'ok': True, 'path': p, 'deployed': bool(dep.get('deployed')),
                    'via': 'task', 'task': HWMON_TASK,
                    'needsElevation': False}

    try:
        subprocess.Popen(
            [p], cwd=os.path.dirname(p),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL)
        log('已启动硬件监控守护（直接启动，提权=%s）: %s' % (is_admin(), p))
        return {'ok': True, 'path': p, 'deployed': bool(dep.get('deployed')),
                'via': 'popen', 'needsElevation': not is_admin(),
                'task': task}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def set_fan(action='status', index=-1, value=60):
    """向 X99 硬件监控写命令并等待结果文件。返回 (ok, info)。"""
    if action == 'status':
        return True, read_hwmon()
    payload = {'a': 'default', 'i': index} if action == 'default' else \
              {'a': 'set', 'i': index, 'v': clamp(value, 0, 100, 60)}
    try:
        if os.path.isfile(F_RES):
            os.remove(F_RES)
        write_json(F_CMD, payload)
    except Exception as e:
        return False, {'error': '命令写入失败: %s' % e}

    deadline = time.time() + 4.0
    while time.time() < deadline:
        if os.path.isfile(F_RES):
            r = read_json(F_RES, None)
            if r is not None:
                return True, r
        time.sleep(0.12)
    return False, {'error': '硬件监控未响应（4 秒超时）'}


def export_hw_tree(timeout=6.0):
    """请求硬件监控导出 LHM 原生硬件树到 hwmon_tree.txt，返回 (ok, text/err)。

    监控程序收到 hwmon_cmd.json 里的 {'a':'tree'} 后，会把它枚举到的所有
    硬件（含 SuperIO 芯片型号与基地址、温度、风扇、控制通道）写成文本。
    这是定位「DLL 支持芯片但探测不到」类问题的关键证据：能直接看出
    SuperIO 是否被枚举、有没有因为非标准 I/O 地址被 LHM 丢弃。
    """
    if not hwmon_daemon_path():
        return False, '硬件监控未部署或未运行'
    try:
        if os.path.isfile(F_TREE):
            os.remove(F_TREE)
        write_json(F_CMD, {'a': 'tree'})
    except Exception as e:
        return False, '导出命令写入失败: %s' % e
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.isfile(F_TREE):
            try:
                with open(F_TREE, 'r', encoding='utf-8', errors='replace') as f:
                    txt = f.read()
                return (bool(txt.strip()), txt if txt.strip()
                        else '硬件树为空')
            except Exception as e:
                return False, '读取硬件树失败: %s' % e
        time.sleep(0.12)
    return False, '硬件监控未在 %ss 内导出硬件树（请确认监控进程在运行）' % int(timeout)


def hw_diagnostic_report():
    """汇总导出报告所需的关键信息（原始文本，含本机路径，供用户自行脱敏后提交）。"""
    parts = []
    ok, tree = export_hw_tree()
    parts.append('== 硬件树（LHM 原生探测结果）==')
    parts.append(tree if ok else '[导出失败] %s' % tree)
    hw = read_hwmon()
    parts.append('')
    parts.append('== hwmon.json 关键字段 ==')
    for k in ('ts', 'ok', 'cpu_package', 'cpu_max', 'cpu_avg', 'cpu_mhz',
              'cpu_mhz_max', 'mobo', 'superio'):
        parts.append('%s = %s' % (k, hw.get(k)))
    parts.append('fans = %s' % json.dumps(hw.get('fans') or [], ensure_ascii=False))
    parts.append('controls = %s' % json.dumps(hw.get('controls') or [], ensure_ascii=False))
    health = hwmon_health(hw, log_change=False)
    parts.append('')
    parts.append('== 数据源健康状态 ==')
    parts.append(json.dumps(health, ensure_ascii=False))
    return '\n'.join(parts)


def fan_current(hw):
    cs = (hw.get('controls') or [])
    return cs[0].get('v') if cs else None


# ---------------------------------------------------------------------------
# 系统指标 / 遥测
# ---------------------------------------------------------------------------
METRICS_PS = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
$cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
if ($null -eq $cpu) { $cpu = 0 }
$os = Get-CimInstance Win32_OperatingSystem
$totalMB = [math]::Round($os.TotalVisibleMemorySize / 1024, 0)
$freeMB = [math]::Round($os.FreePhysicalMemory / 1024, 0)
$memPct = [math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) / $os.TotalVisibleMemorySize * 100, 1)
$gpu = 0
try {
  $samples = Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop | Select-Object -ExpandProperty CounterSamples | Where-Object { $_.InstanceName -like '*engtype_3d*' }
  if ($samples) { $gpu = [math]::Round(($samples | Measure-Object CookedValue -Sum).Sum, 1) }
} catch { $gpu = 0 }
$top = @(Get-Process | Sort-Object WS -Descending | Select-Object -First 5 | ForEach-Object {
  [pscustomobject]@{ name = $_.ProcessName; mem = [math]::Round($_.WS / 1MB, 0) }
})
$uptime = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalSeconds, 0)
@{
  cpu = [double]$cpu; gpu = [double]$gpu; mem = [double]$memPct
  memTotalMB = [double]$totalMB; memFreeMB = [double]$freeMB
  processCount = (Get-Process).Count; uptimeSec = [double]$uptime
  top = $top; time = (Get-Date -Format 'HH:mm:ss')
} | ConvertTo-Json -Compress -Depth 5
'''

TELEMETRY_PS = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
$net = @(Get-Counter '\Network Interface(*)\Bytes Received/sec','\Network Interface(*)\Bytes Sent/sec' -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty CounterSamples | Where-Object { $_.Path -notlike '*_Total*' } |
  Group-Object { ($_.Path -split '\\')[3] } | ForEach-Object {
    $sum = ($_.Group | Measure-Object CookedValue -Sum).Sum
    [pscustomobject]@{ name = $_.Name; bytes = [double]$sum }
  })
$rx = ($net | Where-Object { $_.name -like '*Received*' } | Measure-Object bytes -Sum).Sum
$tx = ($net | Where-Object { $_.name -like '*Sent*' } | Measure-Object bytes -Sum).Sum
$disk = @(Get-Counter '\PhysicalDisk(*)\Disk Read Bytes/sec','\PhysicalDisk(*)\Disk Write Bytes/sec' -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty CounterSamples | Where-Object { $_.Path -notlike '*_Total*' } |
  Group-Object { ($_.Path -split '\\')[3] } | ForEach-Object {
    $sum = ($_.Group | Measure-Object CookedValue -Sum).Sum
    [pscustomobject]@{ name = $_.Name; bytes = [double]$sum }
  })
$dr = ($disk | Where-Object { $_.name -like '*Read*' } | Measure-Object bytes -Sum).Sum
$dw = ($disk | Where-Object { $_.name -like '*Write*' } | Measure-Object bytes -Sum).Sum
$phys = @(Get-PhysicalDisk -ErrorAction SilentlyContinue | ForEach-Object {
  [pscustomobject]@{ name = $_.FriendlyName; media = "$($_.MediaType)"; health = "$($_.HealthStatus)"; sizeGB = [math]::Round($_.Size/1GB,0) }
})
@{ rxBps = [double]$rx; txBps = [double]$tx; diskReadBps = [double]$dr; diskWriteBps = [double]$dw
   disks = $phys; time = (Get-Date -Format 'HH:mm:ss') } | ConvertTo-Json -Compress -Depth 5
'''


def sample_metrics():
    try:
        d = ps_run(METRICS_PS, 20)
        d['ok'] = True
        d['ts'] = int(time.time())
        return d
    except Exception as e:
        return {'ok': False, 'error': str(e), 'ts': int(time.time())}


def sample_telemetry():
    try:
        d = ps_run(TELEMETRY_PS, 20)
        d['ok'] = True
        d['ts'] = int(time.time())
        write_json(F_TELEMETRY, d)
        return d
    except Exception as e:
        return {'ok': False, 'error': str(e), 'ts': int(time.time())}


# ---------------------------------------------------------------------------
# ARGB 灯效（直接调用本机 rgb.py，子进程隔离 HID 设备占用）
# ---------------------------------------------------------------------------
# 灯效库分类：灵感来自 OpenRGB 通用模式 + WS2812FX/FastLED 开源效果集。
# 每个预设都只用 JIGUANG ARGB V2 固件真实存在的 mode 编号（见 RGB_MODES），
# 由不同的配色 / 速度 / 亮度 / 方向组合出更多观感，绝不伪造硬件不支持的效果。
RGB_PRESET_CATS = [
    ('classic', '经典基础'), ('motion', '动感追逐'),
    ('mood', '氛围主题'), ('festival', '节日限定'),
]

RGB_PRESETS = [
    # --- 原有 8 个：顺序与参数保持不变，兼容已保存的 rgbPreset 索引 ---
    {'name': '霓虹赛博', 'desc': '多彩波浪 · 紫粉青', 'mode': 27, 'cat': 'mood',
     'colors': ['#b16cff', '#ff3ba7', '#21d4fd'], 'speed': 90, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '烈焰心跳', 'desc': '呼吸 · 红橙金', 'mode': 18, 'cat': 'classic',
     'colors': ['#ff2d2d', '#ff8a3d', '#ffb020'], 'speed': 70, 'brightness': 220, 'leds': 30, 'dir': 0},
    {'name': '极光森林', 'desc': '彩虹 · 绿青蓝', 'mode': 26, 'cat': 'classic',
     'colors': ['#35e08a', '#21d4fd', '#4b6cff'], 'speed': 60, 'brightness': 240, 'leds': 30, 'dir': 0},
    {'name': '深海脉冲', 'desc': '循环呼吸 · 深蓝', 'mode': 33, 'cat': 'mood',
     'colors': ['#0a6cff', '#00e5ff', '#b3f0ff'], 'speed': 50, 'brightness': 200, 'leds': 30, 'dir': 0},
    {'name': '星河坠落', 'desc': '流星 · 紫蓝白', 'mode': 31, 'cat': 'motion',
     'colors': ['#8a5cff', '#21d4fd', '#ffffff'], 'speed': 80, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '黄金圣殿', 'desc': '静态 · 暖金', 'mode': 17, 'cat': 'classic',
     'colors': ['#ffb020', '#ffd166', '#fff3c4'], 'speed': 60, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '沙漏流光', 'desc': '沙漏 · 青紫粉', 'mode': 37, 'cat': 'motion',
     'colors': ['#21d4fd', '#b16cff', '#ff3ba7'], 'speed': 55, 'brightness': 230, 'leds': 30, 'dir': 0},
    {'name': '烈火战车', 'desc': '流水 · 红橙交替', 'mode': 25, 'cat': 'motion',
     'colors': ['#ff2d2d', '#ff6a00', '#ffb020'], 'speed': 110, 'brightness': 255, 'leds': 30, 'dir': 0},

    # --- 新增：OpenRGB 通用模式（Static / Breathing / Flashing / Spectrum Cycle / Wave...）---
    {'name': '冰晶静白', 'desc': '静态 · 冷白（OpenRGB Static）', 'mode': 17, 'cat': 'classic',
     'colors': ['#eaf6ff', '#bfe3ff', '#ffffff'], 'speed': 60, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '绿野呼吸', 'desc': '呼吸 · 青绿（Breathing）', 'mode': 18, 'cat': 'classic',
     'colors': ['#1fe08a', '#8affc1', '#e6fff2'], 'speed': 45, 'brightness': 210, 'leds': 30, 'dir': 0},
    {'name': '光谱漫游', 'desc': '多彩循环 · 全色（Spectrum Cycle）', 'mode': 28, 'cat': 'classic',
     'colors': ['#ff3b30', '#ffd166', '#35e08a', '#21d4fd', '#b16cff'], 'speed': 65, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '警觉频闪', 'desc': '随机闪烁 · 红白（Flashing）', 'mode': 21, 'cat': 'classic',
     'colors': ['#ff2d2d', '#ffffff', '#ff6a00'], 'speed': 130, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '弹簧回弹', 'desc': '弹簧 · 青蓝（Spring）', 'mode': 22, 'cat': 'classic',
     'colors': ['#21d4fd', '#4b6cff', '#b3f0ff'], 'speed': 95, 'brightness': 235, 'leds': 30, 'dir': 1},
    {'name': '循环跑动', 'desc': '循环跑动 · 紫粉（Chase）', 'mode': 20, 'cat': 'classic',
     'colors': ['#b16cff', '#ff3ba7', '#ffd166'], 'speed': 105, 'brightness': 245, 'leds': 30, 'dir': 0},
    {'name': '海潮波浪', 'desc': '波浪 · 蓝青（Wave）', 'mode': 23, 'cat': 'classic',
     'colors': ['#0a6cff', '#21d4fd', '#8affc1'], 'speed': 55, 'brightness': 225, 'leds': 30, 'dir': 0},

    # --- 新增：WS2812FX / FastLED 经典追逐效果（映射到固件追逐类模式）---
    {'name': '星轨旋转', 'desc': '旋转星芒 · 紫蓝白', 'mode': 30, 'cat': 'motion',
     'colors': ['#8a5cff', '#21d4fd', '#ffffff'], 'speed': 100, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '夜雨落檐', 'desc': '落雨 · 蓝白（Rain）', 'mode': 34, 'cat': 'motion',
     'colors': ['#21d4fd', '#b3f0ff', '#4b6cff'], 'speed': 85, 'brightness': 220, 'leds': 30, 'dir': 1},
    {'name': '多彩流水', 'desc': '多彩流水 1 · 青紫粉', 'mode': 36, 'cat': 'motion',
     'colors': ['#21d4fd', '#b16cff', '#ff3ba7'], 'speed': 90, 'brightness': 250, 'leds': 30, 'dir': 0},
    {'name': '霓虹跑马', 'desc': '循环跑动 · 粉青（Theater Chase）', 'mode': 20, 'cat': 'motion',
     'colors': ['#ff3ba7', '#21d4fd', '#ffffff'], 'speed': 120, 'brightness': 255, 'leds': 30, 'dir': 1},
    {'name': '极速彗星', 'desc': '流星 · 白蓝（Comet）', 'mode': 31, 'cat': 'motion',
     'colors': ['#ffffff', '#21d4fd', '#0a6cff'], 'speed': 140, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '双色追逐', 'desc': '多彩流水 2 · 红蓝（Bicolor Chase）', 'mode': 35, 'cat': 'motion',
     'colors': ['#ff2d2d', '#0a6cff', '#ffffff'], 'speed': 110, 'brightness': 245, 'leds': 30, 'dir': 0},
    {'name': '日出东方', 'desc': '日出 · 橙金红', 'mode': 29, 'cat': 'motion',
     'colors': ['#ff2d2d', '#ff8a3d', '#ffd166'], 'speed': 45, 'brightness': 235, 'leds': 30, 'dir': 0},

    # --- 新增：氛围主题 ---
    {'name': '熔岩之心', 'desc': '呼吸 · 暗红熔金', 'mode': 18, 'cat': 'mood',
     'colors': ['#8c1208', '#ff3b1f', '#ffb020'], 'speed': 40, 'brightness': 215, 'leds': 30, 'dir': 0},
    {'name': '极夜寒霜', 'desc': '静态 · 冰蓝紫', 'mode': 17, 'cat': 'mood',
     'colors': ['#2b4bff', '#21d4fd', '#b16cff'], 'speed': 60, 'brightness': 190, 'leds': 30, 'dir': 0},
    {'name': '樱花微雨', 'desc': '落雨 · 粉白', 'mode': 34, 'cat': 'mood',
     'colors': ['#ff8fb1', '#ffd6e6', '#ffffff'], 'speed': 50, 'brightness': 205, 'leds': 30, 'dir': 1},
    {'name': '紫电风暴', 'desc': '随机闪烁 · 紫白（Sparkle）', 'mode': 21, 'cat': 'mood',
     'colors': ['#8a5cff', '#e0c8ff', '#ffffff'], 'speed': 145, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '深海静谧', 'desc': '循环呼吸 · 墨蓝', 'mode': 33, 'cat': 'mood',
     'colors': ['#041a4a', '#0a6cff', '#21d4fd'], 'speed': 35, 'brightness': 170, 'leds': 30, 'dir': 0},
    {'name': '翡翠森林', 'desc': '彩虹 · 绿金（Aurora）', 'mode': 26, 'cat': 'mood',
     'colors': ['#0d8f5b', '#35e08a', '#ffd166'], 'speed': 50, 'brightness': 230, 'leds': 30, 'dir': 0},
    {'name': '午夜霓虹', 'desc': '多彩波浪 · 洋红蓝', 'mode': 27, 'cat': 'mood',
     'colors': ['#ff2d95', '#7a2bff', '#21d4fd'], 'speed': 75, 'brightness': 250, 'leds': 30, 'dir': 1},

    # --- 新增：节日限定 ---
    {'name': '圣诞夜', 'desc': '流水 · 红绿金（Christmas）', 'mode': 25, 'cat': 'festival',
     'colors': ['#e8202a', '#1faa52', '#ffd166'], 'speed': 80, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '万圣狂欢', 'desc': '呼吸 · 橙紫（Halloween）', 'mode': 18, 'cat': 'festival',
     'colors': ['#ff7518', '#8a2be2', '#1a0a2e'], 'speed': 65, 'brightness': 235, 'leds': 30, 'dir': 0},
    {'name': '新春贺岁', 'desc': '多彩循环 · 中国红金', 'mode': 28, 'cat': 'festival',
     'colors': ['#e60012', '#ff3b30', '#ffd166'], 'speed': 70, 'brightness': 255, 'leds': 30, 'dir': 0},
    {'name': '电竞主场', 'desc': '静态 · 竞速红（Game Day）', 'mode': 17, 'cat': 'festival',
     'colors': ['#ff2d2d', '#ff3b30', '#8c1208'], 'speed': 60, 'brightness': 255, 'leds': 30, 'dir': 0},
]



def rgb_call(req, timeout=15):
    cmd = worker_cmd(F_RGB_PY) + [json.dumps(req, ensure_ascii=False)]
    if not FROZEN:
        try:
            p = subprocess.run(
                cmd, capture_output=True, timeout=timeout, cwd=ROOT,
                creationflags=CREATE_NO_WINDOW)
            out = p.stdout.decode('utf-8', 'replace')
            a, b = out.find('{'), out.rfind('}')
            if a < 0 or b <= a:
                return {'ok': False, 'error': '灯效控制器无有效返回: ' + out[:120]}
            return json.loads(out[a:b + 1])
        except Exception as e:
            return {'ok': False, 'error': str(e)}
    # 安装版是 GUI 子系统程序，stdout 管道不一定可用：让 worker 写临时文件回传
    out = os.path.join(DATA_ROOT, '_rgb_out_%s_%s.json' %
                       (os.getpid(), time.time_ns()))
    try:
        p = subprocess.run(
            cmd, capture_output=True, timeout=timeout, cwd=DATA_ROOT,
            env=worker_env({'WB_WORKER_OUT': out}),
            creationflags=CREATE_NO_WINDOW)
        if os.path.isfile(out):
            with open(out, 'r', encoding='utf-8') as f:
                return json.loads(f.read())
        s = (p.stdout or b'').decode('utf-8', 'replace')
        a, b = s.find('{'), s.rfind('}')
        if a >= 0 and b > a:
            return json.loads(s[a:b + 1])
        return {'ok': False, 'error': '灯效控制器无有效返回: ' + s[:120]}
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    finally:
        try:
            os.remove(out)
        except Exception:
            pass


def rgb_status():
    return rgb_call({'action': 'status'})


def apply_rgb(cfg):
    return rgb_call(cfg)


# ---------------------------------------------------------------------------
# 守护进程：动态特效 / 外设统计
# ---------------------------------------------------------------------------
class Daemons:
    """管理 live_rgb.py 与 peripherals.py。已运行的实例直接复用，退出只清理自己启动的。"""

    def __init__(self):
        self._procs = {}

    @staticmethod
    def _fresh(path, ttl):
        try:
            s = read_json(path, {}) or {}
            return (time.time() - float(s.get('ts') or 0)) <= ttl
        except Exception:
            return False

    def _start(self, key, script):
        old = self._procs.get(key)
        if old is not None and old.poll() is None:
            return True
        try:
            p = subprocess.Popen(
                worker_cmd(script), cwd=DATA_ROOT, env=worker_env(),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            self._procs[key] = p
            log('%s 守护进程已启动 pid=%s' % (key, p.pid))
            return True
        except Exception as e:
            log('%s 守护进程启动失败: %r' % (key, e))
            return False

    # --- 动态特效 ---
    def live_running(self):
        return self._fresh(F_LIVE_STATUS, 8)

    def live_status(self):
        s = read_json(F_LIVE_STATUS, {}) or {}
        s['running'] = self.live_running()
        s.setdefault('mode', 'off')
        return s

    def live_command(self, cmd):
        mode = cmd.get('mode', 'off')
        write_json(F_LIVE_CMD, cmd)
        if not self.live_running():
            # off 也要拉起守护，让它把排针从 Direct Mode 恢复为静态硬件灯效
            self._start('live', F_LIVE_PY)
        # 等待守护确认（状态文件追上命令），最多 3 秒，避免 UI 状态滞后
        deadline = time.time() + 3.0
        while time.time() < deadline:
            s = read_json(F_LIVE_STATUS, {}) or {}
            if s.get('mode') == mode:
                break
            time.sleep(0.15)
        return self.live_status()

    # --- 外设 ---
    def periph_running(self):
        return self._fresh(F_PERIPH_STATE, 8)

    def periph_status(self):
        s = read_json(F_PERIPH_STATE, {}) or {}
        s['running'] = self.periph_running()
        cfg = read_json(F_PERIPH_CONFIG, {}) or {}
        s['enabled'] = cfg.get('enabled', True) is not False
        return s

    def periph_command(self, cmd):
        if isinstance(cmd.get('enabled'), bool):
            write_json(F_PERIPH_CONFIG, {'enabled': cmd['enabled']})
        action = cmd.get('action')
        if action in ('reset', 'clear'):
            write_json(F_PERIPH_CMD, {'action': action})
        if not self.periph_running():
            self._start('periph', F_PERIPH_PY)
        return self.periph_status()

    def stop(self):
        for key, p in list(self._procs.items()):
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=2)
                    except Exception:
                        p.kill()
                log('%s 守护进程已停止' % key)
            except Exception as e:
                log('%s 守护进程停止异常: %r' % (key, e))
        self._procs.clear()


# ---------------------------------------------------------------------------
# 智能风扇
# ---------------------------------------------------------------------------
CURVES = {
    'silent': {'name': '静音', 'points': [[30, 20], [45, 25], [55, 35], [65, 50], [75, 70], [85, 100]]},
    'balanced': {'name': '均衡', 'points': [[30, 25], [45, 35], [55, 50], [65, 65], [75, 80], [85, 100]]},
    'performance': {'name': '性能', 'points': [[30, 40], [45, 50], [55, 65], [65, 80], [75, 95], [85, 100]]},
}
AUTOFAN_DEFAULT = {
    'enabled': False, 'curve': 'balanced', 'source': 'cpu_package',
    'intervalMs': 3000, 'custom': [[35, 20], [50, 35], [65, 60], [80, 100]], 'last': None,
}
SOURCES = {'cpu_package': 'CPU 封装温度', 'cpu_max': 'CPU 最高核心温度',
           'mobo': '主板温度', 'gpu': '显卡温度', 'max': '三者取最高'}


class AutoFan:
    def __init__(self):
        self.cfg = self._load()

    def _load(self):
        c = AUTOFAN_DEFAULT.copy()
        s = read_json(F_AUTOFAN, {}) or {}
        c['enabled'] = bool(s.get('enabled', False))
        c['curve'] = s.get('curve') if s.get('curve') in CURVES or s.get('curve') == 'custom' else 'balanced'
        c['source'] = s.get('source') if s.get('source') in SOURCES else 'cpu_package'
        c['intervalMs'] = max(2000, min(30000, clamp(s.get('intervalMs'), 2000, 30000, 3000)))
        c['custom'] = s.get('custom') or AUTOFAN_DEFAULT['custom']
        c['last'] = s.get('last')
        return c

    def save(self):
        write_json(F_AUTOFAN, self.cfg)
        return self.cfg

    def update(self, patch):
        for k in ('enabled', 'curve', 'source', 'intervalMs', 'custom'):
            if k in patch:
                self.cfg[k] = patch[k]
        self.cfg['intervalMs'] = max(2000, min(30000,
                                               clamp(self.cfg['intervalMs'], 2000, 30000, 3000)))
        return self.save()

    def points(self):
        if self.cfg['curve'] == 'custom':
            return sorted([list(p) for p in self.cfg['custom']], key=lambda x: x[0])
        return CURVES[self.cfg['curve']]['points']

    def temp_of(self, hw):
        src = self.cfg['source']
        gpu = (hw.get('gpu') or {}).get('temp')
        vals = {'cpu_package': hw.get('cpu_package'), 'cpu_max': hw.get('cpu_max'),
                'mobo': hw.get('mobo'), 'gpu': gpu}
        if src == 'max':
            nums = [v for v in vals.values() if isinstance(v, (int, float))]
            return max(nums) if nums else None
        v = vals.get(src)
        return v if isinstance(v, (int, float)) else None

    @staticmethod
    def target(temp, points):
        p = sorted(points, key=lambda x: x[0])
        if not p:
            return 60
        if temp <= p[0][0]:
            return p[0][1]
        for i in range(1, len(p)):
            if temp <= p[i][0]:
                t0, v0 = p[i - 1]
                t1, v1 = p[i]
                if t1 == t0:
                    return v1
                return v0 + (v1 - v0) * (temp - t0) / (t1 - t0)
        return p[-1][1]

    def tick(self):
        """一次闭环：读温度 → 算目标 → 按回差写风扇。返回描述字典。"""
        if not self.cfg['enabled']:
            return {'ok': True, 'skipped': '未启用', 'temp': None, 'current': None, 'target': None}
        hw = read_hwmon()
        if not hw.get('fresh'):
            return {'ok': False, 'error': '硬件数据过期（%ss），暂停调速' % hw.get('ageSec'),
                    'temp': None, 'current': None, 'target': None}
        temp = self.temp_of(hw)
        if temp is None:
            return {'ok': False, 'error': '所选温度源无数据', 'temp': None,
                    'current': None, 'target': None}
        want = int(round(self.target(temp, self.points())))
        last = self.cfg.get('last') or {}
        cur = last.get('v')
        last_temp = last.get('temp')
        now = fan_current(hw)
        real_cur = cur if isinstance(cur, (int, float)) else (now if now is not None else 60)
        # 升温立即响应；降温需低 3℃ 且单次最多降 20%
        if want <= real_cur:
            if isinstance(last_temp, (int, float)) and (last_temp - temp) < 3 and last_temp >= temp:
                return {'ok': True, 'skipped': '降温回差保护', 'temp': temp,
                        'current': real_cur, 'target': want}
            want = max(want, int(real_cur * 0.8))
        if abs(want - real_cur) <= 2:
            return {'ok': True, 'skipped': '差值 ≤2%，无需写入', 'temp': temp,
                    'current': real_cur, 'target': want}
        ok, info = set_fan('set', -1, want)
        if not ok:
            return {'ok': False, 'error': info.get('error', '写入失败'), 'temp': temp,
                    'current': real_cur, 'target': want}
        self.cfg['last'] = {'v': want, 'temp': temp, 'ts': int(time.time())}
        self.save()
        return {'ok': True, 'temp': temp, 'current': real_cur, 'target': want, 'written': want}


# ---------------------------------------------------------------------------
# 历史 / 警报
# ---------------------------------------------------------------------------
class History:
    """温度历史与超温警报。config 字段名与 Web 版 /api/history/config 保持一致。"""
    MAX = 240
    DEFAULT_CONFIG = {
        'enabled': True, 'source': 'cpu_package', 'threshold': 80,
        'durationSec': 10, 'autoFan': False,
        'tempWarn': 80, 'tempCrit': 90,   # 兼容纯客户端指标卡的告警配色
    }
    SOURCE_NAMES = {'cpu_package': '处理器封装', 'cpu_max': '处理器最高核心',
                    'mobo': '主板', 'gpu': '显卡', 'max': '三者取最高'}

    def __init__(self):
        d = read_json(F_HISTORY, {}) or {}
        self.points = d.get('points') or []
        self.alerts = d.get('alerts') or []
        self.config = dict(self.DEFAULT_CONFIG)
        self.config.update(d.get('config') or {})
        self._over_since = None

    def _save(self):
        write_json(F_HISTORY, {'points': self.points[-self.MAX:],
                               'alerts': self.alerts[-50:], 'config': self.config})

    def set_config(self, patch):
        self.config.update(patch or {})
        thr = int(self.config.get('threshold', 80))
        self.config['tempWarn'] = thr
        self.config['tempCrit'] = min(120, thr + 10)
        self._save()
        return self.config

    def temp_of(self, hw):
        gpu = (hw.get('gpu') or {})
        vals = {'cpu_package': hw.get('cpu_package'), 'cpu_max': hw.get('cpu_max'),
                'mobo': hw.get('mobo'), 'gpu': gpu.get('temp')}
        src = self.config.get('source', 'cpu_package')
        if src == 'max':
            nums = [v for v in vals.values() if isinstance(v, (int, float))]
            return max(nums) if nums else None
        return vals.get(src, hw.get('cpu_package'))

    def range_points(self, minutes=60):
        cutoff = time.time() - max(1, int(minutes)) * 60
        return [p for p in self.points if float(p.get('ts') or 0) >= cutoff]

    def push(self, hw, metrics=None):
        gpu = (hw.get('gpu') or {})
        self.points.append({
            'ts': int(time.time()), 't': int(time.time() * 1000),
            'cpu': hw.get('cpu_package'), 'gpu': gpu.get('temp'),
            'mobo': hw.get('mobo'), 'fan': fan_current(hw),
            'cpuUtil': (metrics or {}).get('cpu'), 'gpuUtil': (metrics or {}).get('gpu'),
        })
        self.points = self.points[-self.MAX:]

        temp = self.temp_of(hw)
        thr = float(self.config.get('threshold', 80))
        if not self.config.get('enabled', True) or not isinstance(temp, (int, float)) or temp < thr:
            self._over_since = None
        else:
            now = time.time()
            if self._over_since is None:
                self._over_since = now
            duration = float(self.config.get('durationSec', 10))
            if now - self._over_since >= duration:
                last = self.alerts[-1] if self.alerts else {}
                if now - float(last.get('ts') or 0) > 120:
                    full = bool(self.config.get('autoFan'))
                    if full:
                        set_fan('set', -1, 100)
                    src = self.config.get('source', 'cpu_package')
                    self.alerts.append({
                        'ts': int(now), 't': int(now * 1000),
                        'at': time.strftime('%m-%d %H:%M:%S'),
                        'level': 'danger' if temp >= thr + 10 else 'warn',
                        'source': self.SOURCE_NAMES.get(src, src), 'temp': temp,
                        'autoFan': full,
                        'text': '%s %s℃ 超过 %s℃ 阈值并持续 %s 秒%s' % (
                            self.SOURCE_NAMES.get(src, src), temp, int(thr), int(duration),
                            ' · 风扇已全速' if full else ''),
                    })
                    self.alerts = self.alerts[-50:]
                    log('超温警报：%s' % self.alerts[-1]['text'])
                self._over_since = None
        self._save()

    def clear(self):
        self.points, self.alerts = [], []
        self._over_since = None
        self._save()


# ---------------------------------------------------------------------------
# 场景
# ---------------------------------------------------------------------------
BUILTIN_SCENES = [
    {'id': 'game', 'name': '游戏', 'icon': 'G', 'desc': '性能优先 · 强散热 · 霓虹赛博',
     'power': '卓越性能',
     'autoFan': {'enabled': True, 'source': 'cpu_package', 'curve': 'performance', 'intervalMs': 3000},
     'rgb': {'mode': 27, 'colors': ['#b16cff', '#ff3ba7', '#21d4fd'], 'speed': 90,
             'brightness': 255, 'leds': 30, 'direction': 0}},
    {'id': 'work', 'name': '办公', 'icon': 'W', 'desc': '均衡调度 · 均衡散热 · 极光森林',
     'power': '平衡',
     'autoFan': {'enabled': True, 'source': 'cpu_package', 'curve': 'balanced', 'intervalMs': 5000},
     'rgb': {'mode': 26, 'colors': ['#35e08a', '#21d4fd', '#4b6cff'], 'speed': 50,
             'brightness': 180, 'leds': 30, 'direction': 0}},
    {'id': 'quiet', 'name': '静音', 'icon': 'Q', 'desc': '省电优先 · 静音曲线 · 深海脉冲',
     'power': '节能',
     'autoFan': {'enabled': True, 'source': 'cpu_package', 'curve': 'silent', 'intervalMs': 5000},
     'rgb': {'mode': 33, 'colors': ['#0a6cff', '#00e5ff', '#b3f0ff'], 'speed': 35,
             'brightness': 110, 'leds': 30, 'direction': 0}},
    {'id': 'sleep', 'name': '睡眠', 'icon': 'S', 'desc': '保持电源 · 风扇低速 · 关闭灯效',
     'power': None,
     'autoFan': {'enabled': True, 'source': 'cpu_package', 'curve': 'silent', 'intervalMs': 5000},
     'rgb': {'mode': 16, 'colors': ['#000000'], 'speed': 0, 'brightness': 0,
             'leds': 30, 'direction': 0}},
]


class Scenes:
    def __init__(self, autofan, daemons):
        self.autofan = autofan
        self.daemons = daemons
        builtin_ids = {s['id'] for s in BUILTIN_SCENES}
        builtin = [dict(s, builtin=True) for s in BUILTIN_SCENES]
        saved = read_json(F_SCENES, None)
        customs = [dict(s, builtin=False) for s in (saved if isinstance(saved, list) else [])
                   if isinstance(s, dict) and s.get('id') and s.get('id') not in builtin_ids]
        self.scenes = builtin + customs
        self.active = (read_json(F_ACTIVE, {}) or {}).get('id')

    def _persist(self):
        # 与 Web 版 scenes.json 格式一致：完整列表，不写入 builtin 标记
        write_json(F_SCENES, [{k: v for k, v in s.items() if k != 'builtin'}
                              for s in self.scenes])

    def custom(self):
        return [s for s in self.scenes if not s.get('builtin')]

    def save_custom(self, scene):
        name = str(scene.get('name') or '').strip()
        if not name:
            return {'ok': False, 'error': '请填写场景名称'}
        sid = scene.get('id')
        existing = next((s for s in self.scenes
                         if s.get('id') == sid and not s.get('builtin')), None)
        if existing:
            existing.update(scene)
            existing['name'] = name
            existing['builtin'] = False
        else:
            sid = 'custom-%d' % int(time.time() * 1000)
            self.scenes.append(dict(scene, id=sid, name=name, builtin=False))
        self._persist()
        return {'ok': True, 'id': sid, 'scenes': self.scenes}

    def delete_custom(self, sid):
        s = next((x for x in self.scenes if x.get('id') == sid), None)
        if not s:
            return {'ok': False, 'error': '场景不存在'}
        if s.get('builtin'):
            return {'ok': False, 'error': '内置场景不能删除'}
        self.scenes = [x for x in self.scenes if x.get('id') != sid]
        self._persist()
        if self.active == sid:
            self.clear_active()
        return {'ok': True, 'scenes': self.scenes}

    def apply(self, sid):
        scene = next((s for s in self.scenes if s.get('id') == sid), None)
        if not scene:
            return {'ok': False, 'error': '场景不存在'}, None
        steps = []
        power = scene.get('power')
        if power:
            ok, msg = set_power(power)
            steps.append('电源 → %s：%s' % (power, '成功' if ok else msg))
        af = scene.get('autoFan')
        if af:
            self.autofan.update(af)
            steps.append('智能风扇 → %s' % CURVES.get(af.get('curve'), {}).get('name', af.get('curve')))
        rgb = scene.get('rgb')
        if rgb:
            cfg = dict(rgb)
            cfg['zones'] = 'all'
            r = apply_rgb(cfg)
            steps.append('灯效：%s' % ('已写入' if r.get('ok') else r.get('error')))
        self.active = sid
        write_json(F_ACTIVE, {'id': sid, 'ts': int(time.time() * 1000)})
        return {'ok': True, 'steps': steps}, scene

    def clear_active(self):
        self.active = None
        write_json(F_ACTIVE, {'id': None, 'ts': int(time.time() * 1000)})


# ---------------------------------------------------------------------------
# 电源计划 / 开机自启
# ---------------------------------------------------------------------------
# 电源方案：名称 -> Windows 内置固定 GUID。这些 GUID 在所有 Windows 机器上一致，
# 绝不随硬件快照变化，作为换电脑后 GUID 失效时的兜底。
# 「卓越性能」比较特殊：它是隐藏方案，默认 GUID e9a42b02... 只是模板，需用
# powercfg -duplicatescheme 在本机生成实际方案（GUID 随机），故单独处理。
POWER_BUILTIN_GUID = {
    '节能': 'a1841308-3541-4fab-bc81-f71556f20b4a',
    '平衡': '381b4222-f694-41f0-9685-ff5bb260df2e',
    '高性能': '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c',
}
ULTIMATE_TEMPLATE_GUID = 'e9a42b02-d5df-448d-aa00-03f14749eb61'
_PWR_CACHE = {'ts': 0.0, 'schemes': None}


def _decode_powercfg(raw):
    """powercfg 中文输出是 GBK/OEM，GUID 是 ASCII，先 utf-8 再兜底 gbk。"""
    out = (raw or b'').decode('utf-8', 'replace')
    if '\ufffd' in out:
        out = (raw or b'').decode('gbk', 'replace')
    return out


def _query_power_schemes():
    """实时解析本机 powercfg /l，返回 [{name, guid, builtin}]，失败返回 None。"""
    try:
        p = subprocess.run(['powercfg', '/l'], capture_output=True,
                           timeout=10, creationflags=CREATE_NO_WINDOW)
        out = _decode_powercfg(p.stdout)
        schemes = []
        for line in out.splitlines():
            m = re.search(r'GUID:\s*([0-9a-fA-F\-]{36})\s*\(([^)]*)\)', line)
            if not m:
                continue
            guid = m.group(1).strip().lower()
            name = m.group(2).strip()
            builtin = next((k for k, v in POWER_BUILTIN_GUID.items()
                            if v.lower() == guid), None)
            if guid == ULTIMATE_TEMPLATE_GUID:
                builtin = '卓越性能'
            schemes.append({'name': name or builtin or guid[:8],
                            'guid': guid, 'builtin': builtin})
        return schemes or None
    except Exception:
        return None


def power_schemes():
    """列出本机电源计划：优先实时 powercfg /l，快照仅作名称/顺序兜底。

    换电脑后硬件快照里的 GUID 会失效，不能再用快照 GUID 下发切换指令。
    这里只借用快照的「名称列表」保证界面项齐全，GUID 一律以本机实时为准。
    """
    now = time.time()
    live = None
    if _PWR_CACHE['schemes'] is not None and now - _PWR_CACHE['ts'] < 5:
        live = _PWR_CACHE['schemes']
    else:
        live = _query_power_schemes()
        if live:
            _PWR_CACHE['schemes'] = live
            _PWR_CACHE['ts'] = now
    snap = ((read_json(F_HARDWARE, {}) or {}).get('power') or {}).get('schemes') or []
    # 以快照顺序为骨架；本机有同名方案就用实时 GUID 覆盖，没有则补进来
    ordered = []
    used = set()
    for s in snap:
        nm = str(s.get('name') or '').strip()
        if not nm or nm in used:
            continue
        used.add(nm)
        hit = next((x for x in (live or []) if x['name'] == nm or x.get('builtin') == nm), None)
        if hit:
            ordered.append(dict(hit))
        else:
            # 本机查不到该方案（例如新机未启用卓越性能），用内置 GUID 兜底
            guid = POWER_BUILTIN_GUID.get(nm) or ULTIMATE_TEMPLATE_GUID
            ordered.append({'name': nm, 'guid': guid, 'builtin': nm})
    for x in (live or []):
        if x['name'] not in used:
            used.add(x['name'])
            ordered.append(dict(x))
    return ordered or snap


def _ensure_ultimate():
    """确保本机存在「卓越性能」方案，返回 (guid, error)。

    该方案默认隐藏，需 duplicatescheme 生成本机 GUID；若已存在则复用。
    """
    live = _query_power_schemes() or []
    for x in live:
        if x.get('builtin') == '卓越性能' or '卓越' in x['name'] or 'ultimate' in x['name'].lower():
            return x['guid'], None
    try:
        p = subprocess.run(['powercfg', '-duplicatescheme', ULTIMATE_TEMPLATE_GUID],
                           capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW)
        out = _decode_powercfg(p.stdout)
        m = re.search(r'GUID:\s*([0-9a-fA-F\-]{36})', out)
        if p.returncode == 0 and m:
            _PWR_CACHE['ts'] = 0.0
            return m.group(1).strip().lower(), None
        err = (_decode_powercfg(p.stderr) or out).strip()[:120]
        return None, err or ('powercfg 返回 %d' % p.returncode)
    except Exception as e:
        return None, str(e)


def set_power(name_or_guid):
    """切换电源计划：GUID 一律取本机实时值，名称用内置 GUID 兜底。"""
    target = str(name_or_guid or '').strip()
    if not target:
        return False, '未指定电源计划'
    schemes = power_schemes()
    matched = None
    for s in schemes:
        if (target == s.get('name') or target == s.get('builtin') or
                target.lower() == str(s.get('guid') or '').lower()):
            matched = s
            break
    guid = (matched or {}).get('guid')
    is_ultimate = (target == '卓越性能' or (matched or {}).get('builtin') == '卓越性能' or
                   (matched or {}).get('guid') == ULTIMATE_TEMPLATE_GUID)
    if is_ultimate:
        guid, err = _ensure_ultimate()
        if err:
            return False, '启用卓越性能失败：%s' % err
    if not guid:
        guid = POWER_BUILTIN_GUID.get(target)
    if not guid:
        return False, '未找到电源计划'
    try:
        p = subprocess.run(['powercfg', '/s', guid], capture_output=True,
                           timeout=10, creationflags=CREATE_NO_WINDOW)
        if p.returncode == 0:
            return True, '成功'
        err = (_decode_powercfg(p.stderr) or _decode_powercfg(p.stdout)).strip()[:120]
        return False, err or ('powercfg 返回 %d' % p.returncode)
    except Exception as e:
        return False, str(e)


def active_power():
    try:
        p = subprocess.run(['powercfg', '/getactivescheme'], capture_output=True,
                           timeout=8, creationflags=CREATE_NO_WINDOW)
        out = _decode_powercfg(p.stdout)
        for s in power_schemes():
            if s.get('guid', '').lower() in out.lower():
                return s.get('name')
        m = re.search(r'\(([^)]*)\)', out)
        return m.group(1) if m else out.strip()[:80]
    except Exception:
        return '未知'


def psq(s):
    return "'" + str(s).replace("'", "''") + "'"


def autostart_paths():
    startup = os.path.join(os.environ.get('APPDATA', ''), 'Microsoft', 'Windows',
                           'Start Menu', 'Programs', 'Startup')
    link = os.path.join(startup, '本机控制台.lnk')
    if FROZEN:
        # 安装版直接指向 exe，不再依赖 wscript / vbs / 本机 Python
        return startup, link, sys.executable, None
    vbs = os.path.join(RES_ROOT, '启动纯客户端.vbs')
    wscript = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'System32', 'wscript.exe')
    return startup, link, vbs, wscript


def autostart_status():
    _, link, vbs, _ = autostart_paths()
    return {'enabled': os.path.isfile(link), 'link': link, 'target': vbs, 'mode': 'native'}


def autostart_enable():
    startup, link, target, wscript = autostart_paths()
    if not os.path.isdir(startup):
        return {'ok': False, 'error': '未找到用户启动目录'}
    if FROZEN:
        exe, args, workdir = target, '', RES_ROOT
    else:
        if not os.path.isfile(target):
            return {'ok': False, 'error': '未找到纯客户端启动脚本'}
        exe, args, workdir = wscript, '"' + target + '"', RES_ROOT
    ps1 = os.path.join(DATA_ROOT, '_native_shortcut.ps1')
    script = '\r\n'.join([
        '$ErrorActionPreference = "Stop"',
        '$ws = New-Object -ComObject WScript.Shell',
        '$s = $ws.CreateShortcut(%s)' % psq(link),
        '$s.TargetPath = %s' % psq(exe),
        '$s.Arguments = %s' % psq(args),
        '$s.WorkingDirectory = %s' % psq(workdir),
        '$s.Description = %s' % psq('本机硬件控制台 纯 Qt 客户端'),
        '$s.WindowStyle = 7',
        '$s.Save()',
        "'ok'",
    ])
    try:
        with open(ps1, 'w', encoding='utf-8-sig') as f:
            f.write(script)
        subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                        '-File', ps1], capture_output=True, timeout=30,
                       creationflags=CREATE_NO_WINDOW, check=True)
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    finally:
        try:
            os.remove(ps1)
        except Exception:
            pass
    if not os.path.isfile(link):
        return {'ok': False, 'error': '快捷方式创建失败'}
    return {'ok': True, **autostart_status()}


def autostart_disable():
    _, link, _, _ = autostart_paths()
    try:
        if os.path.isfile(link):
            os.remove(link)
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    return {'ok': True, **autostart_status()}


# ---------------------------------------------------------------------------
# 单实例（Windows 命名互斥体）
# ---------------------------------------------------------------------------
ERROR_ALREADY_EXISTS = 183
_mutex_handle = None


def acquire_mutex(name=None):
    global _mutex_handle
    if not name:
        key = (os.environ.get('WB_INSTANCE_KEY') or '').strip()
        name = (r'Local\WB_ROGConsole_' + key + '_Mutex_v1' if key
                else r'Local\WB_ROGConsole_Native_Mutex_v1')
    try:
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        k32.CreateMutexW.restype = wintypes.HANDLE
        h = k32.CreateMutexW(None, True, name)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            return False
        _mutex_handle = h
        return True
    except Exception as e:
        log('mutex 检查失败（放行）: %r' % e)
        return True
