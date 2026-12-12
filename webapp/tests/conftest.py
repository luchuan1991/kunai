"""pytest 全局配置：隔离 HERB 缓存目录，避免测试读到/污染用户 home 的陈旧缓存。

medtcm.data_loader 在 import 时读取环境变量 ``KUNAI_TCM_DATA_DIR`` 确定缓存位置；
本文件在测试模块 import 之前执行，将缓存隔离到临时目录，保证测试确定性
（例如新增兜底样本「龙骨」后不会命中旧的 ~/.kunai/tcm/herb.pkl）。
"""

import os
import tempfile

_ISOLATED_CACHE = tempfile.mkdtemp(prefix="kunai_tcm_test_cache_")
os.environ["KUNAI_TCM_DATA_DIR"] = _ISOLATED_CACHE
