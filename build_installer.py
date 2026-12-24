# -*- coding: utf-8 -*-
"""X99电竞控制台 安装包一键构建脚本。

流程：
  1. 生成多尺寸 .ico 安装包图标与随包说明文本
  2. PyInstaller 把纯 Qt 客户端打成免 Python 依赖的 onedir
  3. Inno Setup 编译成单个可双击的中文安装程序

用法（在项目根目录）：python build_installer.py
"""
import os
import sys
import time
import struct
import subprocess

import native_update as up

ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(ROOT, '_build')
DIST = os.path.join(ROOT, 'dist')
APPDIR = os.path.join(DIST, 'SYSTEM CONTROL')
OUT = ROOT
PYI = os.path.join(os.path.dirname(sys.executable), 'Scripts', 'pyinstaller.exe')
ISCC = os.path.join(os.path.expanduser('~'), '.workbuddy', 'tools',
                    'InnoSetup6', 'ISCC.exe')
VERSION = up.APP_VERSION          # 版本号唯一来源：native_update.py


def ensure_dirs():
    for d in (BUILD, OUT):
        os.makedirs(d, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. 图标与说明文本
# ---------------------------------------------------------------------------
def make_icon():
    """X99 电竞风多尺寸 .ico（与运行时图标同源，见 native_brand.py）。"""
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])   # QPixmap 需要应用实例
    import native_brand as brandmod
    path = os.path.join(BUILD, 'setup.ico')
    brandmod.write_ico(path)
    # 独立图标文件随包安装：快捷方式显式指向它，避免 Windows 沿用旧图标缓存
    import shutil
    standalone = os.path.join(ROOT, 'X99.ico')
    shutil.copy2(path, standalone)
    print('[1/4] X99 图标已生成:', path, os.path.getsize(path), 'bytes',
          '| 独立图标:', standalone)
    return path


LICENSE_TEXT = """X99电竞控制台 · 安装许可说明

本软件是开源的本机硬件控制台（作者 Kcs，GPL-3.0），全部数据仅保存在本机，
不联网上传、不采集按键内容。仅当你主动点击「检查更新」或「下载新版本」时，
才会访问 GitHub 公开 Release API / 下载服务器，且不会上传任何本机数据。

随附第三方组件：
  * Wireless-Device-Battery-Monitor (WirelessBattery.exe, v1.0.1)
    作者 lanseria，GPL-3.0-or-later。
    完整许可见安装目录下 LICENSE.txt，源码地址：
    https://github.com/lanseria/Wireless-Device-Battery-Monitor
    本安装包仅原样附带其官方便携版可执行文件，未修改其源码。
  * PawnIO_setup.exe (PawnIO 2.2.0, namazso, GPL-2.0)
    官方签名安装包，仅在检测到 X99 硬件监控依赖 PawnIO 且本机缺驱动时静默安装。
    完整许可见安装目录下 PAWNIO_COPYING.txt；源码：https://github.com/namazso/PawnIO
    安装包 SHA-256：1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032
  * PySide6 (Qt for Python) —— LGPLv3 / GPL，详见 Qt 官方许可。
  * pyserial —— BSD-3-Clause。
  * hidapi —— 由其项目许可条款约束。

点击「我接受」即表示你同意上述条款并开始安装。
"""

README_TEXT = """X99电竞控制台  v%s
========================================

【这是什么】
纯 Qt 原生桌面客户端：硬件监控、ARGB 灯效、风扇调速、智能风扇、
场景联动、历史曲线、外设统计、系统状态栏、无线设备电量。
零 Web、零 Node、零浏览器、无需本机安装 Python。

【安装位置】
默认安装到当前用户目录：%%LOCALAPPDATA%%\\Programs\\SYSTEM CONTROL
（无需管理员权限）。可在安装向导里更改。

【配置与日志位置】
%%LOCALAPPDATA%%\\SYSTEM CONTROL\\
所有配置、历史、日志都写在这里，程序目录保持只读，
卸载时不会删除你的个人配置。

【首次使用提示】
0. 首次启动会弹出一次作者与捐赠说明，点「开始使用」即可，之后不再打扰。
1. 温度 / 风扇监控程序（X99硬件监控.exe 与 LibreHardwareMonitor 依赖）已随包内嵌，
   首次启动会自动部署到 %%LOCALAPPDATA%%\\SYSTEM CONTROL\\hwmon\\，温度数据写在同目录的 data\\，
   无需单独安装「X99 控制台」。若检测到旧版遗留的「X99控制台」目录，首次启动会自动把
   配置备份并把它移入回收站（可恢复），计划任务也会一并改名。
   若监控未运行，可在「总览」或「散热」页点「启动硬件监控」。
2. X99 硬件监控的 LibreHardwareMonitor 0.9.5+ 依赖 PawnIO 内核驱动。
   官方签名安装包已随包，安装向导会检测并在缺少时静默安装（返回码 3010 视为成功）；
   也可在「设置关于 → 数据源与兼容性」手动检测安装。
3. Windows 11 默认会把新托盘图标收进任务栏 ^ 溢出区，
   点 ^ 把 X99电竞控制台 拖出来即可常驻显示。
4. 遇到问题可到「设置关于」点「反馈问题」（打开 GitHub 新建 Issue 页，
   自动预填版本与环境诊断信息；是否提交由你决定）或「复制诊断信息」。
   「捐赠名单」按钮会读取社区维护的公开名单，可通过 Issue / PR 申请上榜。
4. 状态栏图标指标、开机自启、悬浮窗在「系统监控」页设置。

【卸载】
开始菜单 → X99电竞控制台 → 卸载，或「设置 → 应用 → 已安装的应用」。
卸载会移除程序文件与快捷方式，保留 %%LOCALAPPDATA%%\\SYSTEM CONTROL 下的配置。

【作者与源码】
作者：Kcs
开源仓库：%s（GPL-3.0）
软件内「设置关于 → 检查更新」会自动读取该仓库的 Release；
「支持作者 · 捐赠」里附支付宝 / 微信收款码，点击查看大图。

【第三方许可】
第三方组件许可见 LICENSE.txt。
""" % (VERSION, up.REPO_URL)


def write_texts():
    for name, text in (('许可说明.txt', LICENSE_TEXT),
                       ('安装说明.txt', README_TEXT)):
        p = os.path.join(BUILD, name)
        with open(p, 'w', encoding='utf-8-sig') as f:
            f.write(text)
    # 随包完整 GPL 许可
    src = os.path.join(ROOT, '_battery', 'LICENSE.txt')
    dst = os.path.join(BUILD, 'LICENSE.txt')
    if os.path.isfile(src):
        import shutil
        shutil.copy2(src, dst)
    print('[1/4] 说明与许可文本已生成')


# ---------------------------------------------------------------------------
# 2. PyInstaller
# ---------------------------------------------------------------------------
def _prepare_dist():
    """旧构建只重命名、不删除（批量删除会被构建环境保护拦截）。

    移到系统临时目录后，项目里始终只保留一份最新 onedir。
    """
    if not os.path.isdir(APPDIR):
        return
    import tempfile
    bak = os.path.join(tempfile.gettempdir(),
                       'rog_build_prev_%d' % int(time.time()))
    try:
        os.rename(APPDIR, bak)
        print('    旧构建已移至临时目录:', bak)
    except Exception as e:
        raise RuntimeError(
            '无法移走旧构建目录（请手动重命名 dist/SYSTEM CONTROL）: %s' % e)


def run_pyinstaller():
    if not os.path.isfile(PYI):
        raise RuntimeError('未找到 pyinstaller.exe: %s' % PYI)
    # 先自行清空输出目录，避免 PyInstaller COLLECT 阶段的批量删除被拦截
    _prepare_dist()
    cfg_names = ('hardware.json', 'autofan.json', 'history.json',
                 'scene-active.json', 'telemetry.json', 'live_cmd.json',
                 'live_status.json', 'peripherals.json',
                 'peripherals_config.json', 'native_prefs.json',
                 'native_client.ini', 'battery.json')
    cmd = [PYI, '--noconfirm', '--clean', '--windowed',
           '--name', 'SYSTEM CONTROL',
           '--distpath', DIST,
           '--workpath', os.path.join(BUILD, 'work'),
           '--specpath', BUILD,
           '--icon', os.path.join(BUILD, 'setup.ico'),
           '--add-binary', os.path.join(ROOT, '_vendor',
                                        'hid.cp313-win_amd64.pyd') + ';.',
           '--add-data', os.path.join(ROOT, '_battery') + ';_battery',
           '--add-data', os.path.join(ROOT, '_vendor', 'hwmon') + ';hwmon']
    for n in cfg_names:
        p = os.path.join(ROOT, n)
        if os.path.isfile(p):
            cmd += ['--add-data', p + ';.']
    # 关于页捐赠收款码：随包资源，安装版从 _MEIPASS 读取；
    # 开源仓库只保留 assets/donate.jpg，clone 后也能直接构建
    donate = os.path.join(ROOT, 'donate.jpg')
    if not os.path.isfile(donate):
        donate = os.path.join(ROOT, 'assets', 'donate.jpg')
    if os.path.isfile(donate):
        cmd += ['--add-data', donate + ';.']
    for m in ('native_core', 'native_theme', 'native_battery', 'native_tray',
              'native_brand', 'native_update', 'native_hwinfo', 'native_pawnio',
              'native_migrate',
              'rgb', 'live_rgb', 'peripherals', 'serial',
              'serial.tools.list_ports'):
        cmd += ['--hidden-import', m]
    for m in ('PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtWebEngineQuick', 'PySide6.QtWebChannel',
              'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
              'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.Qt3DCore',
              'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
              'PySide6.QtCharts', 'PySide6.QtDataVisualization',
              'PySide6.QtBluetooth', 'PySide6.QtSensors',
              'PySide6.QtSerialPort', 'PySide6.QtPositioning'):
        cmd += ['--exclude-module', m]
    cmd.append(os.path.join(ROOT, 'build_entry.py'))
    print('[2/4] PyInstaller 开始打包（约 1-3 分钟）...')
    r = subprocess.run(cmd, cwd=ROOT, timeout=900)
    if r.returncode != 0:
        raise RuntimeError('PyInstaller 失败 rc=%s' % r.returncode)
    exe = os.path.join(APPDIR, 'SYSTEM CONTROL.exe')
    if not os.path.isfile(exe):
        raise RuntimeError('未生成主程序: %s' % exe)
    total = sum(os.path.getsize(os.path.join(d, f))
                for d, _, fs in os.walk(APPDIR) for f in fs)
    print('[2/4] onedir 完成: %s (%.1f MB)' % (exe, total / 1024 / 1024))


# ---------------------------------------------------------------------------
# 3. Inno Setup 脚本 + 编译
# ---------------------------------------------------------------------------
ISS = r'''#define MyAppName "X99电竞控制台"
#define MyAppVersion "__VERSION__"
#define MyAppExeName "SYSTEM CONTROL.exe"
#define MyAppId "{{7F2C9B41-3E58-4C0A-9D6E-8B1A5F73C204}}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=X99电竞控制台
DefaultDirName={localappdata}\Programs\SYSTEM CONTROL
DefaultGroupName=SYSTEM CONTROL
DisableProgramGroupPage=yes
LicenseFile=许可说明.txt
InfoBeforeFile=安装说明.txt
OutputBaseFilename=SYSTEM_CONTROL_Setup___VERSION__
SetupIconFile=setup.ico
UninstallDisplayIcon={app}\X99.ico
UninstallDisplayName=X99电竞控制台
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=__VERSION__.0
VersionInfoProductName=X99电竞控制台
VersionInfoDescription=本机硬件控制台 纯 Qt 客户端
VersionInfoCompany=X99电竞控制台
ShowLanguageDialog=no
DisableDirPage=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"; Flags: unchecked
Name: "startupicon"; Description: "开机自动启动控制台"; GroupDescription: "附加任务:"; Flags: unchecked
Name: "pawnio"; Description: "检测并安装硬件监控所需的 PawnIO 驱动（需要管理员授权）"; GroupDescription: "附加任务:"

[Files]
Source: "..\dist\SYSTEM CONTROL\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "安装说明.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\X99.ico"; DestDir: "{app}"; Flags: ignoreversion
__PAWNIO_FILE_LINE__
__PAWNIO_LICENSE_LINE__

[Icons]
Name: "{group}\X99电竞控制台"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\X99.ico"; IconIndex: 0; WorkingDir: "{app}"
Name: "{group}\安装说明"; Filename: "{app}\安装说明.txt"
Name: "{group}\卸载 X99电竞控制台"; Filename: "{uninstallexe}"
Name: "{autodesktop}\X99电竞控制台"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\X99.ico"; IconIndex: 0; Tasks: desktopicon; WorkingDir: "{app}"
Name: "{userstartup}\X99电竞控制台"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\X99.ico"; IconIndex: 0; Tasks: startupicon; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 X99电竞控制台"; Flags: nowait postinstall skipifsilent unchecked

[UninstallDelete]
Type: files; Name: "{userstartup}\X99电竞控制台.lnk"
Type: files; Name: "{autodesktop}\X99电竞控制台.lnk"
; 兼容历代旧名，避免升级/卸载后残留旧图标
Type: files; Name: "{userstartup}\本机控制台.lnk"
Type: files; Name: "{userstartup}\X99控制台.lnk"
Type: files; Name: "{autodesktop}\SYSTEM CONTROL.lnk"
Type: files; Name: "{autodesktop}\X99控制台.lnk"
Type: files; Name: "{group}\SYSTEM CONTROL 本机控制台.lnk"

[Code]
const
  PawnIoDownloadPage = 'https://pawnio.eu/';

{ LibreHardwareMonitor 0.9.5+ 的 DLL 内含 PawnIO 字符串；旧版是 WinRing0。 }
function LhmRequiresPawnIO(): Boolean;
var
  Path: string;
  Content: AnsiString;
begin
  Result := False;
  Path := ExpandConstant('{localappdata}\SYSTEM CONTROL\hwmon\LibreHardwareMonitorLib.dll');
  { 全新机器还没部署 LHM DLL：本平台使用 0.9.6/PawnIO，按需要驱动处理 }
  if not FileExists(Path) then
  begin
    Result := True;
    Exit;
  end;
  if not LoadStringFromFile(Path, Content) then Exit;
  Result := (Pos('PawnIO', Content) > 0) or (Pos('pawnio', Content) > 0);
end;

function PawnIoPresent(): Boolean;
begin
  Result := FileExists(ExpandConstant('{pf}\PawnIO\PawnIO.sys')) or
            FileExists(ExpandConstant('{sys}\PawnIO.sys')) or
            RegKeyExists(HKEY_LOCAL_MACHINE,
              'SYSTEM\CurrentControlSet\Services\PawnIO');
end;

{ 采集守护（X99硬件监控.exe）经 PawnIO 读 MSR / Super I/O，而 PawnIO
  设备对象只授权给 SYSTEM 与 Administrators。用 RunLevel=Highest 的计划任务
  承载提权：安装器本身是管理员，覆盖安装时在此直接重建任务；全新安装时
  守护程序尚未部署，注册在此跳过，由客户端首次启动时一次性提权注册。
  控制台自身始终以普通权限运行，避免整界面提权。 }
procedure RegisterMonitorTask();
var
  Exe, Name, Args: string;
  Rc: Integer;
  Ok: Boolean;
begin
  Name := 'SYSTEM CONTROL-硬件监控';
  Exe := ExpandConstant('{localappdata}\SYSTEM CONTROL\hwmon\X99硬件监控.exe');
  if not FileExists(Exe) then
  begin
    Log('hwmon 尚未部署，跳过采集任务注册（客户端首次启动时会注册）: ' + Exe);
    Exit;
  end;
  Args := '/Create /F /TN "' + Name + '" /SC ONLOGON /RL HIGHEST ' +
          '/DELAY 0000:20 /TR "\"' + Exe + '\""';
  Ok := Exec('schtasks.exe', Args, '', SW_HIDE, ewWaitUntilTerminated, Rc);
  if Ok and (Rc = 0) then
    Log('采集守护计划任务已注册（RunLevel=Highest）: ' + Name)
  else
    Log('采集守护计划任务注册失败 rc=' + IntToStr(Rc) + ' cmd=' + Args);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  SetupPath, Msg: string;
  Rc: Integer;
  Launched: Boolean;
begin
  if CurStep <> ssPostInstall then Exit;
  { 先重建提权采集任务：与 PawnIO 勾选项无关，升级安装时尤其需要 }
  RegisterMonitorTask();
  if not WizardIsTaskSelected('pawnio') then Exit;
  if (not LhmRequiresPawnIO()) or PawnIoPresent() then Exit;

  SetupPath := ExpandConstant('{app}\PawnIO_setup.exe');
  if __PAWNIO_BUNDLED__ and FileExists(SetupPath) then
  begin
    Launched := ShellExec('runas', SetupPath, '-install -silent', '', SW_HIDE,
                          ewWaitUntilTerminated, Rc);
    if Launched and ((Rc = 0) or (Rc = 3010)) then
      Log('PawnIO silent install succeeded, rc=' + IntToStr(Rc))
    else
    begin
      Msg := 'PawnIO 驱动安装未成功（退出码 ' + IntToStr(Rc) + '）。' + #13#10 +
             '请从 ' + PawnIoDownloadPage + ' 下载官方签名版后手动安装，' +
             '再重启 X99 硬件监控。';
      MsgBox(Msg, mbError, MB_OK);
    end;
  end
  else
  begin
    Msg := '检测到本机 X99 硬件监控依赖 PawnIO 驱动，但尚未安装。' + #13#10 +
           '未检测到随包官方安装包，请从 ' + PawnIoDownloadPage +
           ' 下载 PawnIO_setup.exe；也可在控制台「设置关于 → 数据源与兼容性」' +
           '点「检测 / 安装 PawnIO 驱动」自动下载安装。';
    MsgBox(Msg, mbInformation, MB_OK);
  end;
end;
'''


def pawnio_source():
    """可选：把官方签名的 PawnIO_setup.exe 随安装包一起分发。"""
    for p in (os.path.join(ROOT, 'PawnIO_setup.exe'),
              os.path.join(ROOT, '_vendor', 'PawnIO_setup.exe'),
              os.path.join(ROOT, 'assets', 'PawnIO_setup.exe')):
        if os.path.isfile(p):
            return p
    return None


def run_inno():
    if not os.path.isfile(ISCC):
        raise RuntimeError('未找到 ISCC.exe: %s' % ISCC)
    src = pawnio_source()
    bundled = bool(src)
    license_src = os.path.join(ROOT, '_vendor', 'PAWNIO_COPYING.txt')
    have_license = bundled and os.path.isfile(license_src)
    if bundled:
        import shutil
        shutil.copy2(src, os.path.join(BUILD, 'PawnIO_setup.exe'))
        if have_license:
            shutil.copy2(license_src, os.path.join(BUILD, 'PAWNIO_COPYING.txt'))
        print('    随包 PawnIO 安装包:', src)
    else:
        print('    未找到 PawnIO_setup.exe：安装器改为提示用户下载/客户端一键安装')
    iss = os.path.join(BUILD, 'installer.iss')
    files_line = ('Source: "PawnIO_setup.exe"; DestDir: "{app}"; '
                  'Flags: ignoreversion' if bundled else '')
    license_line = ('Source: "PAWNIO_COPYING.txt"; DestDir: "{app}"; '
                    'Flags: ignoreversion' if have_license else '')
    script = (ISS.replace('__VERSION__', VERSION)
                 .replace('__PAWNIO_FILE_LINE__', files_line)
                 .replace('__PAWNIO_LICENSE_LINE__', license_line)
                 .replace('__PAWNIO_BUNDLED__', 'True' if bundled else 'False'))
    with open(iss, 'w', encoding='utf-8-sig') as f:
        f.write(script)
    print('[3/4] Inno Setup 开始编译安装包...')
    r = subprocess.run([ISCC, '/Q', '/O' + OUT, iss], cwd=BUILD, timeout=900)
    if r.returncode != 0:
        raise RuntimeError('Inno Setup 编译失败 rc=%s' % r.returncode)
    out = os.path.join(OUT, 'SYSTEM_CONTROL_Setup_%s.exe' % VERSION)
    if not os.path.isfile(out):
        raise RuntimeError('未生成安装包: %s' % out)
    print('[4/4] 安装包完成: %s (%.1f MB)' %
          (out, os.path.getsize(out) / 1024 / 1024))
    return out


def main():
    ensure_dirs()
    make_icon()
    write_texts()
    run_pyinstaller()
    out = run_inno()
    print('\nDONE ->', out)


if __name__ == '__main__':
    main()
