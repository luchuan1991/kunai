"""sol38 Step 运行器：把 notebook 导出的 Step*.py 作为普通脚本运行。

提供：
  - MPLBACKEND=Agg / KMP_DUPLICATE_LIB_OK 环境
  - builtins.display（缺 IPython 时退化为 print）
  - 把 packages/medml 注入 sys.path，保证 from zkey_algo... 可解析

用法：
  python run_step.py "Step1.1. 深度学习模型训练-3D.py"
"""

# -*- coding: utf-8 -*-
def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value
import os
import sys
import builtins

os.environ.setdefault('MPLBACKEND', 'Agg')
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

# 注入开源算法库路径
_MEDML = _KP('E:/kunai/packages/medml')
if _MEDML not in sys.path:
    sys.path.insert(0, _MEDML)

# 提供 display（notebook 环境）
try:
    from IPython.display import display as _ipy_display
except Exception:
    _ipy_display = None


def _display(*args, **kwargs):
    if _ipy_display is not None:
        try:
            _ipy_display(*args, **kwargs)
            return
        except Exception:
            pass
    for a in args:
        print(a)


builtins.display = _display
builtins.get_ipython = lambda *a, **k: None

if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('用法: python run_step.py "<Step脚本.py>"')
    script = sys.argv[1]
    code = open(script, encoding='utf-8').read()
    exec(compile(code, script, 'exec'), {'__name__': '__main__', '__file__': script})
