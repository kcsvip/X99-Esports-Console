# -*- coding: utf-8 -*-
"""硬件档案自动重采集。

旧的 hardware.json 是一次性快照：只有首次安装时复制，之后永不更新，
换 CPU / 内存 / 显卡后档案页仍显示旧型号。这里通过 WMI 实时重新读取
本机硬件，与现有档案做「硬件指纹」比对，只在真正换件时更新档案。

设计原则：
- 只覆盖可自动检测的字段；sensors / source / profileName / power 等
  由硬件监控或用户自定义的内容保持原样。
- 指纹只包含「换件」相关字段，驱动版本、分辨率、开机时间等变化
  不会误报为硬件变更。
- 采集全部在本地完成，不联网、不上传。
"""
import datetime
import json
import os
import re
import time

import native_core as core

# 这些字段会由 WMI 重新采集并覆盖旧档案
DETECTED_KEYS = ('host', 'user', 'os', 'cpu', 'motherboard',
                 'gpu', 'memory', 'storage', 'network', 'audio')

# 指纹字段：只有这些项目变化才算「换硬件」
_SIG_FIELDS = {
    'cpu': ('name', 'vendor', 'cores', 'threads', 'socket'),
    'motherboard': ('manufacturer', 'model', 'version'),
    'memory': ('totalGB', 'speed', 'type'),
    'gpu': ('name', 'vramGB'),
}

PS_COLLECT = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
function S($v) { if ($null -eq $v) { return '' }; return ([string]$v).Trim() }
function N($v, $def) { try { if ($null -eq $v) { return $def }; return [double]$v } catch { return $def } }

$cpu = Get-CimInstance Win32_Processor | Sort-Object DeviceID | Select-Object -First 1
$mb  = Get-CimInstance Win32_BaseBoard | Select-Object -First 1
$cs  = Get-CimInstance Win32_ComputerSystem | Select-Object -First 1
$os  = Get-CimInstance Win32_OperatingSystem | Select-Object -First 1

$vcs = @(Get-CimInstance Win32_VideoController | Where-Object { (S $_.Name) -ne '' })
$vc  = $vcs | Where-Object { (N $_.AdapterRAM 0) -gt 0 } | Select-Object -First 1
if (-not $vc) { $vc = $vcs | Select-Object -First 1 }
$secondary = @($vcs | Where-Object { $vc -and $_.DeviceID -ne $vc.DeviceID } |
              ForEach-Object { S $_.Name } | Where-Object { $_ -ne '' }) -join ', '

$memRaw = @(Get-CimInstance Win32_PhysicalMemory | Sort-Object Tag)
$modules = @($memRaw | ForEach-Object {
  [pscustomobject]@{
    manufacturer = S $_.Manufacturer
    part         = S $_.PartNumber
    capacityGB   = [int][math]::Round((N $_.Capacity 0) / 1GB, 0)
    speed        = [int](N $_.Speed 0)
  }
})
$memTypeMap = @{ 20='DDR'; 21='DDR2'; 24='DDR3'; 26='DDR4'; 27='LPDDR3'; 28='LPDDR4'; 30='DDR5' }
$memType = ''
$memSpeed = 0
if ($memRaw.Count -gt 0) {
  $m0 = $memRaw[0]
  $mt = [int](N $m0.MemoryType 0)
  if ($memTypeMap.ContainsKey($mt)) { $memType = $memTypeMap[$mt] }
  if ((N $m0.TotalWidth 0) -gt (N $m0.DataWidth 0)) { $memType = ($memType + ' ECC').Trim() }
  $memSpeed = [int](N $m0.Speed 0)
}

$disks = @(Get-CimInstance Win32_DiskDrive | ForEach-Object {
  $media = S $_.MediaType
  $diskName = S $_.Model
  $dtype = if ($media -match 'SSD|Solid' -or $diskName -match 'SSD|NVMe') { 'SSD' } else { 'HDD' }
  [pscustomobject]@{
    name       = $diskName
    type       = $dtype
    capacityGB = [int][math]::Round((N $_.Size 0) / 1GB, 0)
    health     = ''
  }
})

$nics = @(Get-CimInstance Win32_NetworkAdapter |
  Where-Object { (S $_.Name) -ne '' -and (S $_.AdapterType) -ne '' } |
  ForEach-Object {
    $sp = N $_.Speed 0
    # 未连接网卡的 Speed 常为 Int64 最大值，不能当成真实带宽
    if ($sp -le 0 -or $sp -ge 100GB) { $txt = '' }
    elseif ($sp -ge 1GB) { $txt = '{0} Gbps' -f [math]::Round($sp / 1GB, 0) }
    elseif ($sp -ge 1MB) { $txt = '{0} Mbps' -f [math]::Round($sp / 1MB, 0) }
    else { $txt = '{0} bps' -f [math]::Round($sp, 0) }
    [pscustomobject]@{
      name   = S $_.Name
      speed  = $txt
      status = if ($_.NetEnabled) { '已连接' } else { '未连接' }
    }
  })

$audioDev = Get-CimInstance Win32_SoundDevice |
  Where-Object { (S $_.Name) -ne '' } | Select-Object -First 1
$resolution = ''
if ($vc -and (N $vc.CurrentHorizontalResolution 0) -gt 0) {
  $resolution = '{0} x {1}' -f [int](N $vc.CurrentHorizontalResolution 0), [int](N $vc.CurrentVerticalResolution 0)
}

$totalBytes = N $cs.TotalPhysicalMemory 0
@{
  host = S $env:COMPUTERNAME
  user = S $env:USERNAME
  os = @{
    caption      = S $os.Caption
    version      = S $os.Version
    architecture = if ([Environment]::Is64BitOperatingSystem) { '64 位' } else { '32 位' }
    build        = S $os.BuildNumber
    lastBoot     = S $os.LastBootUpTime
  }
  cpu = @{
    name      = S $cpu.Name
    vendor    = S $cpu.Manufacturer
    cores     = [int](N $cpu.NumberOfCores 0)
    threads   = [int](N $cpu.NumberOfLogicalProcessors 0)
    baseClock = [double][math]::Round((N $cpu.MaxClockSpeed 0) / 1000, 2)
    socket    = S $cpu.SocketDesignation
  }
  motherboard = @{
    manufacturer = S $mb.Manufacturer
    model        = S $mb.Product
    version      = S $mb.Version
  }
  gpu = @{
    name       = S $vc.Name
    vramGB     = [int][math]::Round((N $vc.AdapterRAM 0) / 1GB, 0)
    driver     = S $vc.DriverVersion
    resolution = $resolution
    secondary  = $secondary
  }
  memory = @{
    totalBytes = [double]$totalBytes
    totalGB    = [int][math]::Round($totalBytes / 1GB, 0)
    speed      = $memSpeed
    type       = $memType
    modules    = $modules
  }
  storage = $disks
  network = $nics
  audio   = S $audioDev.Name
} | ConvertTo-Json -Compress -Depth 6
'''


def _norm(v):
    """把 WMI 返回值规范成可比较的字符串。"""
    if v is None:
        return ''
    if isinstance(v, float) and abs(v - round(v)) < 0.01:
        return str(int(round(v)))
    return str(v).strip()


def _norm_tree(v):
    if isinstance(v, dict):
        return {str(k): _norm_tree(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_norm_tree(x) for x in v]
    return _norm(v)


def collect(timeout=30):
    """实时读取本机硬件，返回规范化后的 dict。"""
    raw = core.ps_run(PS_COLLECT, timeout=timeout)
    if not isinstance(raw, dict):
        raise RuntimeError('硬件采集结果格式异常')
    return {key: _norm_tree(raw.get(key)) for key in DETECTED_KEYS
            if raw.get(key) not in (None, '', {}, [])}


def _module_sig(mods):
    return '|'.join('%s/%s/%s' % (_norm(m.get('part')),
                                  _norm(m.get('capacityGB')),
                                  _norm(m.get('speed')))
                    for m in (mods or []))


def _list_sig(items, fields):
    return '|'.join('/'.join(_norm(x.get(f)) for f in fields)
                    for x in (items or []))


def signature(data):
    """只取「换件」相关字段，避免驱动/分辨率/开机时间变化误报。"""
    d = data or {}
    base = {}
    for key, fields in _SIG_FIELDS.items():
        sec = d.get(key) or {}
        base[key] = tuple(_norm(sec.get(f)) for f in fields)
    base['memory_modules'] = _module_sig((d.get('memory') or {}).get('modules'))
    # 排序后再算指纹：磁盘 / 网卡的枚举顺序变化不算硬件变更
    base['storage'] = _list_sig(
        sorted(d.get('storage') or [], key=lambda x: _norm(x.get('name'))),
        ('name', 'capacityGB'))
    base['network'] = _list_sig(
        sorted(d.get('network') or [], key=lambda x: _norm(x.get('name'))),
        ('name',))
    base['audio'] = _norm(d.get('audio'))
    base['host'] = _norm(d.get('host'))
    return json.dumps(base, ensure_ascii=False, sort_keys=True, default=str)


def describe_changes(old, new):
    """生成给人看的变更列表，例如「CPU：旧型号 → 新型号」。"""
    o, n = old or {}, new or {}
    diffs = []

    def add(label, before, after):
        before, after = _norm(before), _norm(after)
        if before != after:
            diffs.append('%s：%s → %s' % (label, before or '—', after or '—'))

    add('CPU', (o.get('cpu') or {}).get('name'), (n.get('cpu') or {}).get('name'))
    oc, nc = (o.get('cpu') or {}), (n.get('cpu') or {})
    if (_norm(oc.get('cores')) != _norm(nc.get('cores')) or
            _norm(oc.get('threads')) != _norm(nc.get('threads'))):
        diffs.append('CPU 核心/线程：%s核%s线程 → %s核%s线程' % (
            oc.get('cores') or '?', oc.get('threads') or '?',
            nc.get('cores') or '?', nc.get('threads') or '?'))
    add('主板', (o.get('motherboard') or {}).get('model'),
        (n.get('motherboard') or {}).get('model'))
    om, nm = (o.get('memory') or {}), (n.get('memory') or {})
    add('内存容量', om.get('totalGB'), nm.get('totalGB'))
    add('内存类型', om.get('type'), nm.get('type'))
    if _module_sig(om.get('modules')) != _module_sig(nm.get('modules')):
        diffs.append('内存条：%s 条 → %s 条' % (
            len(om.get('modules') or []), len(nm.get('modules') or [])))
    add('显卡', (o.get('gpu') or {}).get('name'), (n.get('gpu') or {}).get('name'))
    if _list_sig(sorted(o.get('storage') or [], key=lambda x: _norm(x.get('name'))),
                 ('name', 'capacityGB')) != \
            _list_sig(sorted(n.get('storage') or [], key=lambda x: _norm(x.get('name'))),
                      ('name', 'capacityGB')):
        diffs.append('存储：%s → %s' % (
            ', '.join(str(x.get('name')) for x in (o.get('storage') or [])) or '无',
            ', '.join(str(x.get('name')) for x in (n.get('storage') or [])) or '无'))
    if _list_sig(sorted(o.get('network') or [], key=lambda x: _norm(x.get('name'))),
                 ('name',)) != \
            _list_sig(sorted(n.get('network') or [], key=lambda x: _norm(x.get('name'))),
                      ('name',)):
        diffs.append('网卡：%s → %s' % (
            ', '.join(str(x.get('name')) for x in (o.get('network') or [])) or '无',
            ', '.join(str(x.get('name')) for x in (n.get('network') or [])) or '无'))
    add('音频', o.get('audio'), n.get('audio'))
    add('主机名', o.get('host'), n.get('host'))
    return diffs


def _disk_key(s):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]', '', _norm((s or {}).get('name')).lower())


def _disk_match(old, new):
    """WMI 会把「TXRUI X750 512GB SSD」报成「TXRUI X750 512GB」，需模糊匹配。"""
    a, b = _disk_key(old), _disk_key(new)
    return bool(a and b and (a in b or b in a))


def merge(base, detected):
    """只更新可检测字段，保留 sensors / source / profileName / power 等。"""
    out = dict(base or {})
    old_mem = base.get('memory') or {}
    for key in DETECTED_KEYS:
        val = (detected or {}).get(key)
        if val in (None, '', {}, []):
            continue
        if key == 'cpu':
            nc = dict(val)
            oc = base.get('cpu') or {}
            # 同型号 CPU 保留档案里的人工基准频率，避免 2.4 → 2 的显示跳变
            if _norm(oc.get('name')) == _norm(nc.get('name')) and _norm(oc.get('baseClock')):
                nc['baseClock'] = oc['baseClock']
            out[key] = nc
        elif key == 'memory':
            nm = dict(val)
            # 人工标注的「DDR3 ECC REG」比 WMI 的「DDR3 ECC」更精确，保留
            if _norm(old_mem.get('type')):
                nm['type'] = old_mem.get('type')
            old_mods = old_mem.get('modules') or []
            for i, m in enumerate(nm.get('modules') or []):
                if i < len(old_mods) and \
                        _norm(old_mods[i].get('part')) == _norm(m.get('part')):
                    for f in ('capacityGB', 'speed'):
                        if not _norm(m.get(f)) and _norm(old_mods[i].get(f)):
                            m[f] = old_mods[i][f]
            out[key] = nm
        elif key == 'storage':
            old_disks = base.get('storage') or []
            merged = []
            for s in val:
                row = dict(s)
                prev = next((d for d in old_disks if _disk_match(d, row)), None)
                if prev:
                    # 标称容量 / SSD 类型 / 健康度比 WMI 的原始值更可读
                    for f in ('name', 'type', 'capacityGB', 'health'):
                        if _norm(prev.get(f)):
                            row[f] = prev[f]
                merged.append(row)
            out[key] = merged
        else:
            out[key] = val
    out['lastDetected'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    return out


def refresh(path=None, timeout=30, write=True):
    """采集 → 比对 → （可选）写回档案。

    返回 dict：ok / changed / diff / data / error
    """
    path = path or core.F_HARDWARE
    detected = None
    err = None
    for attempt in range(2):
        try:
            detected = collect(timeout=timeout)
            break
        except Exception as e:
            err = e
            if attempt == 0:
                time.sleep(1.5)      # 启动高峰偶发 PowerShell 超时，重试一次
    if detected is None:
        core.log('硬件重采集失败: %s' % err)
        return {'ok': False, 'changed': False, 'diff': [],
                'error': str(err), 'data': None}
    old = core.read_json(path, {}) or {}
    # 先合并再比对：人工标注的容量 / 类型 / 健康度不被 WMI 原始值误报为变更
    merged = merge(old, detected)
    changed = signature(old) != signature(merged)
    diff = describe_changes(old, merged) if changed else []
    result = {'ok': True, 'changed': changed, 'diff': diff,
              'data': merged, 'error': ''}
    if changed and write:
        if core.write_json(path, merged):
            core.log('硬件档案已更新：%s' % '；'.join(diff))
        else:
            result['ok'] = False
            result['error'] = '写入硬件档案失败'
    return result


if __name__ == '__main__':
    print(json.dumps(refresh(write=False), ensure_ascii=False, indent=2))
