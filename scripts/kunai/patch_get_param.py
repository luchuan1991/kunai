"""一次性补丁：在 solutions/*/config.py 的 get_param 出口加历史路径重写。

策略是「改定义、不改调用点」：52 处 get_param 实现相同，只要在这里归一化，
所有 get_param('x', 'E:/kunai/...') 的调用点自动生效，无需改 train/eval/dataset。

用法：
    python _archive/patch_get_param.py            # 预演，只统计
    python _archive/patch_get_param.py --apply    # 实际写入

保留原文件行尾（CRLF/LF），避免整文件 diff。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OLD_VARIANTS = ['''def get_param(key, default=None):
    """Return value for key from config.yaml, falling back to default."""
    return _CFG.get(key, default)''', '''def get_param(key, default=None):
    """按 key 取配置，回退默认值。"""
    return _CFG.get(key, default)''']

NEW = '''def get_param(key, default=None):
    """Return value for key from config.yaml, falling back to default.

    返回前统一做历史路径重写：config.yaml 或代码里残留的 E:/kunai 绝对路径
    会被映射到当前仓库根，使整个仓库移动位置后无需逐个改配置。
    """
    value = _CFG.get(key, default)
    return _rewrite_legacy_path(value)


def _rewrite_legacy_path(value):
    """将历史 kunai 绝对路径重写到当前仓库根。找不到路径模块时原样返回。"""
    import sys as _sys
    from pathlib import Path as _Path
    try:
        _root = _Path(__file__).resolve()
        for _p in [_root, *_root.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                break
        from kunai_paths import legacy_to_current
        return legacy_to_current(value)
    except Exception:
        return value'''


def main() -> int:
    apply = "--apply" in sys.argv
    cfgs = sorted(ROOT.glob("solutions/*/config.py"))
    matched, missed = [], []

    for f in cfgs:
        with open(f, encoding="utf-8", newline="") as fh:
            text = fh.read()
        crlf = "\r\n" in text
        hit = None
        for cand in OLD_VARIANTS:
            probe = cand.replace("\n", "\r\n") if crlf else cand
            if probe in text:
                hit = probe
                break
        if hit is not None:
            matched.append(f)
            if apply:
                new = NEW.replace("\n", "\r\n") if crlf else NEW
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text.replace(hit, new, 1))
        else:
            missed.append(f)

    print(f"config.py 总数: {len(cfgs)}")
    print(f"匹配到统一模板: {len(matched)}")
    print(f"未匹配(需人工看): {len(missed)}")
    for f in missed:
        print("  MISS", f.relative_to(ROOT))
    if not apply:
        print("\n预演模式，未写入。确认无误后加 --apply 执行。")
    else:
        print("\n已写入。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
