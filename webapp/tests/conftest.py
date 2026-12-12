"""pytest 全局配置：隔离 HERB 缓存目录，避免测试读到/污染用户 home 的陈旧缓存。

medtcm.data_loader 在 import 时读取环境变量 ``KUNAI_TCM_DATA_DIR`` 确定缓存位置；
本文件在测试模块 import 之前执行，将缓存隔离到临时目录，保证测试确定性
（例如新增兜底样本「龙骨」后不会命中旧的 ~/.kunai/tcm/herb.pkl）。
"""

import os
import tempfile

_ISOLATED_CACHE = tempfile.mkdtemp(prefix="kunai_tcm_test_cache_")
os.environ["KUNAI_TCM_DATA_DIR"] = _ISOLATED_CACHE

# 注册策略：线上默认「只允许管理员建号」（signup_guard.ADMIN_ONLY_SIGNUP=True），
# 但测试夹具靠 /api/account/register 建账号。signup_guard 在导入期读环境变量，
# 所以必须在任何测试模块 import app 之前设好。这里只影响测试进程，不改线上默认值。
# 要测「注册已关闭」的用例，请在用例里 monkeypatch signup_guard.ADMIN_ONLY_SIGNUP。
os.environ.setdefault("KUNAI_ADMIN_ONLY_SIGNUP", "0")
os.environ.setdefault("KUNAI_OPEN_SIGNUP", "1")
# 同 IP 注册频次（线上 3/小时、6/天）：TestClient 所有请求都来自同一个 IP，
# 一个会话要建几十个账号，按线上阈值必然 429。只放宽测试进程。
os.environ.setdefault("KUNAI_SIGNUP_PER_IP_HOUR", "100000")
os.environ.setdefault("KUNAI_SIGNUP_PER_IP_DAY", "100000")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _security_mode(request, monkeypatch):
    """按模块声明安全档位：模块里写 ``KUNAI_TEST_SECURITY = "off"`` 即可。

    为什么不在模块顶部直接改 os.environ：收集阶段会先 import 全部模块，
    最后一个 import 的模块的值会覆盖所有人，测试结果取决于收集顺序。
    这里按用例 monkeypatch，用完自动还原。

    默认 ``normal``（线上本地版的默认值）。声明 ``off`` 的模块测的是业务逻辑，
    写于鉴权中间件之前、用匿名请求；中间件本身由 test_security.py 覆盖。
    """
    mode = getattr(request.module, "KUNAI_TEST_SECURITY", "normal")
    monkeypatch.setenv("KUNAI_SECURITY", mode)
    monkeypatch.delenv("KUNAI_REQUIRE_LOGIN", raising=False)
