"""medcompute 自测：不依赖 pytest，直接 ``python test_routing.py`` 也能跑。

覆盖的是**决策与编排契约**（谁在本地、谁上云、PHI 是否被拦住、失败是否换家），
不打真实 API——凭证和钱都不该在测试里消耗。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medcompute.config import ComputeConfig  # noqa: E402
from medcompute.desensitize import Desensitizer  # noqa: E402
from medcompute.execute import TaskRunner  # noqa: E402
from medcompute.local_exec import GpuInfo, Hardware, LocalRunner  # noqa: E402
from medcompute.provider import (  # noqa: E402
    CloudRun,
    ComputeError,
    ComputeProvider,
    ErrorKind,
    Instance,
    InstanceSpec,
    ProviderRegistry,
)
from medcompute.router import RoutePolicy, TaskProfile, UnroutableError, decide  # noqa: E402


# --------------------------------------------------------------------- 测试替身


def hw(cpu_only: bool = True, vram: float = 0.0) -> Hardware:
    return Hardware(
        platform="test", python="python", cpu_count=8, ram_gb=16, disk_free_gb=100,
        gpus=[] if cpu_only else [GpuInfo(name="RTX 4090", vram_gb=vram)],
        bash="/bin/bash",
    )


class FakeProvider(ComputeProvider):
    """假平台：记录调用顺序，可配置抛错。"""

    name = "fake"
    label = "假平台"
    supports_exec = True
    supports_capacity_check = True
    needs_watchdog = False

    def __init__(self, fail_with: ErrorKind | None = None, **creds):
        super().__init__(**creds)
        self.calls: list[str] = []
        self.fail_with = fail_with

    def balance(self) -> float:
        return 100.0

    def create(self, spec: InstanceSpec) -> Instance:
        self.calls.append("create")
        if self.fail_with:
            raise ComputeError("模拟失败", self.fail_with, self.name)
        return Instance(provider=self.name, id="cpod-1", price_per_hour=1.88)

    def describe(self, instance_id: str) -> Instance:
        return Instance(provider=self.name, id=instance_id, status="Running", price_per_hour=1.88)

    def exec(self, inst: Instance, command: str, timeout: int = 1800):
        from medcompute.provider import RunOutput

        self.calls.append("exec")
        self.last_command = command
        return RunOutput(ok=True, output="trained ok\n")

    def destroy(self, inst: Instance) -> None:
        self.calls.append("destroy")


class FakeRegistry(ProviderRegistry):
    def __init__(self, providers: dict[str, ComputeProvider]):
        super().__init__()
        self._instances = providers

    def build(self, config: dict, errors: list[str] | None = None) -> list[ComputeProvider]:
        return [p for name, p in self._instances.items() if name in config]


def cfg_with(names: list[str]) -> ComputeConfig:
    providers = {n: {"token": "x", "public_key": "x", "private_key": "x"} for n in names}
    return ComputeConfig(providers=providers, llm={}, policy={})


# --------------------------------------------------------------------- 路由


def test_cpu_task_stays_local():
    d = decide(TaskProfile.cpu_task("cox"), hw())
    assert d.where == "local" and "CPU" in d.reason, d.reason
    print("✓ 纯 CPU 任务留本地")


def test_gpu_task_without_local_gpu_goes_cloud():
    from medcompute.router import GPU_CATALOG

    d = decide(TaskProfile.gpu_task(24, 2.0), hw(), available=["compshare"])
    assert d.where == "cloud" and d.provider == "compshare", d
    assert d.est_cost_yuan > 0 and GPU_CATALOG[d.gpu][0] >= 24, d.gpu
    print(f"✓ 无本地显卡 → 云端 {d.provider}/{d.gpu}，估 ¥{d.est_cost_yuan}")


def test_gpu_task_fits_local():
    d = decide(TaskProfile.gpu_task(18, 0.2), hw(cpu_only=False, vram=24))
    assert d.where == "local", d.reason
    print("✓ 本地显存够（需 18G / 有 24G）→ 本地")


def test_local_vram_too_small_goes_cloud():
    d = decide(TaskProfile.gpu_task(24, 2.0), hw(cpu_only=False, vram=12),
               available=["compshare", "autodl"])
    assert d.where == "cloud" and "12G" in d.reason, d.reason
    print("✓ 本地 12G 不够 24G → 云端")


def test_phi_forces_local():
    d = decide(TaskProfile.gpu_task(12, 0.2, contains_phi=True), hw(cpu_only=False, vram=24))
    assert d.where == "local" and any("PHI" in w for w in d.warnings), d
    print("✓ 含 PHI → 强制本地")


def test_phi_cannot_go_cloud_without_permission():
    try:
        decide(TaskProfile.gpu_task(24, 1.0, contains_phi=True), hw(), available=["compshare"])
    except UnroutableError as exc:
        print(f"✓ 含 PHI 且本地跑不动 → 拒绝：{exc}")
        return
    raise AssertionError("应当拒绝含 PHI 的云端任务")


def test_phi_cloud_allowed_after_scrub():
    policy = RoutePolicy(allow_phi_cloud=True)
    d = decide(TaskProfile.gpu_task(24, 1.0, contains_phi=True), hw(),
               available=["compshare"], policy=policy)
    assert d.where == "cloud" and any("脱敏" in w for w in d.warnings), d
    print("✓ 允许上云时，提示必须脱敏")


def test_no_cloud_and_no_gpu_is_unroutable():
    try:
        decide(TaskProfile.gpu_task(24, 1.0), hw())
    except UnroutableError as exc:
        assert "算力设置" in exc.hint
        print("✓ 无卡无机时给出可操作提示")
        return
    raise AssertionError("应当报不可路由")


# --------------------------------------------------------------------- 编排


def test_cloud_exec_path_and_cost():
    provider = FakeProvider()
    runner = TaskRunner(
        config=cfg_with(["fake"]),
        hardware=hw(),
        registry=FakeRegistry({"fake": provider}),
    )
    res = runner.run("python train.py", profile=TaskProfile.gpu_task(24, 1.0))
    assert res.ok and res.where == "cloud" and res.provider == "fake", res
    assert provider.calls == ["create", "exec", "destroy"], provider.calls
    assert "base64" not in res.log
    print(f"✓ 云端链路 {provider.calls}，费用 ¥{res.cost_yuan}")


def test_cloud_falls_back_on_channel_error():
    bad = FakeProvider(fail_with=ErrorKind.CHANNEL)
    bad.name = "compshare"
    good = FakeProvider()
    good.name = "autodl"
    registry = FakeRegistry({"compshare": bad, "autodl": good})
    cfg = cfg_with(["compshare", "autodl"])
    runner = TaskRunner(config=cfg, hardware=hw(), registry=registry,
                        policy=RoutePolicy(cloud_order=("compshare", "autodl")))
    res = runner.run("python train.py", profile=TaskProfile.gpu_task(24, 1.0))
    assert res.ok and res.attempts == ["compshare", "autodl"], res.attempts
    print(f"✓ 通道不可用自动换家：{res.attempts}")


def test_reserved_route_cannot_switch_provider_or_gpu():
    from medcompute.provider import check_hourly_rate

    provider = FakeProvider()
    provider.name = "autodl"
    runner = TaskRunner(config=cfg_with(["autodl"]), hardware=hw(),
                        registry=FakeRegistry({"autodl": provider}))
    for approved in ("", "H800"):
        try:
            runner.run("python train.py", profile=TaskProfile.gpu_task(24),
                       approved_gpu=approved, price_limit=1.28)
        except ComputeError as exc:
            assert exc.kind == ErrorKind.QUOTA
        else:
            raise AssertionError("未审批卡型应在创建实例前被拦截")
    assert not provider.calls
    for price in (0, 1.29, float("nan")):
        try:
            check_hourly_rate(price, 1.28)
        except ComputeError as exc:
            assert exc.kind == ErrorKind.QUOTA
        else:
            raise AssertionError("未知或超额报价必须停止执行")


def test_phi_files_scrubbed_before_upload():
    provider = FakeProvider()
    registry = FakeRegistry({"fake": provider})
    runner = TaskRunner(
        config=cfg_with(["fake"]), hardware=hw(), registry=registry,
        policy=RoutePolicy(allow_phi_cloud=True),
    )
    raw = "姓名：张三，住院号：2023001234，2023-01-15 入院".encode()
    res = runner.run("python train.py", files={"data.csv": raw},
                     profile=TaskProfile.gpu_task(24, 1.0, contains_phi=True))
    assert res.ok and res.scrubbed >= 2, res.scrubbed
    sent = provider.last_command
    assert "2023001234" not in sent and "张三" not in sent, "PHI 未被脱敏就上传了"
    assert "data.csv" in sent
    print(f"✓ 上传前脱敏 {res.scrubbed} 处，命令内已无原始标识符")


def test_local_run_collects_outputs():
    runner = LocalRunner(keep=True)
    script = "python -c \"open('outputs/auc.txt','w').write('0.87')\""
    res = runner.run(script, timeout=120)
    assert res.ok, res.log
    assert res.files.get("auc.txt") == b"0.87", res.files
    print(f"✓ 本地执行回传产物 {list(res.files)}")


def test_dry_run_costs_nothing():
    provider = FakeProvider()
    runner = TaskRunner(config=cfg_with(["fake"]), hardware=hw(),
                        registry=FakeRegistry({"fake": provider}))
    res = runner.run("python x.py", profile=TaskProfile.gpu_task(24, 1.0), dry_run=True)
    assert provider.calls == [] and res.where == "cloud"
    print("✓ dry-run 不创建实例")


# --------------------------------------------------------------------- 其他


def test_compshare_signature_is_deterministic():
    from medcompute.compshare import ucloud_sign

    params = {"Action": "DescribeCompShareInstance", "PublicKey": "pk", "Region": "cn-wlcb"}
    sig1 = ucloud_sign(params, "sk")
    sig2 = ucloud_sign(dict(reversed(list(params.items()))), "sk")
    assert sig1 == sig2 and len(sig1) == 40, (sig1, sig2)
    assert ucloud_sign(params, "sk2") != sig1
    print("✓ UCloud 签名：与参数顺序无关，换私钥即变")


def test_llm_scrubs_before_send():
    from medcompute.llm import LLMClient

    client = LLMClient("deepseek", api_key="sk-test")
    messages = [{"role": "user", "content": "患者 13800138000 于 2023-01-15 入院"}]
    new, hits = client._scrub_messages(messages)
    assert hits >= 1 and "13800138000" not in new[0]["content"], new
    assert "2023-01-15" not in new[0]["content"], "日期也要偏移"
    assert messages[0]["content"].startswith("患者 1380"), "不应修改调用方原对象"
    print(f"✓ 大模型入参脱敏 {hits} 处，原消息未被改写")


def test_custom_llm_base_url_normalized():
    from medcompute.llm import LLMClient, normalize_base_url

    cases = {
        "https://api.example.com/v1/chat/completions": "https://api.example.com/v1",
        "https://api.example.com/v1/": "https://api.example.com/v1",
        "https://api.example.com": "https://api.example.com",
    }
    for raw, want in cases.items():
        got = normalize_base_url(raw)
        assert got == want, (raw, got, want)
    c = LLMClient("custom", api_key="sk-x", model="gpt-4o",
                  base_url="https://api.example.com/v1/chat/completions")
    assert c.base == "https://api.example.com/v1"
    assert c.capabilities()["自定义协议"] is True
    print("✓ 自定义地址三种贴法都归一，/chat/completions 自动去掉")


def test_custom_llm_requires_three_fields():
    from medcompute.llm import LLMClient, LLMError

    try:
        LLMClient("custom", api_key="sk-x", model="", base_url="https://x/v1")
    except LLMError as exc:
        assert "模型名称" in str(exc)
        print(f"✓ 自定义配置缺字段时明确报错：{exc}")
        return
    raise AssertionError("缺模型名应当报错")


def test_custom_llm_capability_gate():
    from medcompute.llm import LLMClient, LLMError

    client = LLMClient("custom", api_key="sk", model="m", base_url="https://x/v1", vision=False)
    msgs = [{"role": "user", "content": [{"type": "text", "text": "看这张片子"},
                                         {"type": "image_url", "image_url": {"url": "data:,"}}]}]
    try:
        client.chat(msgs, scrub=False)
    except LLMError as exc:
        assert "图片输入" in str(exc)
    else:
        raise AssertionError("未开图片输入却放过了 image_url")

    client2 = LLMClient("custom", api_key="sk", model="m", base_url="https://x/v1", tool_call=False)
    try:
        client2.chat([{"role": "user", "content": "hi"}], tools=[{"type": "function"}], scrub=False)
    except LLMError as exc:
        assert "工具调用" in str(exc)
        print("✓ 能力开关真的会拦请求，不是界面装饰")
        return
    raise AssertionError("未开工具调用却放过了 tools")


def test_custom_llm_config_roundtrip(tmp_path=None):
    from medcompute.config import ComputeConfig
    from medcompute.llm import build_client

    path = (tmp_path or Path.home() / ".kunai") / "test-compute.json"
    cfg = ComputeConfig(providers={}, llm={}, policy={})
    cfg.llm = {
        "provider": "custom",
        "custom": {
            "base_url": "https://gateway.hospital.local/v1/chat/completions",
            "api_key": "sk-abcdefgh12345",
            "model": "qwen2.5-72b-instruct",
            "vision": True,
            "reasoning": False,
            "tool_call": True,
            "max_input_tokens": 128000,
            "max_output_tokens": 8000,
        },
    }
    saved = cfg.save(path)
    reloaded = ComputeConfig.load(saved)
    client = build_client(reloaded.llm)
    assert client.base == "https://gateway.hospital.local/v1", client.base
    assert client.model == "qwen2.5-72b-instruct"
    assert client.vision is True and client.max_input_tokens == 128000
    masked = reloaded.masked()["llm"]
    assert "sk-abcdefgh12345" not in str(masked), masked
    print(f"✓ 自定义模型配置落盘并回读成功，展示时已脱敏：{masked['custom']['api_key']}")


def test_local_inline_payload_limit():
    big = b"x" * 200_000
    try:
        ComputeProvider.pack_task("echo hi", {"big.bin": big})
    except ComputeError as exc:
        assert exc.kind == ErrorKind.CHANNEL
        print("✓ 超大文件拒绝内联，而不是静默截断")
        return
    raise AssertionError("应当拒绝超大内联文件")


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"✗ {fn.__name__}: {type(exc).__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
