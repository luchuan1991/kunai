#!/usr/bin/env python3
"""
pubmed-clinical-search — PubMed 临床文献检索一站式脚本
支持命令：search / fetch / pdf / bibtex / systematic / analyze
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

# ── 配置区（建议填入以提升速度和限额） ──────────────────────────────────────
EMAIL = "2403036333@qq.com"          # NCBI 要求提供邮箱（任意有效邮箱即可）
API_KEY = ""                       # 可选：NCBI API Key（免费申请，提升到10次/秒）
DELAY = 0.35                       # 请求间隔（秒）。无 API Key 时保持 >= 0.34

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PMC_OA_URL = "https://www.ncbi.nlm.nih.gov/pmc/articles"
UNPAYWALL_URL = "https://api.unpaywall.org/v2"

# ── 文献类型过滤器映射 ────────────────────────────────────────────────────────
FILTER_MAP = {
    "RCT":               "randomized controlled trial[pt]",
    "Systematic Review": "systematic review[pt]",
    "Meta-Analysis":     "meta-analysis[pt]",
    "Case Report":       "case reports[pt]",
    "Review":            "review[pt]",
    "Clinical Trial":    "clinical trial[pt]",
    "Observational":     "observational study[pt]",
    "Guideline":         "guideline[pt]",
    "Letter":            "letter[pt]",
    "Editorial":         "editorial[pt]",
}

AGE_MAP = {
    "Infant":  "infant[mesh]",
    "Child":   "child[mesh]",
    "Adult":   "adult[mesh]",
    "Aged":    "aged[mesh]",
}

# ══════════════════════════════════════════════════════════════════════════════
# 工具函数
# ══════════════════════════════════════════════════════════════════════════════

def _get(url: str, timeout: int = 20) -> str:
    """发起 GET 请求，返回响应文本"""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": f"pubmed-clinical-search/1.0 ({EMAIL})"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return f"__ERROR__:{e}"


def _entrez(endpoint: str, params: dict) -> str:
    """调用 NCBI Entrez API"""
    params["tool"] = "pubmed-clinical-search"
    params["email"] = EMAIL
    if API_KEY:
        params["api_key"] = API_KEY
    qs = urllib.parse.urlencode(params)
    url = f"{BASE_URL}/{endpoint}?{qs}"
    time.sleep(DELAY)
    return _get(url)


def build_query(query: str, filt: str = None, years: int = None,
                lang: str = None, journal: str = None, age_group: str = None) -> str:
    """组装 PubMed 高级检索式"""
    parts = [query]
    if filt and filt in FILTER_MAP:
        parts.append(FILTER_MAP[filt])
    if years:
        end = datetime.now().year
        start = end - years
        parts.append(f"{start}:{end}[pdat]")
    if lang:
        parts.append(f"{lang}[lang]")
    if journal:
        parts.append(f'"{journal}"[journal]')
    if age_group and age_group in AGE_MAP:
        parts.append(AGE_MAP[age_group])
    return " AND ".join(f"({p})" if " " in p and "[" not in p else p for p in parts)


# ══════════════════════════════════════════════════════════════════════════════
# 命令：search
# ══════════════════════════════════════════════════════════════════════════════

def cmd_search(args):
    print(f"\n🔍 PubMed 检索中...")
    query = build_query(
        args.query,
        filt=args.filter,
        years=args.years,
        lang=args.lang,
        journal=args.journal,
        age_group=args.age_group,
    )
    print(f"   检索式：{query}")

    # esearch
    esearch_xml = _entrez("esearch.fcgi", {
        "db": "pubmed", "term": query,
        "retmax": args.max, "usehistory": "y", "retmode": "xml"
    })
    if esearch_xml.startswith("__ERROR__"):
        print(f"❌ 检索失败：{esearch_xml}"); return

    root = ET.fromstring(esearch_xml)
    count = int(root.findtext("Count", "0"))
    id_list = [e.text for e in root.findall(".//Id")]
    webenv = root.findtext("WebEnv", "")
    query_key = root.findtext("QueryKey", "")

    print(f"   共找到 {count} 条结果，展示前 {len(id_list)} 条\n")

    if not id_list:
        print("未检索到相关文献，请调整检索词。")
        return

    # efetch 获取摘要
    articles = _fetch_summaries(id_list)
    _print_articles(articles)

    # 可选：保存到 CSV
    if args.output:
        _save_csv(articles, args.output)
        print(f"\n✅ 结果已保存至：{args.output}")


# ══════════════════════════════════════════════════════════════════════════════
# 命令：fetch（批量元数据）
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_summaries(pmid_list: list) -> list:
    """批量获取文章元数据"""
    ids = ",".join(str(p) for p in pmid_list)
    xml_text = _entrez("efetch.fcgi", {
        "db": "pubmed", "id": ids, "rettype": "xml", "retmode": "xml"
    })
    if xml_text.startswith("__ERROR__"):
        print(f"❌ 获取元数据失败：{xml_text}"); return []

    articles = []
    try:
        root = ET.fromstring(xml_text)
        for art in root.findall(".//PubmedArticle"):
            articles.append(_parse_article(art))
    except ET.ParseError as e:
        print(f"❌ XML解析错误：{e}")
    return articles


def _parse_article(art_elem) -> dict:
    """从 XML 解析单篇文章"""
    mc = art_elem.find(".//MedlineCitation")
    article = mc.find(".//Article") if mc is not None else None

    # PMID
    pmid = mc.findtext("PMID", "") if mc else ""

    # 标题
    title = ""
    if article is not None:
        title = "".join(article.find("ArticleTitle").itertext()) if article.find("ArticleTitle") is not None else ""

    # 作者
    authors = []
    if article is not None:
        for auth in article.findall(".//Author"):
            last = auth.findtext("LastName", "")
            first = auth.findtext("ForeName", "")
            if last:
                authors.append(f"{last} {first}".strip())

    # 期刊
    journal = ""
    year = ""
    volume = ""
    issue = ""
    pages = ""
    if article is not None:
        j = article.find(".//Journal")
        if j is not None:
            journal = j.findtext(".//Title", "")
            ji = j.find(".//JournalIssue")
            if ji is not None:
                volume = ji.findtext("Volume", "")
                issue = ji.findtext("Issue", "")
                pd = ji.find("PubDate")
                if pd is not None:
                    year = pd.findtext("Year", pd.findtext("MedlineDate", "")[:4] if pd.findtext("MedlineDate") else "")
        pages = article.findtext(".//MedlinePgn", "")

    # DOI
    doi = ""
    for loc in art_elem.findall(".//ArticleId"):
        if loc.get("IdType") == "doi":
            doi = loc.text or ""
        if loc.get("IdType") == "pmc":
            pass

    # 摘要
    abstract_parts = []
    if article is not None:
        for ab in article.findall(".//AbstractText"):
            label = ab.get("Label", "")
            text = "".join(ab.itertext())
            if label:
                abstract_parts.append(f"{label}: {text}")
            else:
                abstract_parts.append(text)
    abstract = " ".join(abstract_parts)

    # MeSH
    mesh_terms = [d.findtext("DescriptorName", "") for d in art_elem.findall(".//MeshHeading")]

    # 文献类型
    pub_types = [pt.text for pt in art_elem.findall(".//PublicationType") if pt.text]

    return {
        "pmid": pmid,
        "title": title,
        "authors": authors,
        "journal": journal,
        "year": year,
        "volume": volume,
        "issue": issue,
        "pages": pages,
        "doi": doi,
        "abstract": abstract,
        "mesh": mesh_terms,
        "pub_types": pub_types,
    }


def _print_articles(articles: list):
    for i, a in enumerate(articles, 1):
        auth_str = ", ".join(a["authors"][:3]) + (" et al." if len(a["authors"]) > 3 else "")
        print(f"{'─'*70}")
        print(f"[{i}] PMID: {a['pmid']}")
        print(f"    标题：{a['title']}")
        print(f"    作者：{auth_str}")
        print(f"    期刊：{a['journal']} {a['year']};{a['volume']}({a['issue']}):{a['pages']}")
        if a["doi"]:
            print(f"    DOI：{a['doi']}")
        if a["pub_types"]:
            print(f"    类型：{', '.join(a['pub_types'][:3])}")
        if a["abstract"]:
            print(f"    摘要：{a['abstract'][:200]}{'...' if len(a['abstract']) > 200 else ''}")
        print()


def _save_csv(articles: list, path: str):
    import csv
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "pmid", "title", "authors", "journal", "year",
            "volume", "issue", "pages", "doi", "abstract", "mesh", "pub_types"
        ])
        writer.writeheader()
        for a in articles:
            a2 = dict(a)
            a2["authors"] = "; ".join(a["authors"])
            a2["mesh"] = "; ".join(a["mesh"])
            a2["pub_types"] = "; ".join(a["pub_types"])
            writer.writerow(a2)


def cmd_fetch(args):
    print(f"\n📋 获取文章元数据...")
    pmids = [p.strip() for p in args.pmid.split(",")]
    articles = _fetch_summaries(pmids)
    _print_articles(articles)
    if args.output:
        _save_csv(articles, args.output)
        print(f"✅ 已保存至：{args.output}")


# ══════════════════════════════════════════════════════════════════════════════
# 命令：pdf（开放获取下载）
# ══════════════════════════════════════════════════════════════════════════════

def cmd_pdf(args):
    print(f"\n📥 尝试下载开放获取 PDF...")
    out_dir = Path(args.output or "./papers")
    out_dir.mkdir(parents=True, exist_ok=True)

    pmids = [p.strip() for p in args.pmid.split(",")]
    for pmid in pmids:
        print(f"\n  PMID {pmid}：")
        _download_pdf(pmid, out_dir)


def _download_pdf(pmid: str, out_dir: Path):
    # Step 1: 检查 PMC 全文
    xml = _entrez("elink.fcgi", {
        "dbfrom": "pubmed", "db": "pmc", "id": pmid, "retmode": "xml"
    })
    pmc_id = None
    if not xml.startswith("__ERROR__"):
        try:
            root = ET.fromstring(xml)
            for eid in root.findall(".//Id"):
                if eid.text and eid.text != pmid:
                    pmc_id = eid.text
                    break
        except Exception:
            pass

    if pmc_id:
        pdf_url = f"https://www.ncbi.nlm.nih.gov/pmc/articles/PMC{pmc_id}/pdf/"
        print(f"    找到 PMC 全文 PMC{pmc_id}，尝试下载...")
        result = _try_download(pdf_url, out_dir / f"PMC{pmc_id}_{pmid}.pdf")
        if result:
            return

    # Step 2: Unpaywall
    articles = _fetch_summaries([pmid])
    doi = articles[0]["doi"] if articles else ""
    if doi:
        uw_url = f"{UNPAYWALL_URL}/{doi}?email={EMAIL}"
        uw_text = _get(uw_url)
        if not uw_text.startswith("__ERROR__"):
            try:
                uw_data = json.loads(uw_text)
                oa_loc = uw_data.get("best_oa_location")
                if oa_loc and oa_loc.get("url_for_pdf"):
                    pdf_url = oa_loc["url_for_pdf"]
                    print(f"    Unpaywall 找到 OA PDF：{pdf_url}")
                    result = _try_download(pdf_url, out_dir / f"{pmid}.pdf")
                    if result:
                        return
            except Exception:
                pass

    # 无法获取
    doi_link = f"https://doi.org/{doi}" if doi else f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    print(f"    ⚠️  未找到开放获取 PDF。请通过机构访问：{doi_link}")


def _try_download(url: str, save_path: Path) -> bool:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": f"pubmed-clinical-search/1.0 ({EMAIL})"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            content = resp.read()
            if content[:4] == b"%PDF":
                with open(save_path, "wb") as f:
                    f.write(content)
                print(f"    ✅ 已保存：{save_path}")
                return True
            else:
                print(f"    ⚠️  响应不是有效 PDF（可能需要登录）")
                return False
    except Exception as e:
        print(f"    ⚠️  下载失败：{e}")
        return False


# ══════════════════════════════════════════════════════════════════════════════
# 命令：bibtex
# ══════════════════════════════════════════════════════════════════════════════

def cmd_bibtex(args):
    print(f"\n📚 生成 BibTeX 引用...")
    pmids = [p.strip() for p in args.pmid.split(",")]
    articles = _fetch_summaries(pmids)
    bib_entries = []
    for a in articles:
        bib_entries.append(_to_bibtex(a))

    bib_text = "\n\n".join(bib_entries)
    print(bib_text)

    out_path = args.output or "references.bib"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(bib_text)
    print(f"\n✅ BibTeX 已保存至：{out_path}")


def _to_bibtex(a: dict) -> str:
    first_author = a["authors"][0].split()[0] if a["authors"] else "Unknown"
    key = f"{first_author}{a['year']}_{a['pmid']}"

    author_str = " and ".join(a["authors"])
    title = a["title"].replace("{", "\\{").replace("}", "\\}")

    lines = [
        f"@article{{{key},",
        f"  author  = {{{author_str}}},",
        f"  title   = {{{{{title}}}}},",
        f"  journal = {{{a['journal']}}},",
        f"  year    = {{{a['year']}}},",
    ]
    if a["volume"]:
        lines.append(f"  volume  = {{{a['volume']}}},")
    if a["issue"]:
        lines.append(f"  number  = {{{a['issue']}}},")
    if a["pages"]:
        lines.append(f"  pages   = {{{a['pages']}}},")
    if a["doi"]:
        lines.append(f"  doi     = {{{a['doi']}}},")
    lines.append(f"  pmid    = {{{a['pmid']}}},")
    lines.append("}")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# 命令：systematic（系统综述检索）
# ══════════════════════════════════════════════════════════════════════════════

def cmd_systematic(args):
    print(f"\n📊 系统综述检索工作流启动...")
    out_dir = Path(args.output or "./systematic_review")
    out_dir.mkdir(parents=True, exist_ok=True)

    strategies = {
        "主检索（全库）": args.query,
        "高敏感度（MeSH扩展）": f"({args.query}) AND (loattrfree full text[sb])",
        "临床试验子集": f"({args.query}) AND {FILTER_MAP['Clinical Trial']}",
        "综述/Meta分析子集": f"({args.query}) AND ({FILTER_MAP['Systematic Review']} OR {FILTER_MAP['Meta-Analysis']})",
    }

    all_pmids = set()
    prisma_log = [
        f"# PRISMA 系统综述检索记录",
        f"",
        f"**检索时间：** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**检索数据库：** PubMed (MEDLINE)",
        f"**原始检索词：** `{args.query}`",
        f"",
        f"## 检索策略与结果",
        f"",
        f"| 策略 | 检索式 | 检索结果数 |",
        f"|------|--------|-----------|",
    ]

    for name, query in strategies.items():
        if args.years:
            query = build_query(query, years=args.years)
        xml = _entrez("esearch.fcgi", {
            "db": "pubmed", "term": query, "retmax": 10000, "retmode": "xml"
        })
        count = 0
        if not xml.startswith("__ERROR__"):
            try:
                root = ET.fromstring(xml)
                count = int(root.findtext("Count", "0"))
                ids = [e.text for e in root.findall(".//Id")]
                all_pmids.update(ids)
            except Exception:
                pass
        prisma_log.append(f"| {name} | `{query[:60]}...` | {count} |")
        print(f"  {name}：{count} 条")

    prisma_log += [
        f"",
        f"## 去重后合计",
        f"",
        f"- 去重后文献总数：**{len(all_pmids)}** 篇",
        f"",
        f"## PRISMA 筛选流程",
        f"",
        f"```",
        f"识别（Identification）",
        f"  PubMed 检索：{len(all_pmids)} 篇（去重后）",
        f"      ↓",
        f"筛查（Screening）",
        f"  阅读标题/摘要：待人工筛查",
        f"      ↓",
        f"合格性（Eligibility）",
        f"  全文阅读：待人工评估",
        f"      ↓",
        f"纳入（Included）",
        f"  最终纳入：待确定",
        f"```",
        f"",
        f"---",
        f"*由 pubmed-clinical-search 自动生成*",
    ]

    # 保存 PRISMA 日志
    prisma_path = out_dir / "prisma_log.md"
    with open(prisma_path, "w", encoding="utf-8") as f:
        f.write("\n".join(prisma_log))
    print(f"\n✅ PRISMA 记录 → {prisma_path}")

    # 批量获取元数据（分批，每批200）
    print(f"\n📋 批量获取 {len(all_pmids)} 篇文献元数据...")
    pmid_list = list(all_pmids)
    all_articles = []
    batch_size = 200
    for i in range(0, len(pmid_list), batch_size):
        batch = pmid_list[i:i+batch_size]
        print(f"  获取第 {i+1}~{min(i+batch_size, len(pmid_list))} 篇...")
        all_articles.extend(_fetch_summaries(batch))

    csv_path = out_dir / "search_results.csv"
    _save_csv(all_articles, str(csv_path))
    print(f"✅ 检索结果 → {csv_path}（{len(all_articles)} 篇）")
    print(f"\n🎉 系统综述检索完成！输出目录：{out_dir}")


# ══════════════════════════════════════════════════════════════════════════════
# 命令：analyze（PICO 深度分析）
# ══════════════════════════════════════════════════════════════════════════════

def cmd_analyze(args):
    print(f"\n🔬 论文深度分析（PICO 框架）...")
    pmids = [p.strip() for p in args.pmid.split(",")]
    articles = _fetch_summaries(pmids)

    for a in articles:
        report = _generate_analysis(a)
        print(report)
        if args.output:
            out_path = Path(args.output) / f"analysis_{a['pmid']}.md"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(report)
            print(f"✅ 分析报告 → {out_path}")


def _generate_analysis(a: dict) -> str:
    auth_str = ", ".join(a["authors"][:5]) + (" et al." if len(a["authors"]) > 5 else "")
    abstract = a["abstract"]

    lines = [
        f"# 论文深度分析报告",
        f"",
        f"**PMID：** {a['pmid']}",
        f"**标题：** {a['title']}",
        f"**作者：** {auth_str}",
        f"**期刊：** {a['journal']} {a['year']};{a['volume']}({a['issue']}):{a['pages']}",
        f"**DOI：** {a['doi'] or '（未提供）'}",
        f"**文献类型：** {', '.join(a['pub_types'][:3])}",
        f"",
        f"---",
        f"",
        f"## 摘要全文",
        f"",
        abstract if abstract else "（无摘要）",
        f"",
        f"---",
        f"",
        f"## PICO 框架拆解",
        f"",
        f"| 维度 | 内容 | 摘要线索 |",
        f"|------|------|---------|",
        f"| **P** — 研究人群 | 待填写 | 从摘要 Background/Methods 提取 |",
        f"| **I** — 干预措施 | 待填写 | 从摘要 Intervention/Treatment 提取 |",
        f"| **C** — 对照/比较 | 待填写 | 从摘要 Control/Comparison 提取 |",
        f"| **O** — 结局指标 | 待填写 | 从摘要 Outcome/Results 提取 |",
        f"",
        f"> 💡 提示：请根据摘要内容手动补充 PICO 要素，或提供全文后进行更精确分析。",
        f"",
        f"---",
        f"",
        f"## 方法学质量核查（初步）",
        f"",
        f"| 条目 | 评估 | 备注 |",
        f"|------|------|------|",
        f"| 随机化方法 | 待评估 | 查看 Methods 部分 |",
        f"| 分配隐藏 | 待评估 | |",
        f"| 盲法（受试者/研究者/评估者） | 待评估 | |",
        f"| 失访与意向性分析 | 待评估 | |",
        f"| 样本量计算 | 待评估 | |",
        f"| 统计方法 | 待评估 | |",
        f"| 利益冲突声明 | 待评估 | |",
        f"",
        f"---",
        f"",
        f"## MeSH 主题词",
        f"",
    ]
    for m in a["mesh"][:15]:
        if m:
            lines.append(f"- {m}")
    if not a["mesh"]:
        lines.append("（无 MeSH 标引）")

    lines += [
        f"",
        f"---",
        f"",
        f"## 引用（BibTeX）",
        f"",
        f"```bibtex",
        _to_bibtex(a),
        f"```",
        f"",
        f"---",
        f"*由 pubmed-clinical-search 自动生成 — {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
    ]
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# 主入口
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="PubMed 临床文献检索工具 — pubmed-clinical-search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
命令示例：
  搜索：   python pubmed_search.py search --query "AML treatment" --filter RCT --years 5 --max 20
  获取：   python pubmed_search.py fetch --pmid 38901234,38765432
  PDF：    python pubmed_search.py pdf --pmid 38901234 --output ./papers/
  BibTeX： python pubmed_search.py bibtex --pmid 38901234 --output refs.bib
  系统综述：python pubmed_search.py systematic --query "rituximab DLBCL" --years 10 --output ./sr/
  分析：   python pubmed_search.py analyze --pmid 38901234 --output ./analysis/
        """
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # search
    p_search = sub.add_parser("search", help="关键词/MeSH检索")
    p_search.add_argument("--query", "-q", required=True, help="检索词或 MeSH 表达式")
    p_search.add_argument("--filter", "-f", choices=list(FILTER_MAP.keys()), help="文献类型过滤")
    p_search.add_argument("--years", "-y", type=int, help="近N年（整数）")
    p_search.add_argument("--lang", "-l", help="语言代码：en/zh/fr 等")
    p_search.add_argument("--journal", "-j", help="限定期刊名称")
    p_search.add_argument("--age-group", choices=list(AGE_MAP.keys()), help="年龄组")
    p_search.add_argument("--max", "-n", type=int, default=20, help="最大返回数（默认20）")
    p_search.add_argument("--output", "-o", help="保存结果到 CSV 路径")

    # fetch
    p_fetch = sub.add_parser("fetch", help="获取文章元数据")
    p_fetch.add_argument("--pmid", required=True, help="PMID，多个用逗号分隔")
    p_fetch.add_argument("--output", "-o", help="保存到 CSV 路径")

    # pdf
    p_pdf = sub.add_parser("pdf", help="下载开放获取 PDF")
    p_pdf.add_argument("--pmid", required=True, help="PMID，多个用逗号分隔")
    p_pdf.add_argument("--output", "-o", default="./papers", help="下载目录（默认 ./papers）")

    # bibtex
    p_bib = sub.add_parser("bibtex", help="生成 BibTeX 引用")
    p_bib.add_argument("--pmid", required=True, help="PMID，多个用逗号分隔")
    p_bib.add_argument("--output", "-o", default="references.bib", help="输出 .bib 文件路径")

    # systematic
    p_sys = sub.add_parser("systematic", help="系统综述检索工作流")
    p_sys.add_argument("--query", "-q", required=True, help="核心检索词")
    p_sys.add_argument("--years", "-y", type=int, help="限定发表年份范围（近N年）")
    p_sys.add_argument("--output", "-o", default="./systematic_review", help="输出目录")

    # analyze
    p_ana = sub.add_parser("analyze", help="PICO 论文深度分析")
    p_ana.add_argument("--pmid", required=True, help="PMID，多个用逗号分隔")
    p_ana.add_argument("--output", "-o", help="分析报告输出目录")

    args = parser.parse_args()

    cmd_map = {
        "search": cmd_search,
        "fetch": cmd_fetch,
        "pdf": cmd_pdf,
        "bibtex": cmd_bibtex,
        "systematic": cmd_systematic,
        "analyze": cmd_analyze,
    }
    cmd_map[args.cmd](args)


if __name__ == "__main__":
    main()
