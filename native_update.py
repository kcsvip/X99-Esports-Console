# -*- coding: utf-8 -*-
"""X99电竞控制台 · GitHub Release 自动检测更新（纯标准库，零 Qt 依赖）。

只做四件事：读最新 Release、比较版本、挑选安装包、下载资产。
网络调用一律由界面层的后台线程发起，绝不阻塞 UI；
请求只读取公开的 Release 元数据，不上传任何本机硬件 / 配置数据。
"""
import json
import os
import re
import ssl
import urllib.error
import urllib.request

# ---------------------------------------------------------------------------
# 单一事实来源：版本号、作者、仓库地址。构建脚本与界面都从这里读。
# ---------------------------------------------------------------------------
APP_VERSION = '1.0.2'
APP_AUTHOR = 'Kcs'
REPO_OWNER = 'kcsvip'
REPO_NAME = 'X99-Esports-Console'
REPO_URL = 'https://github.com/%s/%s' % (REPO_OWNER, REPO_NAME)
RELEASES_URL = REPO_URL + '/releases'
API_LATEST = ('https://api.github.com/repos/%s/%s/releases/latest'
              % (REPO_OWNER, REPO_NAME))
DONATE_FILE = 'donate.jpg'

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


if __name__ == '__main__':
    import pprint
    pprint.pprint(fetch_latest())
