# -*- coding: utf-8 -*-
"""安装包自动化验收：静默安装 -> 启动 -> worker -> 数据目录 -> 卸载。

用法（构建完成后）：python verify_setup.py
"""
import os
import sys
import json
import shutil
import tempfile
import subprocess
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import native_update as up
SETUP = os.path.join(ROOT, 'SYSTEM_CONTROL_Setup_%s.exe' % up.APP_VERSION)
TMP = os.path.join(tempfile.gettempdir(), 'rog_setup_verify')
INSTALL = os.path.join(TMP, 'installed')
DATA = os.path.join(TMP, 'data')
EXE = os.path.join(INSTALL, 'SYSTEM CONTROL.exe')
CREATE_NO_WINDOW = 0x08000000


def clean():
    # 重命名而非删除，避免触发构建环境的批量删除保护
    if os.path.isdir(TMP):
        bak = TMP + '_prev_%d' % int(time.time())
        try:
            os.rename(TMP, bak)
        except Exception:
            pass
    os.makedirs(TMP, exist_ok=True)


def run(args, timeout=180, env=None):
    return subprocess.run(args, timeout=timeout, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=CREATE_NO_WINDOW)


def check(cond, label, detail=''):
    print(('  [OK]   ' if cond else '  [FAIL] ') + label +
          (('  ' + str(detail)) if detail else ''), flush=True)
    if not cond:
        raise AssertionError(label)


def main():
    clean()
    print('=== 0. 安装包 ===', flush=True)
    check(os.path.isfile(SETUP), '安装包存在',
          '%.1f MB' % (os.path.getsize(SETUP) / 1024 / 1024))

    print('=== 1. 静默安装到临时目录 ===', flush=True)
    r = run([SETUP, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
             '/NOICONS', '/DIR=' + INSTALL], timeout=240)
    check(r.returncode == 0, '安装程序退出码 0', r.returncode)
    check(os.path.isfile(EXE), '主程序已安装', EXE)
    check(os.path.isfile(os.path.join(INSTALL, 'unins000.exe')), '卸载程序已生成')
    check(os.path.isfile(os.path.join(INSTALL, '安装说明.txt')), '安装说明已随包')
    check(os.path.isfile(os.path.join(INSTALL, 'LICENSE.txt')), '第三方许可已随包')
    check(os.path.isfile(os.path.join(INSTALL, '_internal', '_battery',
                                      'WirelessBattery.exe')), '电量引擎已随包')
    check(os.path.isfile(os.path.join(INSTALL, '_internal',
                                      'hid.cp313-win_amd64.pyd')), 'HID 驱动已随包')
    check(os.path.isfile(os.path.join(INSTALL, '_internal', 'donate.jpg')),
          '关于页捐赠收款码已随包')
    readme = open(os.path.join(INSTALL, '安装说明.txt'),
                  encoding='utf-8-sig', errors='replace').read()
    check('github.com/kcsvip/X99-Esports-Console' in readme,
          '安装说明含开源仓库地址')
    check('Kcs' in readme, '安装说明标注作者 Kcs')

    before = set(os.listdir(INSTALL))

    print('=== 2. 安装版主程序冒烟（隔离数据目录）===', flush=True)
    os.makedirs(DATA, exist_ok=True)
    log = os.path.join(DATA, 'native_client.log')
    env = os.environ.copy()
    env['WB_DATA_DIR'] = DATA
    # 与桌面常驻的安装版隔离单实例锁，避免冒烟进程直接唤起已有窗口退出
    env['WB_INSTANCE_KEY'] = 'SetupVerify'
    env['WB_NATIVE_SMOKE_MS'] = '6000'
    r = run([EXE], timeout=60, env=env)
    check(r.returncode == 0, '主程序退出码 0（无 0xC0000409）',
          '%s (0x%X)' % (r.returncode, r.returncode & 0xffffffff))
    check(os.path.isfile(log), '日志写入可写数据目录')
    lines = open(log, encoding='utf-8', errors='replace').read().splitlines()
    check(any('页面数=10' in x for x in lines), '10 个页面构建完成')
    check(any('SMOKE: pages=10' in x for x in lines), '冒烟自检通过')
    check(any('active_power' in x for x in lines), '电源计划读取成功')
    check(any('battery --list' in x for x in lines), '无线电量引擎调用成功')
    errs = [x for x in lines if 'Traceback' in x or '未捕获异常' in x]
    check(not errs, '日志无异常', errs[:2])
    migrated = [f for f in ('hardware.json', 'native_client.ini', 'history.json',
                            'battery.json', 'native_prefs.json')
                if os.path.isfile(os.path.join(DATA, f))]
    check(len(migrated) == 5, '旧配置迁移到数据目录', migrated)

    after = set(os.listdir(INSTALL))
    check(before == after, '安装目录保持只读（无运行时写入）',
          sorted(after - before))

    print('=== 3. worker 子命令（真实硬件只读）===', flush=True)
    out = os.path.join(DATA, 'rgb_out.json')
    env2 = os.environ.copy()
    env2['WB_DATA_DIR'] = DATA
    env2['WB_INSTANCE_KEY'] = 'SetupVerify'
    env2['WB_WORKER_OUT'] = out
    r = run([EXE, '--worker', 'rgb', json.dumps({'action': 'status'})],
            timeout=40, env=env2)
    check(r.returncode == 0, 'rgb worker 退出码 0', r.returncode)
    check(os.path.isfile(out), 'worker 结果回传成功')
    d = json.load(open(out, encoding='utf-8'))
    check(d.get('ok') is True, 'ARGB 控制器应答 ok',
          '%d 路排针' % len(d.get('zones') or []))

    print('=== 4. 卸载 ===', flush=True)
    # 等冒烟进程与子 worker 完全释放 EXE 句柄；WMI 重采集线程收尾稍慢
    time.sleep(4)
    unins = os.path.join(INSTALL, 'unins000.exe')
    unins_log = os.path.join(TMP, 'uninstall.log')
    r = run([unins, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
             '/LOG=' + unins_log], timeout=180)
    check(r.returncode == 0, '卸载程序退出码 0', r.returncode)
    # 只等主 EXE 被删除（目录可能因卸载程序自身文件短暂残留属正常）
    for _ in range(24):
        if not os.path.isfile(EXE):
            break
        time.sleep(0.5)
    left = os.listdir(INSTALL) if os.path.isdir(INSTALL) else []
    check(not os.path.isfile(EXE), '主程序文件已被卸载', left[:6])
    check(os.path.isdir(DATA), '个人配置目录被保留（符合说明）')

    print('\nALL VERIFICATION PASSED', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('\nVERIFICATION FAILED:', type(e).__name__, e, flush=True)
        sys.exit(1)
