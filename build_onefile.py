# -*- coding: utf-8 -*-
"""X99电竞控制台 单文件 EXE（免安装绿色版）一键构建脚本。

与 build_installer.py 共用同一套依赖 / 资源清单，只把 PyInstaller 从
onedir 换成 onefile：最终只产出一个 SYSTEM_CONTROL.exe。

特点：
  * 一个文件，双击即用，不用安装向导、不用管理员权限、不用本机 Python
  * 运行不写 exe 所在目录（配置/历史/日志都在 %LOCALAPPDATA%\\SYSTEM CONTROL）
  * 内部仍是一个 exe 多角色（--worker rgb / live_rgb / peripherals）
  * 与安装版共用同一套单实例锁，同一时刻只能开一个控制台

用法（项目根目录）：python build_onefile.py
"""
import os
import sys
import time
import shutil
import tempfile
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import native_update as up
_VER = tuple(int(x) for x in up.APP_VERSION.split('.'))
VS_TUPLE = (_VER + (0, 0, 0, 0))[:4]
VS_STR = '.'.join(str(x) for x in VS_TUPLE)
BUILD = os.path.join(ROOT, '_build_onefile')
DIST = os.path.join(ROOT, 'dist_onefile')
OUT = os.path.join(ROOT, 'SYSTEM_CONTROL.exe')
PYI = os.path.join(os.path.dirname(sys.executable), 'Scripts', 'pyinstaller.exe')
ICON = os.path.join(ROOT, '_build', 'setup.ico')

HIDDEN = ('native_core', 'native_theme', 'native_battery', 'native_tray',
          'native_brand', 'native_update', 'native_hwinfo', 'native_pawnio',
          'native_migrate',
          'rgb', 'live_rgb', 'peripherals',
          'serial', 'serial.tools.list_ports')
EXCLUDE = ('PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
           'PySide6.QtWebEngineQuick', 'PySide6.QtWebChannel',
           'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
           'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.Qt3DCore',
           'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
           'PySide6.QtCharts', 'PySide6.QtDataVisualization',
           'PySide6.QtBluetooth', 'PySide6.QtSensors',
           'PySide6.QtSerialPort', 'PySide6.QtPositioning')
CFG_NAMES = ('hardware.json', 'autofan.json', 'history.json',
             'scene-active.json', 'telemetry.json', 'live_cmd.json',
             'live_status.json', 'peripherals.json',
             'peripherals_config.json', 'native_prefs.json',
             'native_client.ini', 'battery.json')

# 纯 ASCII 源码 + \\u 转义，避免版本资源在多语言环境出现编码问题
VERSION_TXT = r'''# -*- coding: utf-8 -*-
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=__VS_TUPLE__,
    prodvers=__VS_TUPLE__,
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('080404B0', [
        StringStruct('CompanyName', 'X99电竞控制台'),
        StringStruct('FileDescription', 'X99\u7535\u7ade\u63a7\u5236\u53f0 - \u5355\u6587\u4ef6\u7eff\u8272\u7248'),
        StringStruct('FileVersion', '__VS_STR__'),
        StringStruct('InternalName', 'X99电竞控制台'),
        StringStruct('LegalCopyright', 'Copyright (C) 2026 Kcs. GPL-3.0.'),
        StringStruct('Comments', 'https://github.com/kcsvip/X99-Esports-Console'),
        StringStruct('OriginalFilename', 'SYSTEM_CONTROL.exe'),
        StringStruct('ProductName', 'X99电竞控制台'),
        StringStruct('ProductVersion', '__VS_STR__')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
'''


def _move_away(path):
    """旧产物只重命名到系统临时目录，不删除（避免触发批量删除保护）。"""
    if not os.path.isfile(path):
        return
    bak = os.path.join(tempfile.gettempdir(),
                       'rog_onefile_prev_%d_%s' % (int(time.time()),
                                                   os.path.basename(path)))
    try:
        os.replace(path, bak)
        print('    旧产物已移至:', bak)
    except Exception as e:
        print('    警告：无法移走旧产物 %s: %s' % (path, e))


def main():
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(DIST, exist_ok=True)

    global ICON
    if not os.path.isfile(ICON):
        import build_installer as bi
        bi.ensure_dirs()
        ICON = bi.make_icon()
    print('[1/3] 图标:', ICON)

    vfile = os.path.join(BUILD, 'version.txt')
    with open(vfile, 'w', encoding='utf-8') as f:
        f.write(VERSION_TXT.replace('__VS_TUPLE__', repr(VS_TUPLE))
                           .replace('__VS_STR__', VS_STR))

    if not os.path.isfile(PYI):
        raise RuntimeError('未找到 pyinstaller.exe: %s' % PYI)

    target = os.path.join(DIST, 'SYSTEM_CONTROL.exe')
    _move_away(target)
    _move_away(OUT)

    cmd = [PYI, '--noconfirm', '--windowed', '--onefile',
           '--name', 'SYSTEM_CONTROL',
           '--distpath', DIST,
           '--workpath', os.path.join(BUILD, 'work'),
           '--specpath', BUILD,
           '--icon', ICON,
           '--version-file', vfile,
           '--add-binary', os.path.join(ROOT, '_vendor',
                                        'hid.cp313-win_amd64.pyd') + ';.',
           '--add-data', os.path.join(ROOT, '_battery') + ';_battery',
           '--add-data', os.path.join(ROOT, '_vendor', 'hwmon') + ';hwmon']
    for n in CFG_NAMES:
        p = os.path.join(ROOT, n)
        if os.path.isfile(p):
            cmd += ['--add-data', p + ';.']
    donate = os.path.join(ROOT, 'donate.jpg')
    if not os.path.isfile(donate):
        donate = os.path.join(ROOT, 'assets', 'donate.jpg')
    if os.path.isfile(donate):
        cmd += ['--add-data', donate + ';.']
    # 可选：随单文件版附带官方签名 PawnIO 安装包，缺驱动时无需下载即可静默安装
    pawnio = os.path.join(ROOT, '_vendor', 'PawnIO_setup.exe')
    if os.path.isfile(pawnio):
        cmd += ['--add-binary', pawnio + ';.']
        license_file = os.path.join(ROOT, '_vendor', 'PAWNIO_COPYING.txt')
        if os.path.isfile(license_file):
            cmd += ['--add-data', license_file + ';.']
    for m in HIDDEN:
        cmd += ['--hidden-import', m]
    for m in EXCLUDE:
        cmd += ['--exclude-module', m]
    cmd.append(os.path.join(ROOT, 'build_entry.py'))

    print('[2/3] PyInstaller onefile 开始打包（约 2-5 分钟）...', flush=True)
    r = subprocess.run(cmd, cwd=ROOT, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError('PyInstaller 失败 rc=%s' % r.returncode)
    if not os.path.isfile(target):
        raise RuntimeError('未生成单文件 exe: %s' % target)

    shutil.copy2(target, OUT)
    size = os.path.getsize(OUT) / 1024 / 1024
    print('[3/3] 单文件 EXE 完成: %s (%.1f MB)' % (OUT, size), flush=True)
    print('DONE ->', OUT)
    return OUT


if __name__ == '__main__':
    main()
