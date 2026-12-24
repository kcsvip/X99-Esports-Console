# -*- coding: utf-8 -*-
"""旧「X99控制台」目录整合到 SYSTEM CONTROL 的一次性迁移。

背景：历史版本把温度数据源（X99硬件监控.exe + LibreHardwareMonitor）放在
%LOCALAPPDATA%\\X99控制台\\hwmon\\，控制台自己也有一套 DATA_ROOT=%LOCALAPPDATA%\\SYSTEM CONTROL。
v1.0.6 起数据源统一收拢到 SYSTEM CONTROL：守护程序部署到 DATA_ROOT\\hwmon\\，
它会在父目录建 data\\ 写 hwmon.json，因此温度数据与配置全部在同一目录。

本模块负责升级时的一次性整合（可重复调用，靠标记文件防重复）：
  1. 检测旧的 X99控制台 目录是否存在；
  2. 结束仍在旧目录运行的 X99硬件监控.exe（守护程序是全局单实例，必须先停）；
  3. 把旧 data 下的用户配置（ARGB / 风扇 / 场景等 json）备份到 DATA_ROOT\\data\\legacy\\；
  4. 确保新目录的守护程序已部署；
  5. 将计划任务「X99控制台-硬件监控」改名为「SYSTEM CONTROL-硬件监控」并指向新 exe；
  6. 把整个旧目录移到回收站（可恢复，不直接删除）；
  7. 写标记文件，避免下次重复执行。

公开函数：status() / run(force=False) / is_done()。
零 Qt 依赖，安装包与客户端都可调用。
"""
import os
import json
import time
import shutil
import datetime

import native_core as core

TASK_OLD = core.HWMON_TASK_OLD
TASK_NEW = core.HWMON_TASK
FLAG_NAME = 'legacy-migration.json'
BACKUP_DIR = os.path.join(core.HW_DATA, 'legacy')
# 旧 data 里值得留档的用户配置（其余为自动生成，可弃）
KEEP_FILES = ('config.json', 'scenes.json', 'fan_profile.json',
              'keyboard.json', 'mouse.json', 'automation.json',
              'bench.json', 'hwmon.json', 'hwmon_tree.txt')


def _flag_path():
    return os.path.join(core.DATA_ROOT, FLAG_NAME)


def is_done():
    flag = _flag_path()
    if not os.path.isfile(flag):
        return False
    try:
        return bool((json.load(open(flag, encoding='utf-8')) or {}).get('done'))
    except Exception:
        return False


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def _retire_old_task():
    """删除历史任务名（若存在）。

    新任务的注册统一交给 core.install_daemon_task（RunLevel=Highest、
    AtLogOn+20s、IgnoreNew 多实例策略），避免迁移与运行时各写一套任务定义
    导致两边配置分叉——这正是重装后「任务不存在、守护被普通权限拉起」的来源。
    """
    script = (
        "$r = @{'old'=0;'deleted'=$false;'error'=''}; "
        "try { $t = Get-ScheduledTask -TaskName %s -ErrorAction SilentlyContinue; "
        "  if ($t) { $r.old = 1; "
        "    Unregister-ScheduledTask -TaskName %s -Confirm:$false -ErrorAction Stop; "
        "    $r.deleted = $true } "
        "} catch { $r.error = $_.Exception.Message }; "
        "$r | ConvertTo-Json -Compress"
        % (_ps_quote(TASK_OLD), _ps_quote(TASK_OLD))
    )
    try:
        return core.ps_run(script, timeout=45)
    except Exception as e:
        return {'error': '删除旧计划任务异常: %r' % e}


def _stop_legacy_processes():
    """结束所有 X99硬件监控.exe 实例，释放全局单实例锁。

    守护程序的锁是全局的（不按目录），只要有任何路径的实例在跑，新部署的
    守护程序就会「已有实例在跑，本进程退出」。因此整合时必须清掉全部实例，
    随后由本模块统一拉起新目录的那一个。
    """
    script = (
        "$killed = @(); "
        "Get-CimInstance Win32_Process -Filter \"name='X99硬件监控.exe'\" | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
        "-ErrorAction SilentlyContinue; $killed += $_.ProcessId }; "
        "@{'killed'=$killed} | ConvertTo-Json -Compress"
    )
    try:
        r = core.ps_run(script, timeout=25)
        killed = r.get('killed') or []
        return killed if isinstance(killed, list) else [killed]
    except Exception as e:
        core.log('结束旧守护程序失败: %r' % e)
        return []


def _backup_config():
    """把旧 data 下的用户配置留档到 DATA_ROOT\\data\\legacy\\（不覆盖新配置）。"""
    src = core.LEGACY_DATA
    if not os.path.isdir(src):
        return []
    os.makedirs(BACKUP_DIR, exist_ok=True)
    saved = []
    for name in KEEP_FILES:
        s = os.path.join(src, name)
        d = os.path.join(BACKUP_DIR, name)
        try:
            if os.path.isfile(s) and not os.path.exists(d):
                shutil.copy2(s, d)
                saved.append(name)
        except Exception as e:
            core.log('备份旧配置 %s 失败: %r' % (name, e))
    return saved


def _to_recycle_bin(path):
    """把目录移到回收站（可恢复），不直接删除。"""
    if not os.path.isdir(path):
        return {'ok': True, 'skipped': True}
    script = (
        "Add-Type -AssemblyName Microsoft.VisualBasic; "
        "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory(%s, "
        "'OnlyErrorDialogs', 'SendToRecycleBin'); "
        "@{'exists'=(Test-Path -LiteralPath %s)} | ConvertTo-Json -Compress"
        % (_ps_quote(path), _ps_quote(path))
    )
    try:
        r = core.ps_run(script, timeout=60)
        ok = not bool(r.get('exists'))
        return {'ok': ok, 'error': '' if ok else '回收站操作后目录仍存在'}
    except Exception as e:
        return {'ok': False, 'error': '移到回收站异常: %r' % e}


def status():
    return {
        'legacyRoot': core.LEGACY_ROOT,
        'legacyExists': os.path.isdir(core.LEGACY_ROOT),
        'done': is_done(),
        'newDaemon': os.path.isfile(
            os.path.join(core.DATA_ROOT, 'hwmon', 'X99硬件监控.exe')),
        'newData': os.path.isdir(core.HW_DATA),
    }


def run(force=False):
    """执行一次性整合；返回每步结果。重复调用在未完成时安全重试。"""
    if os.environ.get('WB_SKIP_MIGRATE', '') == '1':
        return {'ok': True, 'skipped': True, 'reason': '验收环境跳过', 'status': status()}
    if is_done() and not force:
        return {'ok': True, 'skipped': True, 'reason': '已完成', 'status': status()}

    result = {'ok': False, 'steps': {}, 'status': status()}
    try:
        # 1. 结束旧守护程序（单实例锁）
        killed = _stop_legacy_processes()
        result['steps']['stopped'] = killed
        core.log('旧目录整合：结束旧守护程序 %s' % (killed or '（无）'))

        # 2. 备份旧用户配置
        saved = _backup_config()
        result['steps']['backedUp'] = saved
        core.log('旧目录整合：备份配置 %s' % (saved or '（无）'))

        # 3. 确保新目录守护程序已部署
        dep = core.ensure_hwmon_deployed()
        result['steps']['deploy'] = dep
        if not dep.get('ok'):
            result['error'] = '新目录守护程序部署失败: %s' % dep.get('error')
            return result

        # 4. 立即拉起新目录的守护程序（旧进程已停，全局单实例锁已释放），
        #    否则要等下次登录计划任务才启动，期间温度读数会断。
        started = core.start_hwmon_daemon()
        result['steps']['start'] = started
        core.log('旧目录整合：启动新守护程序 %s' % started)

        # 5. 计划任务改名并指向新 exe（必须先成功，才动旧目录）
        try:
            task = _retire_old_task()
            inst = core.install_daemon_task(elevate=True)
            task['new'] = 1 if inst.get('ok') else 0
            task['created'] = bool(inst.get('ok'))
            if not inst.get('ok'):
                task['error'] = (str(task.get('error') or '') +
                                 ' new: ' + str(inst.get('error') or '')).strip()
        except Exception as e:
            task = {'error': '计划任务操作异常: %r' % e}
        result['steps']['task'] = task
        core.log('旧目录整合：计划任务 %s' % task)
        if not task.get('created'):
            # 任务没改成功时保留旧目录，下次启动可完整重试。
            # 新数据源已部署并启动，温度不受影响；只是旧任务仍指向旧 exe。
            result['error'] = '计划任务改名失败，保留旧目录以便重试: %s' % task.get('error')
            return result

        # 6. 计划任务已确保成功后，旧目录移到回收站
        moved = _to_recycle_bin(core.LEGACY_ROOT)
        result['steps']['recycle'] = moved
        core.log('旧目录整合：旧目录移到回收站 %s' % moved)
        if not moved.get('ok'):
            # 旧目录没能移走（如被占用）也视为成功：任务已改、新数据源在跑。
            # 旧目录残留无害，下次以 legacyExists 再触发时也只会重复备份。
            result['error'] = '计划任务已改，但旧目录未移入回收站: %s' % moved.get('error')

        result['ok'] = True

        # 6. 写完成标记
        flag = {
            'done': True,
            'at': datetime.datetime.now().isoformat(timespec='seconds'),
            'version': getattr(core, 'APP_VERSION', ''),
            'steps': result['steps'],
        }
        core.write_json(_flag_path(), flag)
        result['status'] = status()
        return result
    except Exception as e:
        result['error'] = '整合异常: %r' % e
        core.log('旧目录整合异常: %r' % e)
        return result
