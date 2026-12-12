"""算力平台注册与错误语义：AutoDL 通道能不能被「找到」和「识别」。

这一组测试的来历
----------------
``python -m medcompute doctor`` 在没配任何凭证的机器上，对已配置的平台一律打印
**「实例化失败」**——用户既不知道该改 token 还是该装依赖。

追下去发现是两个叠在一起的问题：

1. ``provider.REGISTRY`` 只在模块被 import 时才登记平台，而没有任何模块负责 import；
   于是「先问有哪些平台、再逐个自检」的 doctor 拿到的是**空注册表**；
2. ``registry.build()`` 里 ``except Exception: continue`` 把构造失败的原因吞了，
   只剩一个「没有这个 provider」的结果。

所以下面锁三件事：注册表必须能被惰性填充、构造失败必须留下原因、
平台私有错误必须翻成统一语义（否则跨平台兜底形同虚设）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "packages") not in sys.path:
    sys.path.insert(0, str(REPO / "packages"))

from medcompute.autodl import (AutoDLClient, AutoDLError, AutoDLProvider,  # noqa: E402
                               as_compute_error)
from medcompute.provider import REGISTRY, ComputeError, ErrorKind, ProviderRegistry, ensure_builtin  # noqa: E402


# ---------------------------------------------------------------------------
# 一、注册表：不能靠「调用方恰好 import 过」
# ---------------------------------------------------------------------------
def test_ensure_builtin_registers_platforms() -> None:
    ensure_builtin()
    names = REGISTRY.names()
    assert "autodl" in names and "compshare" in names, names


def test_task_runner_registers_platforms_by_itself() -> None:
    """回归：doctor 先问「配置了哪些平台」，若注册表空就报「实例化失败」。

    所以 TaskRunner 构造时必须自己把内置平台导进来，不能指望调用方先 import。
    """
    from medcompute.execute import TaskRunner

    runner = TaskRunner()
    assert runner.registry.names(), "TaskRunner 构造后注册表仍为空"
    assert runner.import_errors == [], runner.import_errors


def test_build_reports_unregistered_platform() -> None:
    """配置里出现没注册的平台，要说出「未注册」而不是静默少一个。"""
    reg = ProviderRegistry()
    errors: list[str] = []
    built = reg.build({"autodl": {"token": "x"}}, errors=errors)
    assert built == []
    assert errors and "未注册" in errors[0], errors


def test_build_reports_construction_failure() -> None:
    """构造抛异常时要带类型与原文，否则用户只能猜。"""
    from medcompute.provider import ComputeProvider

    class Boom(ComputeProvider):
        name = "boom"
        label = "炸"

        def __init__(self, **creds):
            raise TypeError("unexpected keyword 'tokne'")

    reg = ProviderRegistry()
    reg.register(Boom)
    errors: list[str] = []
    built = reg.build({"boom": {"tokne": "x"}}, errors=errors)
    assert built == []
    assert "构造失败" in errors[0] and "unexpected keyword" in errors[0], errors


def test_build_without_errors_list_keeps_old_behaviour() -> None:
    """不传 errors 时行为不变（静默跳过），避免影响既有调用方。"""
    assert ProviderRegistry().build({"nope": {"k": "v"}}) == []


# ---------------------------------------------------------------------------
# 二、错误语义：AutoDL 的私有异常必须能被上层识别
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("code,msg,kind", [
    ("AuthorizeFailed", "登录超时，请重新登录", ErrorKind.AUTH),
    ("BalanceNotEnough", "余额不足", ErrorKind.BALANCE),
    ("NoStock", "该卡型无库存", ErrorKind.CAPACITY),
    ("QuotaExceed", "实例配额已满", ErrorKind.QUOTA),
    ("Whatever", "未知错误", ErrorKind.UNKNOWN),
])
def test_autodl_error_maps_to_compute_error(code: str, msg: str, kind: ErrorKind) -> None:
    err = as_compute_error(AutoDLError(msg, code=code, request_id="abc"))
    assert isinstance(err, ComputeError)
    assert err.kind is kind
    assert err.code == code
    assert "abc" in str(err), "request_id 要留在信息里，提工单要用"
    assert err.actionable(), "每类错误都要有一句人话建议"


def test_error_kinds_have_actionable_hints() -> None:
    """归一化的意义就在 actionable；少了它，五家平台的错还是各说各话。"""
    for kind in ErrorKind:
        hint = ComputeError("x", kind, "t").actionable()
        assert hint and hint != "", kind


def test_run_remote_translates_autodl_error(monkeypatch) -> None:
    """主路径上的异常翻译：否则 execute 的「换下一家」永远触发不了。"""
    import medcompute.runner as runner_mod

    def boom(self, *a, **kw):
        raise AutoDLError("登录超时，请重新登录", code="AuthorizeFailed", request_id="r9")

    monkeypatch.setattr(runner_mod.ComputeJob, "run", boom)
    prov = AutoDLProvider(token="fake-token")
    with pytest.raises(ComputeError) as ei:
        prov.run_remote("echo hi")
    assert ei.value.kind is ErrorKind.AUTH
    assert ei.value.provider == "autodl"


def test_provider_capability_declarations_match_reality() -> None:
    """AutoDL 没有 exec 接口：能力声明错了，上层就会走错执行路径。"""
    assert AutoDLProvider.supports_exec is False
    assert AutoDLProvider.needs_watchdog is True
    # 没有 token 时不能构造出可用的 client —— 否则会发出无鉴权请求
    assert AutoDLProvider(token="").client is None


def test_doctor_prints_reason_not_placeholder() -> None:
    """doctor 的失败行不能只有「实例化失败」五个字。

    这条读源码：真实跑 doctor 需要网络与凭证，放到冒烟里会变成不稳定测试。
    而这里要防的恰恰是「有人把诊断信息删回占位符」。
    """
    src = (REPO / "packages" / "medcompute" / "cli.py").read_text(encoding="utf-8")
    # 只判「那行占位 print 回来了没有」；注释里提到这个词是历史说明，不算回归
    assert '(False, "实例化失败")' not in src, "占位符又回来了：用户看不到任何可行动信息"
    assert "build_errors" in src, "doctor 要带上构造失败原因"
    assert "import_errors" in src, "平台实现导入失败也要报出来"


# ---------------------------------------------------------------------------
# 三、入口：文档里的命令必须真能照抄
#
# 教训：`python -m medcompute doctor` 在仓库根目录直接失败（packages 不在
# sys.path），而「怎么配 AutoDL」的所有说明都从这条命令出发。自检命令本身
# 跑不起来，比没有自检更打击人。
# ---------------------------------------------------------------------------
def test_repo_root_has_runnable_compute_entrypoint() -> None:
    entry = REPO / "compute.py"
    assert entry.is_file(), "仓库根缺 compute.py，文档里的配置命令会全部失效"
    src = entry.read_text(encoding="utf-8")
    assert "packages" in src, "必须自己注入 packages 路径，否则还是会 ModuleNotFound"
    assert "medcompute.cli" in src
    bat = (REPO / "kunai.bat").read_text(encoding="utf-8")
    assert "compute.py" in bat, "kunai.bat 要能把 compute 子命令转过去"


def test_doctor_hints_point_to_a_command_that_works() -> None:
    """提示文案不能写「仓库根照抄会失败」的形式。"""
    src = (REPO / "packages" / "medcompute" / "cli.py").read_text(encoding="utf-8")
    assert "python compute.py set autodl" in src
    assert "python -m medcompute set autodl" not in src


# ---------------------------------------------------------------------------
# 七、真实云端尝试暴露的三个缺口（2026-11-29 实测）
#
# 这一组来自一次真实开卡尝试：前两次在本地就失败了，第三次被平台以
# 「未完成实名认证」拒绝。三个缺口都是"从没真跑过"才会一直藏着的那类。
# ---------------------------------------------------------------------------
def test_autodl_run_remote_accepts_staged() -> None:
    """execute 会传 staged（对象存储分片），AutoDL 覆写方法漏了它。

    漏参的后果不是报"不支持"，而是 TypeError——堆栈指向框架内部，
    看起来像平台故障。
    """
    import inspect

    sig = inspect.signature(AutoDLProvider.run_remote)
    assert "staged" in sig.parameters


def test_autodl_rejects_staged_explicitly() -> None:
    """守候通道不支持 staged 时必须明确拒绝：静默忽略会让远端缺文件。"""
    prov = AutoDLProvider(token="x")
    with pytest.raises(ComputeError) as ei:
        prov.run_remote("echo hi", staged=[{"name": "a.csv", "mode": "url", "ref": "http://x"}])
    assert ei.value.kind is ErrorKind.CHANNEL
    assert "CompShare" in ei.value.actionable() or "CompShare" in str(ei.value)


def test_every_routed_gpu_has_a_platform_spec() -> None:
    """路由层能选出卡名，平台就必须有这个规格。

    曾经的实现是 ``GPU_SPECS.get(k, k)``：找不到就把卡名当 UUID 传上去，
    平台回「算力配置规格不存在」——排查时看不出是本地映射缺了一项。
    """
    from medcompute.autodl import GPU_SPECS
    from medcompute.router import GPU_CATALOG

    missing = [k for k in GPU_CATALOG if k not in GPU_SPECS]
    assert missing == [], f"路由能选出这些卡，但 autoDL 没有对应规格：{missing}"


def test_unknown_gpu_spec_fails_loudly() -> None:
    """未知规格要抛带可选值的错，不能原样透传给平台。"""
    client = AutoDLClient(token="x")
    with pytest.raises(AutoDLError) as ei:
        client.create(gpu_spec="不存在的卡", image="torch2.0-cu118")
    assert "没有这个算力规格" in str(ei.value)
    assert "v-48g" in str(ei.value), "错误里要列出可用规格"


def test_realname_is_its_own_kind() -> None:
    """未实名不等于凭证无效：一个去实名，一个换 token，动作完全不同。"""
    err = as_compute_error(AutoDLError("未完成实名认证,认证后才可使用", code="TORealName"))
    assert err.kind is ErrorKind.REALNAME
    assert "实名" in err.actionable()


# ---------------------------------------------------------------------------
# 八、Jupyter 路径前缀（2026-11-29 实测踩坑）
#
# AutoDL 的实例域名前面是反向代理：`/api/contents` 返回 **HTML 首页**（200 + text/html），
# 真 API 在 `/jupyter/api/contents`。早期把 HTML 当成"实例还没起来"，白等了几轮 240 秒。
# ---------------------------------------------------------------------------
def test_jupyter_prefix_is_stripped_into_url() -> None:
    from medcompute.runner import ComputeJob

    job = ComputeJob.__new__(ComputeJob)          # 不建实例，只测 URL 拼装
    job._jupyter = "https://example.com:8443"
    job._token = "tk"
    url = job._jurl("a/b.json")
    assert "/jupyter/api/contents/a/b.json" in url, url
    assert url.endswith("?token=tk")
    # 再钉一次常量本身：这个前缀写错，整条云端链路只是"等超时"，不会报错
    assert ComputeJob.JUPYTER_PREFIX == "/jupyter/api/contents"


def test_api_and_jupyter_use_different_proxy_policy() -> None:
    """API 域名常常只能经代理解析，实例域名必须直连——两者不能共用一个策略。

    实测：本机 HTTP_PROXY 时，实例域名走代理报 `Tunnel connection failed`；
    而关掉代理直连 api.autodl.com 又会 DNS 解析失败。所以一个走环境代理、一个不走。
    """
    from medcompute.autodl import AutoDLClient
    from medcompute.runner import ComputeJob

    assert AutoDLClient(token="x")._s.trust_env is True, "API 应保留环境代理"
    job = ComputeJob.__new__(ComputeJob)
    job._s = None
    # 构造函数才会建 session，这里直接验证类默认行为靠源码约定
    import inspect

    src = inspect.getsource(ComputeJob.__init__)
    assert "trust_env = False" in src
