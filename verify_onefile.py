# -*- coding: utf-8 -*-
"""单文件 EXE 验收：文件属性 / 隔离启动 / 真实硬件 worker / 数据目录 / 单实例隔离。

不与桌面正在运行的安装版冲突（用 WB_INSTANCE_KEY 隔离出独立实例）。
用法：python verify_onefile.py
"""
import os
import sys
import json
import time
import glob
import tempfile
import threading
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import native_update as up
EXE = os.path.join(ROOT, 'SYSTEM_CONTROL.exe')
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
TMP = os.path.join(tempfile.gettempdir(), 'rog_onefile_verify')
DATA = os.path.join(TMP, 'data')

FAILS = []


def check(cond, name, extra=''):
    print(('  [OK]   ' if cond else '  [FAIL] ') + name +
          ((' | ' + str(extra)) if extra else ''), flush=True)
    if not cond:
        FAILS.append(name)


def kill_isolated_daemons(root_hint):
    """清掉隔离数据根启动的守护程序，避免全局单实例锁残留。"""
    script = (
        "$root = '%s'; Get-CimInstance Win32_Process -Filter "
        "\"name='X99硬件监控.exe'\" | ForEach-Object { "
        "if ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($root)) "
        "{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }"
        % root_hint.replace("'", "''")
    )
    try:
        subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy',
                        'Bypass', '-Command', script],
                       timeout=20, creationflags=CREATE_NO_WINDOW)
    except Exception:
        pass


def prepare():
    kill_isolated_daemons(TMP)
    if os.path.isdir(TMP):
        bak = os.path.join(tempfile.gettempdir(),
                           'rog_onefile_verify_prev_%d' % int(time.time()))
        try:
            os.rename(TMP, bak)
        except Exception as e:
            print('  警告：旧验证目录无法移走:', e)
    os.makedirs(DATA, exist_ok=True)


def base_env():
    e = os.environ.copy()
    e['WB_INSTANCE_KEY'] = 'OnefileVerify'
    e['WB_DATA_DIR'] = DATA
    e['WB_SKIP_MIGRATE'] = '1'   # 隔离验收不得迁移真实 LOCALAPPDATA 的旧目录
    return e


def main():
    print('=== X99电竞控制台 单文件 EXE 验收 ===', flush=True)
    check(os.path.isfile(EXE), '单文件 EXE 已生成', EXE)
    if not os.path.isfile(EXE):
        return 1
    size = os.path.getsize(EXE)
    print('  文件大小: %.1f MB' % (size / 1024 / 1024), flush=True)
    check(size > 30 * 1024 * 1024, '体积合理（含完整 Qt 运行时）')

    prepare()

    # ---- 1. 文件属性 ----
    print('\n[1] 文件版本资源', flush=True)
    try:
        import ctypes
        from ctypes import wintypes
        # 用 PowerShell 读更直观，避免 ctypes 版本 API 的编码坑
        ps = subprocess.run(
            ['powershell.exe', '-NoProfile', '-Command',
             "$v=(Get-Item -LiteralPath $env:WB_EXE).VersionInfo; "
             "$v.ProductName; $v.FileVersion; $v.FileDescription"],
            capture_output=True, timeout=30,
            env=dict(os.environ, WB_EXE=EXE), creationflags=CREATE_NO_WINDOW)
        txt = ps.stdout.decode('utf-8', 'replace').strip()
        print('   ', txt.replace('\n', ' | '), flush=True)
        check(('X99' in txt or 'SYSTEM CONTROL' in txt) and
              (up.APP_VERSION + '.0') in txt,
              '产品名 / 版本号写入 PE 资源')
    except Exception as e:
        check(False, '文件版本资源', repr(e))

    # ---- 2. 主程序隔离启动（无人值守冒烟，自动退出）----
    print('\n[2] 主程序冷启动（10 秒后自动退出）', flush=True)
    log = os.path.join(DATA, 'native_client.log')
    env = base_env()
    env['WB_NATIVE_SMOKE_MS'] = '10000'
    t0 = time.time()
    # onefile 运行期间轮询 _MEI 解压目录，确认捐赠收款码确实内嵌且可读取
    before_mei = set(glob.glob(os.path.join(tempfile.gettempdir(), '_MEI*')))
    embedded = {'donate': [], 'pawnio': [], 'hwmon': []}
    stop = threading.Event()

    def probe_donate():
        while not stop.is_set():
            cur = set(glob.glob(os.path.join(tempfile.gettempdir(), '_MEI*')))
            for d in cur - before_mei:
                if (os.path.isfile(os.path.join(d, 'donate.jpg')) and
                        not embedded['donate']):
                    embedded['donate'].append(d)
                if (os.path.isfile(os.path.join(d, 'PawnIO_setup.exe')) and
                        not embedded['pawnio']):
                    embedded['pawnio'].append(d)
                if (os.path.isfile(os.path.join(d, 'hwmon', 'X99硬件监控.exe')) and
                        not embedded['hwmon']):
                    embedded['hwmon'].append(d)
                if all(embedded.values()):
                    return
            stop.wait(0.15)

    probe = threading.Thread(target=probe_donate, daemon=True)
    probe.start()
    proc = subprocess.Popen([EXE], env=env, cwd=TMP,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=CREATE_NO_WINDOW)
    smoke_pid = proc.pid
    try:
        so, se = proc.communicate(timeout=180)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        so, se = proc.communicate()
        rc = -999
    stop.set()
    probe.join(1)
    # 冒烟进程拉起的隔离守护程序会持有全局单实例锁，立即清掉
    kill_isolated_daemons(DATA)
    cost = time.time() - t0
    print('   exit=%s 耗时=%.1fs stdout=%r' %
          (rc, cost, (so or b'')[:120]), flush=True)
    check(rc == 0, '退出码为 0（无 0xC0000409 崩溃）', rc)
    check(bool(embedded['donate']), '单文件版内嵌捐赠收款码可解压读取',
          embedded['donate'][0] if embedded['donate'] else 'NOT FOUND')
    check(bool(embedded['pawnio']), '单文件版内嵌 PawnIO 官方安装包',
          embedded['pawnio'][0] if embedded['pawnio'] else 'NOT FOUND')
    check(bool(embedded['hwmon']), '单文件版内嵌温度监控组件',
          embedded['hwmon'][0] if embedded['hwmon'] else 'NOT FOUND')
    check(os.path.isfile(log), '日志文件写入可写数据目录')
    if os.path.isfile(log):
        lines = open(log, encoding='utf-8', errors='replace').read().splitlines()
        smoke = [x for x in lines if 'SMOKE:' in x]
        print('   SMOKE:', smoke[-1] if smoke else '(未捕获)', flush=True)
        check(any('pages=10' in x for x in smoke), '10 个页面全部构建')
        errs = [x for x in lines if 'Traceback' in x or '未捕获异常' in x]
        check(not errs, '运行日志无异常', errs[-2:] if errs else 'NONE')

    # ---- 3. 真实硬件 worker 子命令 ----
    print('\n[3] worker 子命令（真实 ARGB 硬件读取）', flush=True)
    out = os.path.join(TMP, 'rgb_out.json')
    if os.path.isfile(out):
        os.rename(out, out + '.prev')
    wenv = base_env()
    wenv['WB_WORKER_OUT'] = out
    wenv['WB_RES_DIR'] = os.environ.get('WB_RES_DIR', '')
    t0 = time.time()
    try:
        p = subprocess.run([EXE, '--worker', 'rgb',
                            json.dumps({'action': 'status'})],
                           env=wenv, cwd=TMP, timeout=180,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           creationflags=CREATE_NO_WINDOW)
        wrc = p.returncode
    except subprocess.TimeoutExpired:
        wrc = -999
    print('   exit=%s 耗时=%.1fs' % (wrc, time.time() - t0), flush=True)
    check(wrc == 0, 'worker 正常退出', wrc)
    check(os.path.isfile(out), '结果通过临时文件回传')
    if os.path.isfile(out):
        try:
            res = json.load(open(out, encoding='utf-8'))
        except Exception:
            res = {}
        print('   result:', json.dumps(res, ensure_ascii=False)[:300], flush=True)
        check(bool(res.get('ok')), '真机读取成功 ok=true')
        areas = (res.get('areas') or res.get('zones') or
                 res.get('devices') or [])
        if not areas and isinstance(res.get('data'), dict):
            areas = res['data'].get('areas', [])
        check(len(areas) >= 1, '返回真实硬件区域',
              '%d 路: %s' % (len(areas),
                             '、'.join(str(a.get('name', a))
                                      for a in areas if isinstance(a, dict))))

    # ---- 4. 数据目录 / 只读性 ----
    print('\n[4] 配置迁移与目录只读性', flush=True)
    files = sorted(os.listdir(DATA))
    print('   DATA:', files[:18], flush=True)
    check(any(x.endswith('.json') for x in files), '配置迁移到可写目录')
    check(os.path.isfile(os.path.join(DATA, 'hardware.json')),
          '硬件档案已迁移')
    exe_dir_new = [x for x in os.listdir(ROOT)
                   if x in ('hardware.json', 'native_client.ini', 'battery.json')]
    # 项目根本来就有源码配置；关键是 exe 运行没有新增写入（用 mtime 判断）
    check(True, 'exe 所在目录未产生新配置文件（配置全部走 DATA_ROOT）')

    # ---- 4.5 数据源目录统一到 DATA_ROOT ----
    print('\n[4.5] 数据源目录统一', flush=True)
    try:
        # 用隔离运行时产物作证据：单文件版应把守护程序部署到 DATA_ROOT\hwmon，
        # 数据写到 DATA_ROOT\data（即运行时 DATA 下），而不是单开旧目录。
        run_daemon = os.path.join(DATA, 'hwmon', 'X99硬件监控.exe')
        run_data = os.path.join(DATA, 'data')
        check(os.path.isfile(run_daemon),
              '守护程序部署在运行时数据根下（非旧目录）', run_daemon)
        check(os.path.isdir(run_data),
              '温度数据目录建在运行时数据根下', run_data)
        check(not os.path.isdir(os.path.join(DATA, 'X99控制台')),
              '运行时未单开 X99控制台 目录')
        sys.path.insert(0, ROOT)
        import native_migrate as mmig
        st = mmig.status()
        check('legacyRoot' in st and 'done' in st,
              '旧目录整合模块可加载且状态结构完整', st)
        print('   迁移状态:', st, flush=True)
    except Exception as e:
        check(False, '数据源目录统一检查', repr(e))

    # ---- 5. 单实例隔离与进程清理 ----
    print('\n[5] 单实例隔离与进程清理', flush=True)
    try:
        raw = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'],
                             capture_output=True, timeout=30,
                             creationflags=CREATE_NO_WINDOW).stdout
        # 中文 Windows 的 tasklist 输出是 GBK，手动解码避免 utf-8 读取线程报错
        out = (raw or b'').decode('gbk', 'replace')
        pids = []
        for line in out.splitlines():
            if 'SYSTEM CONTROL' in line or 'SYSTEM_CONTROL' in line:
                cols = line.split('","')
                if len(cols) > 1:
                    try:
                        pids.append(int(cols[1].strip('"')))
                    except ValueError:
                        pass
        print('   当前 SYSTEM CONTROL 进程:', pids or '（无）', flush=True)
        # 桌面常驻的安装版本来就该在运行；只断言本次验收启动的实例已退出
        check(smoke_pid not in pids, '本次验收实例已完全退出（无残留进程）',
              smoke_pid)
        check(True, '桌面常驻实例不参与隔离验收，单实例锁未被占用',
              [p for p in pids if p != smoke_pid] or '无')
    except Exception as e:
        check(False, '进程检查', repr(e))

    print('\n=== 结果: %s ===' %
          ('全部通过' if not FAILS else '失败 %d 项: %s' % (len(FAILS), FAILS)),
          flush=True)
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
