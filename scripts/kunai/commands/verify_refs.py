"""参考文献真实性校验（防 AI 幻觉引用）。

提取文本中的 PMID / DOI，调用 PubMed E-utilities 与 OpenAlex 校验存在性，
输出 VERIFIED / HALLUCINATED / SUSPICIOUS / PENDING 报告。

专业化升级：
  - 缓存：相同 id 不重复联网（--cache 指定 JSON）。
  - 多格式：pretty（默认）/ json / md（Markdown 表格）。
  - 离线自检：--offline 仅提取、标记为 PENDING，用于本地测试或断网场景。
  - 退出码：发现幻觉引用返回 1（便于 CI 拦截），否则 0。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore

NCBI_SUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
OPENALEX = "https://api.openalex.org/works"

PMID_RE = re.compile(r"(?i)PMID[\s:]*(\d{6,9})")
DOI_RE = re.compile(r"(?i)\b(10\.\d{4,9}/[^\s)'\]]+)")

_STATUS_ICON = {"VERIFIED": "✅", "HALLUCINATED": "❌", "SUSPICIOUS": "⚠️", "PENDING": "📝"}


def extract_pmids(text: str) -> list[str]:
    """提取所有 PMID（6-9 位数字，支持 PMID: 前缀），去重保序。"""
    return list(dict.fromkeys(PMID_RE.findall(text)))


def extract_dois(text: str) -> list[str]:
    """提取所有 DOI（10.xxxx/ 前缀），去重保序，并裁剪尾部标点。"""
    raw = dict.fromkeys(DOI_RE.findall(text))
    cleaned: list[str] = []
    for doi in raw:
        cleaned.append(doi.rstrip(".,;:)"))
    return cleaned


def _verify_pmid(pmid: str, api_key: str, timeout: float) -> tuple[str, str]:
    params = {"db": "pubmed", "id": pmid, "retmode": "json"}
    if api_key:
        params["api_key"] = api_key
    try:
        r = requests.get(NCBI_SUMMARY, params=params, timeout=timeout)  # type: ignore[union-attr]
        r.raise_for_status()
        result = r.json().get("result", {})
        if pmid in result and result[pmid].get("title"):
            return "VERIFIED", "PubMed"
        return "HALLUCINATED", "PubMed 中未找到该 PMID"
    except Exception as exc:  # noqa: BLE001
        return "SUSPICIOUS", f"PubMed API 错误: {exc}"


def _verify_doi(doi: str, timeout: float) -> tuple[str, str]:
    try:
        r = requests.get(f"{OPENALEX}/doi:{doi}", timeout=timeout)  # type: ignore[union-attr]
        if r.status_code == 200 and r.json().get("id"):
            return "VERIFIED", "OpenAlex"
        return "HALLUCINATED", "OpenAlex/CrossRef 中未找到该 DOI"
    except Exception as exc:  # noqa: BLE001
        return "SUSPICIOUS", f"OpenAlex API 错误: {exc}"


def verify_text(
    text: str,
    api_key: str = "",
    offline: bool = False,
    cache: dict | None = None,
    timeout: float = 20.0,
) -> dict:
    """对整篇文本的所有 PMID/DOI 执行校验，返回结构化报告。"""
    if cache is None:
        cache = {}
    pmids = extract_pmids(text)
    dois = extract_dois(text)
    details: list[dict] = []

    for pmid in pmids:
        key = f"PMID:{pmid}"
        if key in cache:
            status, source = cache[key]["status"], cache[key]["source"]
        elif offline:
            status, source = "PENDING", "offline"
            cache[key] = {"status": status, "source": source}
        else:
            status, source = _verify_pmid(pmid, api_key, timeout)
            time.sleep(0.35)  # 遵守 NCBI 限流（≤3 req/s）
        details.append({"id": key, "status": status, "source": source})
        cache[key] = {"status": status, "source": source}

    for doi in dois:
        key = f"DOI:{doi}"
        if key in cache:
            status, source = cache[key]["status"], cache[key]["source"]
        elif offline:
            status, source = "PENDING", "offline"
            cache[key] = {"status": status, "source": source}
        else:
            status, source = _verify_doi(doi, timeout)
            time.sleep(0.1)
        details.append({"id": key, "status": status, "source": source})
        cache[key] = {"status": status, "source": source}

    counts = {s.lower(): sum(1 for d in details if d["status"] == s) for s in _STATUS_ICON}
    return {
        "total_references": len(details),
        **counts,  # verified / hallucinated / suspicious / pending（小写键）
        "details": details,
    }


def _print_pretty(report: dict) -> None:
    print("📊 文献真实性验证报告")
    print("─" * 40)
    print(f"✅ 通过验证：{report.get('verified', 0)} 条")
    print(f"❌ 发现幻觉：{report.get('hallucinated', 0)} 条（必须处理）")
    print(f"⚠️  存疑待确认：{report.get('suspicious', 0)} 条")
    if report.get("pending"):
        print(f"📝 离线待查：{report['pending']} 条")
    print(f"📚 总计引用：{report['total_references']} 条")
    for d in report["details"]:
        icon = _STATUS_ICON.get(d["status"], "·")
        print(f"  {icon} {d['id']}: {d['status']} ({d['source']})")


def _print_md(report: dict) -> None:
    print("| 引用 | 状态 | 来源 |")
    print("|------|------|------|")
    for d in report["details"]:
        print(f"| {d['id']} | {d['status']} | {d['source']} |")
    print("")
    print(
        f"总计 {report['total_references']} 条 · "
        f"通过 {report.get('verified', 0)} · 幻觉 {report.get('hallucinated', 0)} · "
        f"存疑 {report.get('suspicious', 0)} · 待查 {report.get('pending', 0)}"
    )


def run(args: argparse.Namespace, logger) -> int:
    if not requests and not args.offline:
        logger.error("未安装 requests，无法联网校验；可加 --offline 仅做提取自检")
        return 2

    if args.check:
        text = args.check
    elif args.input:
        text = Path(args.input).read_text(encoding="utf-8", errors="ignore")
    else:
        logger.error("需提供 input 文件路径或 --check 文本片段")
        return 2

    api_key = args.api_key or os.environ.get("PUBMED_API_KEY", "")
    cache: dict = {}
    if args.cache and Path(args.cache).exists():
        try:
            cache = json.loads(Path(args.cache).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}

    report = verify_text(text, api_key=api_key, offline=args.offline, cache=cache, timeout=args.timeout)

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.format == "md":
        _print_md(report)
    else:
        _print_pretty(report)

    if args.cache:
        Path(args.cache).write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("缓存已更新: %s", args.cache)

    # 退出码：发现幻觉引用 -> 1（CI 可拦截）；否则 0
    return 1 if report.get("hallucinated", 0) > 0 else 0


def build_parser(subparsers: argparse._SubParsersAction, parents=None) -> argparse.ArgumentParser:
    p = subparsers.add_parser("verify-refs", help="校验文献 PMID/DOI 真实性", parents=parents or [])
    p.add_argument("input", nargs="?", help="待校验文本/Markdown 文件路径")
    p.add_argument("--check", help="直接传入含 PMID/DOI 的文本片段")
    p.add_argument("--format", choices=["pretty", "json", "md"], default="pretty", help="输出格式")
    p.add_argument("--cache", default=None, help="缓存 JSON 路径（避免重复查询）")
    p.add_argument("--offline", action="store_true", help="仅提取不联网（自检/测试）")
    p.add_argument("--timeout", type=float, default=20.0, help="单次请求超时秒数")
    p.add_argument("--api-key", default=None, help="PubMed API key（或用环境变量 PUBMED_API_KEY）")
    p.set_defaults(func=run)
    return p
