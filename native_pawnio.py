# -*- coding: utf-8 -*-
"""PawnIO 内核驱动依赖检测与静默安装。

背景：X99 硬件监控使用的 LibreHardwareMonitorLib.dll 0.9.5+ 已从 WinRing0
切换到 PawnIO。驱动未装时 c.Open() 会静默降级：进程存活、每 2 秒刷新快照，
但 CPU / Super IO 枚举为空；GPU 温度走 IGCL 仍正常，极易误判为「数据源正常」。

本模块给控制台与安装包提供同一套判定：
  * 从 LHM DLL 二进制特征识别 WinRing0 / PawnIO 依赖；
  * 检查 PawnIO 服务与驱动文件判断安装状态；
  * 定位本机/随包 PawnIO_setup.exe，或从官方 GitHub 下载；
  * 校验官方数字签名后以管理员身份静默安装，3010 视为成功（需重启才生效）。

公开函数：status() / repair() / download_installer() / verify_signature()。
"""
import os
import re
import sys
import json
import time
import base64
import shutil
import hashlib
import subprocess
import tempfile
import urllib.request

import native_core as core

# 官方最新安装包直链（namazso/PawnIO.Setup，签名者 namazso.eu）
PAWNIO_URL = ('https://github.com/namazso/PawnIO.Setup/releases/latest/'
              'download/PawnIO_setup.exe')
PAWNIO_HOMEPAGE = 'https://pawnio.eu/'
# 2.2.0 官方安装包 SHA-256，仅用于识别版本，不强制拒绝更新版
KNOWN_SHA256 = {
    '1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032': '2.2.0',
}
SERVICE_KEY = r'SYSTEM\CurrentControlSet\Services\PawnIO'
DRIVER_FILES = (r'C:\Program Files\PawnIO\PawnIO.sys',
                r'C:\Windows\System32\drivers\PawnIO.sys')
def lhm_path():
    """返回本机 X99 硬件监控使用的 LibreHardwareMonitorLib.dll 路径。

    数据源已统一到 DATA_ROOT\\hwmon；兼容别名 X99_DATA 由 core 维护。
    """
    p = os.path.join(getattr(core, 'DATA_ROOT', ''), 'hwmon',
                     'LibreHardwareMonitorLib.dll')
    return p if os.path.isfile(p) else None


def driver_type(path=None):
    """读 DLL 二进制字符串判断底层驱动：PawnIO / WinRing0 / unknown。"""
    path = path or lhm_path()
    if not path or not os.path.isfile(path):
        return 'unknown'
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except Exception as e:
        core.log('读取 LHM DLL 失败: %r' % e)
        return 'unknown'
    has_pawn = (b'PawnIO' in data or 'PawnIO'.encode('utf-16le') in data)
    has_ring = (b'WinRing0' in data or 'WinRing0'.encode('utf-16le') in data)
    if has_pawn:
        return 'PawnIO'
    if has_ring:
        return 'WinRing0'
    return 'unknown'


def installed():
    """PawnIO 已装判定：内核服务注册表项或已落盘的驱动文件。"""
    try:
        import winreg
        flags = 0
        if hasattr(winreg, 'KEY_WOW64_64KEY'):
            flags = winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SERVICE_KEY, 0,
                            winreg.KEY_READ | flags):
            return True
    except Exception:
        pass
    return any(os.path.isfile(p) for p in DRIVER_FILES)


def is_admin():
    try:
        return bool(ctypes_is_admin())
    except Exception:
        return False


def ctypes_is_admin():
    import ctypes
    return ctypes.windll.shell32.IsUserAnAdmin()


def status():
    """汇总依赖状态，供界面与安装包共用。"""
    dll = lhm_path()
    drv = driver_type(dll)
    isin = installed()
    # 全新机器还没有 LHM DLL 时无法读二进制特征，但本机硬件是 0.9.6 的 PawnIO
    # 路线，缺驱动会直接导致温度假成功，因此按「需要 PawnIO」处理，不再误报无需处理。
    needed = drv == 'PawnIO' or (drv == 'unknown' and not isin)
    if drv == 'unknown' and not dll:
        msg = ('本机尚未找到 X99 硬件监控（首次启动会自动从随包资源部署）。'
               '该系统使用 PawnIO 内核驱动，当前未安装，建议先安装以避免温度假成功。'
               if needed else
               '未找到 LHM DLL，但 PawnIO 驱动已安装；等待监控组件部署即可。')
    elif needed and not isin:
        msg = ('X99 硬件监控使用 LibreHardwareMonitor 0.9.5+（依赖 PawnIO），'
               '但本机尚未安装该内核驱动。监控进程会「假成功」：'
               '快照在刷新、GPU 温度正常，却读不到 CPU / Super I/O。')
    elif needed:
        msg = 'LHM 依赖 PawnIO，且本机驱动已安装。'
    else:
        msg = 'LHM 使用旧版 WinRing0 驱动，无需 PawnIO。'
    return {
        'lhmPath': dll, 'driverType': drv, 'needed': needed,
        'installed': isin, 'ready': (not needed) or isin,
        'message': msg, 'url': PAWNIO_URL, 'homepage': PAWNIO_HOMEPAGE,
    }


def find_installer(explicit=None):
    """按显式路径 → 随包资源 → 安装目录 → 本机常见目录的顺序找安装包。"""
    cands = [explicit]
    home = os.path.expanduser('~')
    cands += [
        os.path.join(getattr(core, 'RES_ROOT', ''), 'PawnIO_setup.exe'),
        os.path.join(getattr(core, 'APP_ROOT', ''), 'PawnIO_setup.exe'),
        os.path.join(os.path.dirname(getattr(core, 'APP_ROOT', '') or ''),
                     'PawnIO_setup.exe'),
        os.path.join(getattr(core, 'DATA_ROOT', ''), 'PawnIO_setup.exe'),
        os.path.join(getattr(core, 'DATA_ROOT', ''), 'hwmon', 'PawnIO_setup.exe'),
        os.path.join(core.LEGACY_ROOT, 'PawnIO_setup.exe'),
        os.path.join(core.LEGACY_HWMON, 'PawnIO_setup.exe'),
        os.path.join(home, 'Downloads', 'PawnIO_setup.exe'),
        os.path.join(tempfile.gettempdir(), 'PawnIO_setup.exe'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     'PawnIO_setup.exe'),
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return os.path.abspath(p)
    return None


def download_installer(dest=None, progress=None, timeout=45):
    """从官方 GitHub Release 下载安装包，返回本地路径与 SHA-256。"""
    dest = dest or os.path.join(tempfile.gettempdir(), 'PawnIO_setup.exe')
    tmp = dest + '.part'
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    core.log('从官方源下载 PawnIO 安装包: %s' % PAWNIO_URL)
    req = urllib.request.Request(PAWNIO_URL, headers={
        'User-Agent': 'X99-Esports-Console/1.0 (+PawnIO dependency check)'})
    total = 0
    done = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, 'wb') as f:
        total = int(resp.headers.get('Content-Length') or 0)
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                try:
                    progress(min(99, int(done * 100 / total)))
                except Exception:
                    pass
    os.replace(tmp, dest)
    h = hashlib.sha256()
    with open(dest, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    sha = h.hexdigest()
    core.log('PawnIO 安装包下载完成: %s bytes, sha256=%s (%s)'
             % (done, sha, KNOWN_SHA256.get(sha, '非 2.2.0，待签名校验')))
    if progress:
        try:
            progress(100)
        except Exception:
            pass
    return {'path': dest, 'sha256': sha,
            'knownVersion': KNOWN_SHA256.get(sha)}


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def verify_signature(path, timeout=40):
    """校验安装包 Authenticode 签名：必须 Valid 且签名者含 namazso。"""
    script = (
        "$s = Get-AuthenticodeSignature -LiteralPath %s; "
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "@{ status = [string]$s.Status; subject = [string]$s.SignerCertificate.Subject } "
        "| ConvertTo-Json -Compress" % _ps_quote(path)
    )
    enc = base64.b64encode(script.encode('utf-16le')).decode('ascii')
    try:
        proc = subprocess.run(
            ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-EncodedCommand', enc], capture_output=True, timeout=timeout,
            creationflags=core.CREATE_NO_WINDOW)
        out = proc.stdout.decode('utf-8', 'replace')
        a, b = out.find('{'), out.rfind('}')
        if a < 0 or b <= a:
            return {'valid': False, 'error': '无法读取签名信息: %r' % out[:100]}
        info = json.loads(out[a:b + 1])
        subject = str(info.get('subject') or '')
        valid = (str(info.get('status') or '').lower() == 'valid' and
                 'namazso' in subject.lower())
        return {'valid': valid, 'status': info.get('status'),
                'subject': subject,
                'error': '' if valid else '签名无效或非 namazso 官方发布'}
    except Exception as e:
        return {'valid': False, 'error': '签名校验异常: %r' % e}


def run_installer(path, timeout=240):
    """以管理员权限静默安装。0 / 3010 均视为成功；3010 表示建议重启。"""
    if not path or not os.path.isfile(path):
        return {'ok': False, 'error': '安装包不存在'}
    sig = verify_signature(path)
    core.log('PawnIO 安装包签名校验: %s | %s' % (sig.get('status'), sig.get('subject')))
    if not sig.get('valid'):
        return {'ok': False, 'error': sig.get('error', '签名校验未通过'),
                'signature': sig}
    args = ['-install', '-silent']
    try:
        if is_admin():
            proc = subprocess.run([path] + args, capture_output=True,
                                  timeout=timeout,
                                  creationflags=core.CREATE_NO_WINDOW)
            rc = proc.returncode
            err = (proc.stderr or proc.stdout or b'').decode('utf-8', 'replace')[-500:]
        else:
            script = (
                "$p = Start-Process -FilePath %s -ArgumentList '-install -silent' "
                "-Verb RunAs -Wait -PassThru; exit $p.ExitCode" % _ps_quote(path)
            )
            enc = base64.b64encode(script.encode('utf-16le')).decode('ascii')
            proc = subprocess.run(
                ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                 '-EncodedCommand', enc], capture_output=True, timeout=timeout,
                creationflags=core.CREATE_NO_WINDOW)
            rc = proc.returncode
            err = (proc.stderr or proc.stdout or b'').decode('utf-8', 'replace')[-500:]
    except Exception as e:
        return {'ok': False, 'error': '安装执行异常: %r' % e, 'signature': sig}
    ok = rc in (0, 3010)
    result = {
        'ok': ok, 'returncode': rc, 'reboot': rc == 3010,
        'installed': installed(), 'error': '' if ok else (err or '安装失败 rc=%s' % rc),
        'signature': sig,
    }
    core.log('PawnIO 静默安装: rc=%s ok=%s installed=%s reboot=%s'
             % (rc, ok, result['installed'], result['reboot']))
    return result


def repair(explicit=None, allow_download=False, progress=None):
    """完整修复流程：状态检查 → 找包/下载 → 验签 → 提权静默安装。"""
    st = status()
    if st['ready']:
        return {'ok': True, 'skipped': True, 'message': st['message'], 'status': st}
    path = find_installer(explicit)
    dl = None
    if not path and allow_download:
        try:
            dl = download_installer(progress=progress)
            path = dl['path']
        except Exception as e:
            return {'ok': False, 'error': '官方安装包下载失败: %r' % e,
                    'url': PAWNIO_URL, 'status': st}
    if not path:
        return {'ok': False, 'error': ('未找到 PawnIO_setup.exe；'
                                       '请从 https://pawnio.eu/ 下载后放到程序目录再试。'),
                'url': PAWNIO_URL, 'status': st}
    r = run_installer(path)
    r['installer'] = path
    r['download'] = dl
    r['status'] = status()
    return r
