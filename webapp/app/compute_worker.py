"""任务执行子进程：``python -m app.compute_worker <job_id>``。

为什么单独一个进程
------------------
``submit()`` 可能被一次性脚本、CLI、或界面调用。如果任务跑在 daemon 线程里，
父进程一退出线程就被带走：**任务腰斩，云上实例还在按小时计费**。
实测踩过一次，实例留在 running 状态三分钟才发现。

子进程独立存活：跑完写结果、finally 释放实例，父进程来去都与它无关。
"""
from __future__ import annotations

import sys

from . import compute_jobs


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：python -m app.compute_worker <job_id>", file=sys.stderr)
        return 2
    return compute_jobs.run_job(args[0])


if __name__ == "__main__":
    raise SystemExit(main())
