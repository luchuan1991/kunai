"""命令行入口：``python -m medcompute <command>``（仓库根用 ``python compute.py <command>``）。

命令一览
--------
- ``doctor``     本机硬件 + 凭证 + 路由自检（装了 kunai 第一件事跑这个）
- ``providers``  列出已支持的算力平台与能力差异
- ``balance``    各平台余额
- ``run``        跑一个任务（自动决定本地还是云端）
- ``llm``        调一次国产大模型（默认先脱敏）
- ``set``        写入凭证/策略到 ~/.kunai/compute.json
- ``policy``     查看或修改路由策略

设计取向：输出给人看，不输出 JSON 大对象；每条结论都带一句「所以怎么办」。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__


def _cmd_doctor(args: argparse.Namespace) -> int:
    from .config import ComputeConfig
    from .execute import TaskRunner
    from .llm import PRESETS, DEFAULT_ORDER
    from .local_exec import probe_hardware
    from .router import TaskProfile

    cfg = ComputeConfig.load()
    hw = probe_hardware(fast=False)
    runner = TaskRunner(config=cfg, hardware=hw)

    print(f"kunai medcompute {__version__}")
    print("\n[1] 本机算力")
    print(f"    {hw.summary()}")
    print(f"    bash: {hw.bash or '不可用（多行本地脚本将无法执行）'}")

    print("\n[2] 云端凭证")
    names = cfg.provider_names()
    if names:
        # 一次构造全部平台，失败原因留着逐条打印。
        # 原来每个平台都重新 build 一次，且失败只说「实例化失败」——
        # 真实原因（实现没 import / 凭证字段对不上）一个字都看不到。
        built = {p.name: p for p in runner._build_providers()}
        for name in names:
            hit = built.get(name)
            if hit is None:
                why = "；".join(runner.build_errors) or "凭证字段不完整"
                if runner.import_errors:
                    why += f"（平台实现导入失败：{', '.join(runner.import_errors)}）"
                print(f"    ✗ {name}: 无法构造 —— {why}")
                continue
            ok, msg = hit.healthcheck()
            print(f"    {'✓' if ok else '✗'} {name}: {msg}")
    else:
        print("    ✗ 未配置任何云端平台")
        print("      → python compute.py set compshare --public-key xx --private-key yy --image zz")
        print("      → 或 python compute.py set autodl --token 你的开发者Token")

    print("\n[3] 大模型")
    configured = [k for k in DEFAULT_ORDER if PRESETS[k].api_key()]
    if configured:
        for key in configured:
            print(f"    ✓ {PRESETS[key].label}（{key}）")
    else:
        print("    ✗ 未配置国产大模型 Key")
        print("      → set DEEPSEEK_API_KEY=sk-xxx  或  python compute.py set llm --provider deepseek --key sk-xxx")

    print("\n[4] 路由预演")
    for label, profile in (
        ("COX / 生存分析（纯 CPU）", TaskProfile.cpu_task("cox")),
        ("影像组学（CPU）", TaskProfile.cpu_task("radiomics")),
        ("ResNet 训练（需 12G）", TaskProfile.gpu_task(12, 1.0, "resnet")),
        ("多模态融合（需 24G）", TaskProfile.gpu_task(24, 2.0, "multimodal")),
        ("大模型 LoRA（需 48G）", TaskProfile.gpu_task(48, 3.0, "lora")),
    ):
        try:
            d = runner.plan(profile)
            tag = "本地" if d.where == "local" else f"云端({d.provider})"
            cost = f" ¥{d.est_cost_yuan:.0f}" if d.where == "cloud" else ""
            print(f"    {label:<26} → {tag}{cost}   {d.reason[:42]}")
        except Exception as exc:  # noqa: BLE001 - 预演失败不影响其他行
            print(f"    {label:<26} → 不可路由：{exc}")

    print(f"\n配置路径：{cfg.path}")
    return 0


def _cmd_providers(args: argparse.Namespace) -> int:
    from .provider import REGISTRY
    import medcompute.autodl  # noqa: F401 - 触发注册
    import medcompute.compshare  # noqa: F401

    print(f"{'平台':<12}{'exec':<8}{'库存预检':<10}{'抢占式':<8}说明")
    for name, cls in REGISTRY.registered().items():
        exec_ok = "✓" if getattr(cls, "supports_exec", False) else "—"
        cap = "✓" if getattr(cls, "supports_capacity_check", False) else "—"
        spot = "✓" if getattr(cls, "supports_spot", False) else "—"
        note = "可在实例内直接跑命令" if getattr(cls, "supports_exec", False) else "需守候通道（Jupyter 传文件）"
        print(f"{name:<12}{exec_ok:<8}{cap:<10}{spot:<8}{note}")
    return 0


def _cmd_balance(args: argparse.Namespace) -> int:
    from .config import ComputeConfig
    from .execute import TaskRunner

    runner = TaskRunner(config=ComputeConfig.load())
    providers = runner._build_providers()
    if not providers:
        print("未配置任何云端平台，先跑 python compute.py set autodl --token ...")
        return 1
    for provider in providers:
        # 优先用结构化状态：CompShare 官方没有余额接口，-1 不是「余额 -1 元」
        status_fn = getattr(provider, "account_status", None)
        if callable(status_fn):
            try:
                status = status_fn()
                print(f"{provider.name:<12}{status.describe()}")
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"{provider.name:<12}查询失败：{exc}")
                continue
        try:
            yuan = provider.balance()
            print(f"{provider.name:<12}" + (f"¥{yuan:.2f}" if yuan >= 0 else "余额不可查询"))
        except Exception as exc:  # noqa: BLE001
            print(f"{provider.name:<12}查询失败：{exc}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    from .config import ComputeConfig
    from .execute import TaskRunner
    from .router import TaskProfile

    script = args.script or ""
    if args.script_file:
        script = Path(args.script_file).read_text(encoding="utf-8")
    if not script.strip():
        print("需要 --script 或 --script-file")
        return 2

    profile = TaskProfile(
        name=args.name,
        needs_gpu=args.gpu or args.vram > 0,
        vram_gb=args.vram,
        gpu_hours=args.hours,
        data_mb=args.data_mb,
        contains_phi=args.phi,
    )
    runner = TaskRunner(config=ComputeConfig.load())
    result = runner.run(script, profile=profile, timeout=args.timeout, dry_run=args.dry_run)

    if args.dry_run:
        print(result.reason)
        return 0

    print(result.summary())
    if result.attempts:
        print(f"尝试顺序：{' → '.join(result.attempts)}")
    if result.log:
        print("\n--- log ---")
        print(result.log[-4000:])
    if result.workdir:
        print(f"\n工作目录：{result.workdir}")
    for name in result.files:
        print(f"产物：{name}")
    return 0 if result.ok else 1


def _cmd_llm(args: argparse.Namespace) -> int:
    from .config import ComputeConfig
    from .llm import LLMClient, build_client

    cfg = ComputeConfig.load()
    if args.list:
        for key, preset in available_all():
            has = "✓" if preset.api_key() else "—"
            print(f"{has} {key:<12}{preset.label:<20}{preset.base_url or '（自定义，需填地址）'}")
        return 0

    if args.provider == "custom" or (args.base_url and not args.provider):
        custom = dict(cfg.llm.get("custom") or {})
        custom.update({k: v for k, v in {
            "base_url": args.base_url, "model": args.model, "api_key": args.key,
        }.items() if v})
        client = LLMClient(
            "custom",
            api_key=custom.get("api_key"),
            model=custom.get("model"),
            base_url=custom.get("base_url"),
            tool_call=bool(custom.get("tool_call", True)),
            vision=bool(custom.get("vision", False)),
            reasoning=bool(custom.get("reasoning", False)),
            max_input_tokens=int(custom.get("max_input_tokens", 0) or 0),
            max_output_tokens=int(custom.get("max_output_tokens", 0) or 0),
        )
    elif args.provider:
        client = LLMClient(args.provider, api_key=cfg.llm.get("api_key") or None,
                           model=args.model or None)
    else:
        client = build_client(cfg.llm)

    if args.test:
        ok, msg = client.test()
        print(("✓ " if ok else "✗ ") + msg)
        return 0 if ok else 1

    prompt = args.prompt or "用一句话说明脱敏网关在医疗 AI 里的作用。"
    reply = client.complete(prompt, max_tokens=args.max_tokens)
    print(f"[{reply.provider}/{reply.model}] 脱敏替换 {reply.scrubbed} 处")
    print(reply.text)
    if reply.usage:
        print(f"\n用量：{reply.usage}")
    return 0


def available_all():
    from .llm import DEFAULT_ORDER, PRESETS

    return [(k, PRESETS[k]) for k in DEFAULT_ORDER] + [("custom", PRESETS["custom"])]


def _cmd_storage(args: argparse.Namespace) -> int:
    """对象存储自检。**签名算法只能用真实凭证验证**，本命令就是干这个的。"""
    import hashlib
    import tempfile
    import time
    from pathlib import Path

    from .storage import S3Channel, S3Config, StorageError

    cfg = S3Config.from_env()
    if cfg is None:
        print("未配置对象存储。需要四个环境变量：")
        for name in ("KUNAI_S3_ENDPOINT", "KUNAI_S3_BUCKET",
                     "KUNAI_S3_ACCESS_KEY", "KUNAI_S3_SECRET_KEY"):
            print(f"  {name}")
        print("\nUS3 示例（乌兰察布）：")
        print("  KUNAI_S3_ENDPOINT=https://s3-cn-wlcb.ufileos.com")
        print("  KUNAI_S3_REGION=cn-wlcb")
        print("  KUNAI_S3_BUCKET=<你的桶名>")
        print("  KUNAI_S3_ACCESS_KEY=<UCloud 公钥>")
        print("  KUNAI_S3_SECRET_KEY=<UCloud 私钥>")
        print("\nMinIO 之类 path 风格再加：KUNAI_S3_ADDRESSING=path")
        return 1

    masked = cfg.access_key[:4] + "****" if len(cfg.access_key) > 4 else "****"
    print(f"端点 {cfg.endpoint}")
    print(f"桶   {cfg.bucket}（{cfg.addressing} 寻址，region={cfg.region}）")
    print(f"密钥 {masked}")

    if not args.verify:
        print("\n加 --verify 跑一次真实上传下载，验证签名是否正确")
        return 0

    try:
        channel = S3Channel(cfg)
        payload = hashlib.sha256(str(time.time()).encode()).digest() * 2048  # 64 KB
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "kunai-verify.bin"
            src.write_bytes(payload)
            print(f"\n上传 {len(payload) / 1024:.0f} KB ...")
            t0 = time.time()
            staged = channel.upload(src, key=f"{cfg.prefix}/_verify/latest.bin")
            up_s = time.time() - t0

            print("预签名下载 ...")
            t1 = time.time()
            import requests

            resp = requests.get(staged.ref, timeout=60)
            down_s = time.time() - t1
            if not resp.ok:
                print(f"✗ 下载失败 HTTP {resp.status_code}：{resp.text[:200]}")
                return 1
            if hashlib.sha256(resp.content).hexdigest() != staged.sha256:
                print("✗ 内容不一致，上传或下载有损坏")
                return 1
    except StorageError as exc:
        print(f"✗ {exc}")
        return 1

    print(f"✓ 签名正确，往返一致（上传 {up_s:.1f}s，下载 {down_s:.1f}s）")
    print(f"  对象键 {cfg.prefix}/_verify/latest.bin，可在控制台确认后手动删除")
    return 0


def _cmd_set(args: argparse.Namespace) -> int:
    from .config import ComputeConfig

    cfg = ComputeConfig.load()
    if args.target == "autodl":
        cfg.set_provider("autodl", token=args.token)
    elif args.target == "compshare":
        cfg.set_provider(
            "compshare",
            public_key=args.public_key,
            private_key=args.private_key,
            image=args.image,
            region=args.region,
            zone=args.zone,
        )
    elif args.target == "llm":
        wants_custom = args.provider == "custom" or bool(args.base_url)
        if wants_custom:
            custom = dict(cfg.llm.get("custom") or {})
            custom.update({k: v for k, v in {
                "base_url": args.base_url,
                "model": args.model,
                "api_key": args.key,
            }.items() if v})
            if args.vision:
                custom["vision"] = True
            if args.reasoning:
                custom["reasoning"] = True
            if args.no_tool_call:
                custom["tool_call"] = False
            if args.input_tokens:
                custom["max_input_tokens"] = args.input_tokens
            if args.output_tokens:
                custom["max_output_tokens"] = args.output_tokens
            cfg.llm["provider"] = "custom"
            cfg.llm["custom"] = custom
        else:
            cfg.llm.update({"provider": args.provider, "api_key": args.key, "model": args.model})
            cfg.llm = {k: v for k, v in cfg.llm.items() if v}
    elif args.target == "policy":
        if args.allow_phi_cloud is not None:
            cfg.policy["allow_phi_cloud"] = args.allow_phi_cloud
        if args.max_local_minutes is not None:
            cfg.policy["max_local_minutes"] = args.max_local_minutes
        if args.cloud_order:
            cfg.policy["cloud_order"] = args.cloud_order.split(",")
    path = cfg.save()
    print(f"已写入 {path}")
    print(f"当前：{cfg.masked()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m medcompute",
        description="kunai 算力路由：本地优先，GPU 任务上云，大模型走国产 API",
    )
    parser.add_argument("--version", action="version", version=f"medcompute {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="自检：硬件 + 凭证 + 路由预演").set_defaults(func=_cmd_doctor)
    sub.add_parser("providers", help="列出算力平台与能力").set_defaults(func=_cmd_providers)
    sub.add_parser("balance", help="查各平台余额").set_defaults(func=_cmd_balance)

    p_st = sub.add_parser("storage", help="对象存储自检（GB 级数据通道）")
    p_st.add_argument("--verify", action="store_true", help="真实上传下载一次")
    p_st.set_defaults(func=_cmd_storage)

    p_run = sub.add_parser("run", help="执行任务（自动决定本地/云端）")
    p_run.add_argument("--script", default="", help="bash 脚本内容")
    p_run.add_argument("--script-file", default="", help="从文件读脚本")
    p_run.add_argument("--name", default="task")
    p_run.add_argument("--gpu", action="store_true", help="标记为需要 GPU")
    p_run.add_argument("--vram", type=float, default=0.0, help="峰值显存需求（GB）")
    p_run.add_argument("--hours", type=float, default=0.5, help="预估显卡小时数")
    p_run.add_argument("--data-mb", type=float, default=0.0)
    p_run.add_argument("--phi", action="store_true", help="数据含 PHI，上传前强制脱敏")
    p_run.add_argument("--timeout", type=int, default=3600)
    p_run.add_argument("--dry-run", action="store_true", help="只显示决策不执行")
    p_run.set_defaults(func=_cmd_run)

    p_llm = sub.add_parser("llm", help="调用国产大模型（含自定义 OpenAI 兼容服务）")
    p_llm.add_argument("--provider", default="", help="deepseek / siliconflow / dashscope / custom ...")
    p_llm.add_argument("--base-url", default="", help="自定义接口地址，可带 /chat/completions")
    p_llm.add_argument("--key", default="", help="API Key（与 set 的子命令共用）")
    p_llm.add_argument("--model", default="")
    p_llm.add_argument("--prompt", default="")
    p_llm.add_argument("--max-tokens", type=int, default=1024)
    p_llm.add_argument("--test", action="store_true", help="只测连通性")
    p_llm.add_argument("--list", action="store_true", help="列出服务商与 Key 状态")
    p_llm.set_defaults(func=_cmd_llm)

    p_set = sub.add_parser("set", help="写入凭证或策略")
    p_set.add_argument("target", choices=["autodl", "compshare", "llm", "policy"])
    p_set.add_argument("--token", default="")
    p_set.add_argument("--public-key", default="")
    p_set.add_argument("--private-key", default="")
    p_set.add_argument("--image", default="")
    p_set.add_argument("--region", default="")
    p_set.add_argument("--zone", default="")
    p_set.add_argument("--provider", default="")
    p_set.add_argument("--key", default="")
    p_set.add_argument("--model", default="")
    p_set.add_argument("--base-url", default="", help="自定义大模型接口地址")
    p_set.add_argument("--vision", action="store_true", help="该模型支持图片输入")
    p_set.add_argument("--reasoning", action="store_true", help="该模型支持思考模式")
    p_set.add_argument("--no-tool-call", action="store_true", help="该模型不支持工具调用")
    p_set.add_argument("--input-tokens", type=int, default=0, help="上下文输入上限，如 128000")
    p_set.add_argument("--output-tokens", type=int, default=0, help="输出上限，如 8000")
    p_set.add_argument("--allow-phi-cloud", dest="allow_phi_cloud", action="store_true", default=None)
    p_set.add_argument("--max-local-minutes", dest="max_local_minutes", type=float, default=None)
    p_set.add_argument("--cloud-order", default="")
    p_set.set_defaults(func=_cmd_set)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\n已中断", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - CLI 入口统一兜底，打人话
        hint = getattr(exc, "actionable", None)
        print(f"失败：{exc}", file=sys.stderr)
        if callable(hint):
            print(f"建议：{hint()}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
