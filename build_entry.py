# -*- coding: utf-8 -*-
"""SYSTEM CONTROL 安装版统一入口（PyInstaller 打包专用）。

一个 exe 承担两种角色：
  * 无参数       -> 启动 Qt 主窗口
  * --worker X   -> 运行 rgb / live_rgb / peripherals 三个守护模块

安装版没有独立的 Python 解释器，因此三个原本靠 `python xxx.py` 启动的
worker 改为同一份 exe 的子命令，避免捆绑多份运行时。
"""
import os
import sys
import time
import traceback


class _NullWriter:
    def write(self, *a):
        return None

    def flush(self):
        return None

    def isatty(self):
        return False


def _prepare_streams():
    """GUI 子系统程序没有控制台：把 stdout 接到回传文件或哑对象。"""
    out = os.environ.get('WB_WORKER_OUT')
    if out:
        try:
            sys.stdout = open(out, 'w', encoding='utf-8', buffering=1)
        except Exception:
            sys.stdout = _NullWriter()
    elif sys.stdout is None:
        sys.stdout = _NullWriter()
    if sys.stderr is None:
        sys.stderr = _NullWriter()


def _worker_error(name, text):
    """GUI 子系统没有控制台，worker 异常落盘便于排查。"""
    try:
        d = (os.environ.get('WB_DATA_DIR') or
             os.path.dirname(os.path.abspath(sys.executable)))
        with open(os.path.join(d, 'worker_error.log'), 'a', encoding='utf-8') as f:
            f.write('[%s] %s\n%s\n' % (time.strftime('%H:%M:%S'), name, text))
    except Exception:
        pass


def _worker(name, rest):
    _prepare_streams()
    sys.argv = [name + '.py'] + rest
    import importlib
    try:
        mod = importlib.import_module(name)
        if not hasattr(mod, 'main'):
            raise RuntimeError('worker 模块缺少 main(): %s' % name)
        mod.main()
    except SystemExit:
        raise
    except Exception:
        _worker_error(name, traceback.format_exc())
        raise
    return 0


def main():
    try:
        if len(sys.argv) >= 3 and sys.argv[1] == '--worker':
            return _worker(sys.argv[2], sys.argv[3:])
        import native_client
        return native_client.main()
    except SystemExit as e:
        try:
            return int(e.code or 0)
        except Exception:
            return 0
    except Exception:
        try:
            sys.stderr.write(traceback.format_exc())
            sys.stderr.flush()
        except Exception:
            pass
        return 1


if __name__ == '__main__':
    rc = main()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(int(rc or 0))
