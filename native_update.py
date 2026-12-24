# -*- coding: utf-8 -*-
"""X99电竞控制台 · GitHub 社区接口（纯标准库，零 Qt 依赖）。

读最新 Release、比较版本、挑选/下载安装包，以及拉取公开捐赠名单、
构造问题反馈链接与诊断文本。网络调用一律由界面层的后台线程发起，
绝不阻塞 UI；请求只读取公开内容，不上传任何本机硬件 / 配置数据。
"""
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------------------
# 单一事实来源：版本号、作者、仓库地址。构建脚本与界面都从这里读。
# ---------------------------------------------------------------------------
APP_VERSION = '1.0.11'
APP_AUTHOR = 'Kcs'
REPO_OWNER = 'kcsvip'
REPO_NAME = 'X99-Esports-Console'
REPO_URL = 'https://github.com/%s/%s' % (REPO_OWNER, REPO_NAME)
RELEASES_URL = REPO_URL + '/releases'
API_LATEST = ('https://api.github.com/repos/%s/%s/releases/latest'
              % (REPO_OWNER, REPO_NAME))
DONATE_FILE = 'donate.jpg'

# --- 开源社区：问题反馈 / 捐赠名单 -------------------------------------------
ISSUES_URL = REPO_URL + '/issues'
NEW_ISSUE_URL = ISSUES_URL + '/new'
DONORS_DOC = 'docs/DONORS.md'
DONORS_URL = '%s/blob/main/%s' % (REPO_URL, DONORS_DOC)
DONORS_RAW_URL = ('https://raw.githubusercontent.com/%s/%s/main/%s'
                  % (REPO_OWNER, REPO_NAME, DONORS_DOC))
DONORS_JOIN_URL = NEW_ISSUE_URL + '?template=donation.md'

_UA = 'X99-Esports-Console/%s (+%s)' % (APP_VERSION, REPO_URL)


def parse_version(text):
    """从 'v1.2.3' / 'X99 控制台 v1.7.0' 之类的 tag 里取出数字元组。"""
    m = re.search(r'(\d+(?:\.\d+)+)', str(text or ''))
    if not m:
        return (0,)
    return tuple(int(x) for x in m.group(1).split('.'))


def compare_versions(a, b):
    """a > b 返回 1，a < b 返回 -1，相等返回 0。"""
    va, vb = parse_version(a), parse_version(b)
    n = max(len(va), len(vb))
    va += (0,) * (n - len(va))
    vb += (0,) * (n - len(vb))
    return (va > vb) - (va < vb)


def _http(url, timeout):
    req = urllib.request.Request(url, headers={
        'User-Agent': _UA,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
    })
    ctx = ssl.create_default_context()
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def fetch_latest(timeout=8):
    """查询最新 Release。任何失败都转成 {'ok': False, 'error': ...}，不抛异常。"""
    try:
        with _http(API_LATEST, timeout) as r:
            d = json.loads(r.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {'ok': False, 'error': '仓库还没有发布版本',
                    'no_release': True, 'current': APP_VERSION}
        if e.code == 403:
            return {'ok': False, 'error': 'GitHub API 频率受限，请稍后再试',
                    'current': APP_VERSION}
        return {'ok': False, 'error': 'GitHub 返回 HTTP %s' % e.code,
                'current': APP_VERSION}
    except Exception as e:
        return {'ok': False, 'error': '无法连接 GitHub：%s' % e,
                'current': APP_VERSION}

    tag = str(d.get('tag_name') or '')
    ver = str(d.get('tag_name') or d.get('name') or '')
    assets = []
    for a in (d.get('assets') or []):
        url = a.get('browser_download_url')
        if not url:
            continue
        assets.append({'name': str(a.get('name') or 'update.exe'),
                       'size': int(a.get('size') or 0),
                       'url': url})
    body = str(d.get('body') or '').strip()
    published = str(d.get('published_at') or '')[:10]
    return {
        'ok': True,
        'current': APP_VERSION,
        'tag': tag,
        'version': ver,
        'name': str(d.get('name') or tag or '新版本'),
        'body': body,
        'published': published,
        'html_url': str(d.get('html_url') or RELEASES_URL),
        'assets': assets,
        'installer': pick_installer(assets),
        'newer': compare_versions(ver, APP_VERSION) > 0,
    }


def pick_installer(assets):
    """优先安装包，其次免安装单文件版，最后任意 exe。"""
    def score(a):
        n = a['name'].lower()
        if not n.endswith('.exe'):
            return -1
        if 'setup' in n:
            return 3
        if 'system_control' in n:
            return 2
        return 1
    ranked = sorted((a for a in assets if score(a) > 0),
                    key=score, reverse=True)
    return ranked[0] if ranked else None


def human_size(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ''
    if n >= 1024 * 1024:
        return '%.1f MB' % (n / 1024 / 1024)
    if n >= 1024:
        return '%.0f KB' % (n / 1024)
    return '%d B' % int(n)


def download_asset(asset, dest_dir, progress=None, timeout=30, cancel=None):
    """把 Release 资产下载到 dest_dir；progress(0..100) / cancel() 可选。"""
    try:
        name = os.path.basename(str(asset.get('name') or 'update.exe'))
        if not name.lower().endswith(('.exe', '.zip', '.7z')):
            return {'ok': False, 'error': '不支持的文件类型'}
        os.makedirs(dest_dir, exist_ok=True)
        final = os.path.join(dest_dir, name)
        tmp = final + '.part'
        with _http(asset['url'], timeout) as r, open(tmp, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            done = 0
            while True:
                if cancel is not None and cancel():
                    raise RuntimeError('下载已取消')
                chunk = r.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(min(99, int(done * 100 / total)))
        if done <= 0:
            raise RuntimeError('下载内容为空')
        os.replace(tmp, final)
        if progress:
            progress(100)
        return {'ok': True, 'path': final, 'size': done}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def find_resource(filename, roots):
    """在若干候选目录里找随包资源（安装版 _MEIPASS / 源码目录 / 用户下载目录）。"""
    for r in roots:
        if not r:
            continue
        p = os.path.join(r, filename)
        if os.path.isfile(p):
            return p
    return ''


# ---------------------------------------------------------------------------
# 开源社区：捐赠名单（GitHub 仓库公开维护）与问题反馈
# ---------------------------------------------------------------------------
_DONORS_BLOCK = re.compile(
    r'<!--\s*DONORS:START\s*-->(.*?)<!--\s*DONORS:END\s*-->', re.S | re.I)


def parse_donors(text):
    """解析 DONORS.md 里标记区块的表格行 -> [{date, name, note}]。

    说明文字、表头与分隔行都会被跳过；格式容错，坏行不影响其它行。
    """
    m = _DONORS_BLOCK.search(str(text or ''))
    block = m.group(1) if m else ''
    out = []
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = [c.strip() for c in line.strip('|').split('|')]
        if len(cells) < 2:
            continue
        # 表头（日期/date）与 | --- | --- | 分隔行
        if re.match(r'^(日期|date)\b', cells[0], re.I):
            continue
        if all(not c or set(c) <= set('-: ') for c in cells):
            continue
        name = cells[1]
        if not name:
            continue
        out.append({'date': cells[0], 'name': name,
                    'note': cells[2] if len(cells) > 2 else ''})
    return out


def fetch_donors(timeout=8):
    """从 GitHub 拉取公开捐赠名单（只读，后台线程调用）。"""
    try:
        with _http(DONORS_RAW_URL, timeout) as r:
            text = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {'ok': False, 'error': '仓库还没有捐赠名单文件',
                    'entries': [], 'url': DONORS_URL}
        if e.code == 403:
            return {'ok': False, 'error': 'GitHub 访问频率受限，请稍后再试',
                    'entries': [], 'url': DONORS_URL}
        return {'ok': False, 'error': 'GitHub 返回 HTTP %s' % e.code,
                'entries': [], 'url': DONORS_URL}
    except Exception as e:
        return {'ok': False, 'error': '无法读取捐赠名单：%s' % e,
                'entries': [], 'url': DONORS_URL}
    entries = parse_donors(text)
    return {'ok': True, 'entries': entries, 'count': len(entries),
            'fetched': time.strftime('%Y-%m-%d %H:%M'), 'url': DONORS_URL}


def diagnostics(env=None):
    """生成可复制 / 可预填到 Issue 的诊断文本（不含主机名、用户名、路径）。"""
    e = env or {}
    lines = [
        'X99电竞控制台 · 诊断信息',
        '版本：v%s（%s，GPL-3.0）' % (APP_VERSION, APP_AUTHOR),
        '系统：%s' % (e.get('os') or 'Windows'),
        'Python：%s  ·  PySide6：%s' % (e.get('python') or '-',
                                       e.get('pyside') or '-'),
        '运行方式：%s' % (e.get('mode') or '-'),
        '数据源：%s' % (e.get('health') or '-'),
        'PawnIO：%s' % (e.get('pawnio') or '-'),
        '生成时间：%s' % time.strftime('%Y-%m-%d %H:%M:%S'),
    ]
    log = [str(x).strip() for x in (e.get('log') or []) if str(x).strip()]
    if log:
        lines.append('最近日志：')
        lines.extend('  ' + x[:180] for x in log[-8:])
    return '\n'.join(lines)


def feedback_url(env=None):
    """构造 GitHub 新建 Issue 链接，预填标题与环境诊断信息。

    只是生成 URL 交给浏览器打开，客户端不发送任何内容；是否提交由用户决定。
    """
    body = (
        '## 问题描述\n（请简述遇到的问题、出现频率）\n\n'
        '## 复现步骤\n1. \n2. \n\n'
        '## 预期 / 实际\n- 预期：\n- 实际：\n\n'
        '## 环境信息\n```\n%s\n```\n\n'
        '## 其他\n（截图、硬件型号、是否全新安装等；日志请自行脱敏）\n'
        % diagnostics(env))
    q = urllib.parse.urlencode({
        'title': '[问题] X99电竞控制台 v%s 反馈' % APP_VERSION,
        'body': body,
    })
    return NEW_ISSUE_URL + '?' + q


if __name__ == '__main__':
    import pprint
    pprint.pprint(fetch_latest())
