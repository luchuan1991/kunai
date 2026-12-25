"""论文链接解析：先判断"这是什么链接"，再决定怎么取。

为什么不能直接 requests.get
--------------------------
用户从微信转来的链接五花八门：公众号文章、arXiv、PubMed、知网、PDF 直链、
甚至一段"帮我复现这篇"的文字里夹着 DOI。一律 GET 的结果是：
* 知网/万方返回登录页 → 把登录页当论文解析 → 完全胡说；
* arXiv 的 abs 页只有摘要，真全文在 /pdf/ 下；
* 微信文章（mp.weixin.qq.com）是二手解读，不是原文。

所以先分类，每类走不同策略，并且**明确告诉用户"我拿到的是什么层级的内容"**：
全文 > 摘要 > 仅元数据 > 不是论文。这个分级必须透出到最终报告里，
否则用户会以为摘要级复现等于全文复现。

合规底线
--------
不实现任何绕过登录/付费墙/验证码的抓取。遇到需要登录的库，直接告诉用户
"请上传 PDF"——这是唯一正确的做法，不是技术不行。
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: UA 用浏览器标识：PubMed/arXiv 对裸 python-requests 会限流，不是因为反爬
_UA = "Mozilla/5.0 (compatible; kunai-repro/1.0; +https://kunai.local)"
#: NCBI E-utilities：官方公开接口，比抓 PubMed 网页稳定（网页会对云主机返回 203/风控页）
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
MAX_BYTES = 12 * 1024 * 1024
TIMEOUT = 25


def _ssl_ctx():
    """构造 SSL 上下文。

    为什么必须显式处理：Windows 上 Python 常找不到系统根证书
    （``get_default_verify_paths().cafile`` 返回 None），于是所有 HTTPS 报
    ``CERTIFICATE_VERIFY_FAILED``。见过太多项目在这里直接 ``verify=False``——
    那等于关掉中间人防护，比连不上更糟。

    正确做法：优先用 certifi 的证书链；**绝不降级为不校验**。
    真的全都没有时，宁可让这一步失败并如实告知，也不要静默放行。
    """
    import ssl

    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    ctx = ssl.create_default_context()
    if ssl.get_default_verify_paths().cafile:
        return ctx
    return ctx          # 仍要校验；只是可能因为系统缺证书而失败（会被转成人话）

#: 内容层级。最终报告必须标出这个值，避免"摘要级复现"被当成"全文复现"
LEVEL_FULL = "full_text"
LEVEL_ABSTRACT = "abstract"
LEVEL_META = "metadata_only"
LEVEL_NONE = "not_paper"

#: 已知需要登录的库：识别出来直接给"请上传 PDF"，不做任何绕过尝试
PAYWALL_HOSTS = {
    "kns.cnki.net": "知网",
    "www.cnki.net": "知网",
    "d.wanfangdata.com.cn": "万方",
    "www.wanfangdata.com.cn": "万方",
    "www.cqvip.com": "维普",
    "www.ncbi.nlm.nih.gov": "PubMed（仅摘要）",
    "link.springer.com": "Springer（多为付费）",
    "www.sciencedirect.com": "Elsevier（付费）",
    "onlinelibrary.wiley.com": "Wiley（付费）",
    "pubs.acs.org": "ACS（付费）",
}

#: 二手解读平台：能读到文字，但不是原文，不能作为复现依据
SECONDARY_HOSTS = {"mp.weixin.qq.com": "微信公众号文章", "zhuanlan.zhihu.com": "知乎专栏",
                   "www.xiaohongshu.com": "小红书", "www.bilibili.com": "B站"}


@dataclass
class ParsedLink:
    url: str
    kind: str                     # arxiv | biorxiv | pmc | pubmed | pdf | doi | paywall | secondary | unknown
    level: str                    # LEVEL_*
    hint: str = ""                # 给用户的人话解释
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: str = ""
    journal: str = ""
    doi: str = ""
    pmid: str = ""
    pmcid: str = ""
    abstract: str = ""
    fulltext: str = ""
    #: 论文方法学关键信息（由结构化步骤填充）
    methods: dict = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


# ---------------------------------------------------------------------------
# 分类
# ---------------------------------------------------------------------------
def classify(url: str) -> tuple[str, str, str]:
    """返回 (kind, level, hint)。纯函数，可单测，不发网络请求。"""
    raw = (url or "").strip()
    if not raw:
        return "unknown", LEVEL_NONE, "没有识别到链接"
    if raw.startswith("10.") and "/" in raw:        # 裸 DOI
        return "doi", LEVEL_ABSTRACT, "这是 DOI，将按 DOI 反查元数据"
    if not raw.lower().startswith(("http://", "https://")):
        return "unknown", LEVEL_NONE, "不是有效链接"

    try:
        u = urllib.parse.urlparse(raw)
    except ValueError:
        return "unknown", LEVEL_NONE, "链接格式不正确"
    host = (u.hostname or "").lower()
    path = u.path.lower()

    # 顺序很重要：先认能出全文的，再认只能出摘要的，最后认不能用的
    if host in ("arxiv.org", "www.arxiv.org"):
        if path.endswith(".pdf") or "/pdf/" in path:
            return "arxiv", LEVEL_FULL, "arXiv 全文 PDF"
        return "arxiv", LEVEL_ABSTRACT, "arXiv 摘要页（会自动找对应 PDF）"
    if host in ("www.biorxiv.org", "biorxiv.org"):
        return "biorxiv", LEVEL_FULL if path.endswith(".full.pdf") else LEVEL_ABSTRACT, "bioRxiv"
    if host in ("pmc.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov") and "/pmc/" in path:
        return "pmc", LEVEL_FULL, "PubMed Central 全文"
    if host in ("pubmed.ncbi.nlm.nih.gov",) or (
            host == "www.ncbi.nlm.nih.gov" and "/pubmed/" in path):
        return "pubmed", LEVEL_ABSTRACT, "PubMed 摘要页（无全文，将取摘要与元数据）"
    if host in PAYWALL_HOSTS:
        return "paywall", LEVEL_META, (
            f"{PAYWALL_HOSTS[host]}需要登录或付费，平台不绕过：请把论文 PDF 发给我，"
            "或提供 arXiv / PMC 的公开版本链接")
    if host in SECONDARY_HOSTS:
        return "secondary", LEVEL_META, (
            f"这是{SECONDARY_HOSTS[host]}，属于二手解读而非论文原文，"
            "只能提取线索，不能作为复现依据")
    if path.endswith(".pdf"):
        return "pdf", LEVEL_FULL, "PDF 直链"
    return "unknown", LEVEL_META, "未识别的链接类型，将尝试按通用网页解析"


# ---------------------------------------------------------------------------
# 抓取
# ---------------------------------------------------------------------------
def check_url(url: str) -> tuple[bool, str]:
    """SSRF 防线：只允许公网的 http/https，且解析出的每个 IP 都必须是公网地址。

    为什么必须做：用户粘进来的链接是外部输入，``http://127.0.0.1:8011/api/...``
    或 ``http://169.254.169.254/latest/meta-data/`` 会让服务端自己替攻击者发请求，
    拿到内网接口与云主机元数据（也就是凭据）。这里按**解析后的 IP**判断，
    而不是按主机名——``localhost``、自定义域名、十六进制 IP 都能绕过字符串匹配。
    """
    try:
        u = urllib.parse.urlparse(url)
    except ValueError:
        return False, "链接格式不正确"
    if u.scheme not in ("http", "https"):
        return False, "只抓取 http/https 链接"
    host = (u.hostname or "").strip().lower()
    if not host:
        return False, "链接缺少主机名"
    try:
        infos = socket.getaddrinfo(host, u.port or (443 if u.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False, "域名解析失败"
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False, "地址无法识别"
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False, "该地址指向内网或保留网段，已拒绝抓取"
    return True, ""


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    """重定向也要过一遍 check_url：公网 URL 302 到 169.254.169.254 是经典绕过。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        ok, why = check_url(newurl)
        if not ok:
            raise urllib.error.URLError(f"重定向被拒绝：{why}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


#: opener 上挂 HTTPSHandler 传 SSL 上下文：``OpenerDirector.open()`` 没有 context 参数，
#: 写成 ``_OPENER.open(req, context=...)`` 会抛 TypeError，表现为"抓取总是失败"。
_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_ssl_ctx()), _GuardedRedirect)


def fetch(url: str, max_bytes: int = MAX_BYTES) -> tuple[bytes | None, str]:
    """取内容。返回 (bytes, error)。错误一律转成人话，不抛给上层。"""
    ok, why = check_url(url)
    if not ok:
        return None, why
    req = urllib.request.Request(url, headers={"User-Agent": _UA,
                                               "Accept": "text/html,application/pdf,*/*"})
    try:
        with _OPENER.open(req, timeout=TIMEOUT) as r:
            return r.read(max_bytes), ""
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return None, "链接要求登录或无访问权限（平台不绕过付费墙）"
        if exc.code == 404:
            return None, "链接已失效（404）"
        return None, f"对方服务器返回 {exc.code}"
    except urllib.error.URLError as exc:
        reason = str(getattr(exc, "reason", exc))
        low = reason.lower()
        if "certificate" in low:
            return None, "HTTPS 证书校验失败（本机缺根证书），请安装 certifi 后重试"
        if "timed out" in low:
            return None, "链接超时，对方服务器无响应"
        return None, f"无法访问：{reason[:80]}"
    except (TimeoutError, OSError) as exc:
        return None, f"网络异常：{type(exc).__name__}"


def _text_of(raw: bytes | str) -> str:
    """HTML → 纯文本。不引 bs4：这里只需要去标签 + 压空白，正则足够。

    接受 str 也接受 bytes：调用方有的地方已经 decode 过，有的没有，
    强制一种会让每个调用点都写一遍转换（踩过 AttributeError: 'str' has no decode）。
    """
    if isinstance(raw, bytes):
        try:
            s = raw.decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            s = raw.decode("latin-1", "ignore")
    else:
        s = str(raw)
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</h[1-6]>", "\n", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
         .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _abstract_from_body(html: str) -> str:
    """从正文结构里取摘要。

    为什么不能只靠 meta：PMC / 部分期刊只给 `citation_title`，摘要放在
    `<section class="abstract">` 或 `<div id="abstract">` 里。只读 meta 的结果是
    "全文页被判成仅元数据"——用户看到"只拿到元数据"会以为抓取失败。
    """
    for pat in (
        r'(?is)<section[^>]*class="[^"]*\babstract\b[^"]*"[^>]*>(.*?)</section>',
        r'(?is)<div[^>]*id="abstract"[^>]*>(.*?)</div>\s*(?:<div|<section|</article)',
        r'(?is)<section[^>]*id="abstract"[^>]*>(.*?)</section>',
        r'(?is)<h2[^>]*>\s*Abstract\s*</h2>(.*?)(?:<h2|</section)',
    ):
        m = re.search(pat, html)
        if m:
            text = _text_of(m.group(1))
            # 去掉开头的 "Abstract" 字样与过短片段
            text = re.sub(r"^\s*abstract\s*", "", text, flags=re.I).strip()
            if len(text) > 120:
                return text[:4000]
    return ""


def _meta(html: str, key: str) -> str:
    """取 <meta name/property=key content=...>。学术站点都靠这套标元数据。"""
    for pat in (
        rf'<meta[^>]+name=["\']{re.escape(key)}["\'][^>]+content=["\']([^"\']*)',
        rf'<meta[^>]+property=["\']{re.escape(key)}["\'][^>]+content=["\']([^"\']*)',
        rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:name|property)=["\']{re.escape(key)}',
    ):
        m = re.search(pat, html, re.I)
        if m:
            return _text_of(m.group(1).encode("utf-8", "ignore"))
    return ""


def extract_pdf_text(raw: bytes) -> tuple[str, str]:
    """PDF → 文本。返回 (text, error)。

    用 PyMuPDF（环境里已有）；没有就明确说"解析不了"，不要静默返回空串——
    空正文会让后续结构化步骤编出一篇不存在的论文。
    """
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore # noqa: F401
        except ImportError:
            return "", "缺少 PDF 解析组件（pymupdf），请安装或改用文本链接"
    import io

    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        return "", f"PDF 打不开：{type(exc).__name__}"
    pages = []
    for i, page in enumerate(doc):
        if i >= 40:            # 只看前 40 页：方法学不会在第 200 页
            break
        pages.append(page.get_text())
    text = "\n".join(pages).strip()
    if len(text) < 200:
        return text, "PDF 几乎无文字层（可能是扫描件），需先 OCR"
    return text, ""


# ---------------------------------------------------------------------------
# 解析主流程
# ---------------------------------------------------------------------------
def parse(url: str, workdir: Path | None = None) -> ParsedLink:
    """完整解析：分类 → 抓取 → 抽元数据 → 判断内容层级。

    **永不抛异常**：每种失败都填进 ``error``，让上游决定怎么向用户解释。
    """
    kind, level, hint = classify(url)
    p = ParsedLink(url=url, kind=kind, level=level, hint=hint)
    if kind in ("paywall", "secondary"):
        p.level = LEVEL_META
        return p
    if kind == "doi":
        _fill_by_doi(p, url.strip())
        return p
    if kind == "pubmed":
        # 先走 E-utilities（官方接口，能拿摘要与 PMCID，有 PMC 记录时再取免费全文）；
        # 网页本身经常被返回 203/风控页，抓网页做不了 PubMed。
        pmid = _pmid_from_url(url)
        if pmid and _fill_pubmed_eutils(p, pmid):
            return p
    if kind == "unknown" and level == LEVEL_NONE:
        p.error = hint
        return p

    raw, err = fetch(url)
    if err:
        p.error = err
        p.level = LEVEL_NONE
        return p
    if not raw:
        p.error = "对方返回空内容"
        p.level = LEVEL_NONE
        return p

    if raw[:4] == b"%PDF":
        text, perr = extract_pdf_text(raw)
        if workdir:
            workdir.mkdir(parents=True, exist_ok=True)
            (workdir / "source.pdf").write_bytes(raw)
        p.fulltext = text
        p.level = LEVEL_FULL if text and not perr else LEVEL_META
        p.error = perr
        _guess_title_from_text(p)
        return p

    html = raw.decode("utf-8", "ignore")

    if kind == "arxiv":
        _fill_arxiv(p, html, url)
    elif kind == "pubmed" or kind == "pmc":
        _fill_pubmed(p, html)
        if kind == "pmc":
            m = re.search(r"/(PMC\d+)", url, re.I)
            if m and not p.fulltext:
                _fill_pmc_fulltext(p, m.group(1).upper())
        if kind == "pubmed":
            if not p.title and not p.abstract:
                p.error = ("PubMed 页面未返回论文内容（可能被访问限制），"
                           "请改用 PMC 链接或上传论文 PDF")
                p.level = LEVEL_NONE
                return p
            p.level = LEVEL_ABSTRACT
    elif kind == "biorxiv":
        _generic_fill(p, html)
    else:
        _generic_fill(p, html)

    # 摘要页且没拿到全文 → 尝试补全文（仅 arXiv 有稳定规律）
    if p.level == LEVEL_ABSTRACT and p.kind == "arxiv" and not p.fulltext:
        m = re.search(r"arxiv\.org/abs/([\w.\-/]+)", p.url)
        if m:
            pdf_url = f"https://arxiv.org/pdf/{m.group(1)}"
            raw2, err2 = fetch(pdf_url)
            if raw2 and raw2[:4] == b"%PDF":
                text, _ = extract_pdf_text(raw2)
                if text:
                    p.fulltext = text
                    p.level = LEVEL_FULL

    # 反爬/风控页必须识别出来。否则标题会变成 "Checking your browser"，
    # 后续还会拿这句话去做方案匹配——比直接失败更误导人。
    low = html[:4000].lower()
    if any(k in low for k in ("recaptcha", "checking your browser", "cf-browser-verification",
                              "just a moment", "访问验证", "人机验证")):
        p.error = "对方站点触发了人机验证，无法直接抓取（平台不绕过）"
        p.title = ""
        p.level = LEVEL_META
        return p

    if not p.title:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if m:
            p.title = _text_of(m.group(1))[:300]

    # 层级按**实际拿到的内容**定级，而不是按链接类型猜。
    # 之前 PMC 全文页被判成 metadata_only，报告里写"只拿到元数据"，
    # 而实际上摘要读到了 1755 字——这会让用户低估我们的能力，也会误判方案匹配。
    if p.level != LEVEL_FULL:
        if p.abstract and len(p.abstract) > 200:
            p.level = LEVEL_ABSTRACT
        elif p.title:
            p.level = LEVEL_META
    return p


def _generic_fill(p: ParsedLink, html: str) -> None:
    p.title = p.title or _meta(html, "citation_title") or _meta(html, "og:title")
    p.journal = p.journal or _meta(html, "citation_journal_title")
    p.year = p.year or (_meta(html, "citation_date")
                        or _meta(html, "citation_publication_date"))[:4]
    p.doi = p.doi or _meta(html, "citation_doi")
    p.abstract = (p.abstract or _meta(html, "citation_abstract")
                  or _abstract_from_body(html) or _meta(html, "description"))
    authors = re.findall(r'<meta[^>]+name=["\']citation_author["\'][^>]+content=["\']([^"\']*)',
                         html, re.I)
    if authors:
        p.authors = [_text_of(a.encode("utf-8", "ignore")) for a in authors][:20]


def _fill_arxiv(p: ParsedLink, html: str, url: str) -> None:
    p.title = _meta(html, "citation_title") or _meta(html, "og:title")
    p.abstract = _meta(html, "citation_abstract")
    p.year = (_meta(html, "citation_date") or "")[:4]
    m = re.search(r"arxiv\.org/abs/([\w.\-/]+)", url)
    if m:
        p.doi = "arXiv:" + m.group(1)
    authors = re.findall(r'<meta[^>]+name=["\']citation_author["\'][^>]+content=["\']([^"\']*)',
                         html, re.I)
    p.authors = [_text_of(a.encode("utf-8", "ignore")) for a in authors][:20]


def _pmid_from_url(url: str) -> str:
    m = (re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{6,9})", url)
         or re.search(r"/(\d{6,9})/?\s*$", url))
    return m.group(1) if m else ""


def _node_text(node) -> str:
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip() if node is not None else ""


def _fill_pubmed_eutils(p: ParsedLink, pmid: str) -> bool:
    """走 NCBI E-utilities 取 PubMed 元数据、摘要与 PMCID。

    PubMed 网页对云主机/非浏览器常返回 203 或风控页（抓网页会把文献误判成
    "需要登录或无权限"）；E-utilities 是官方公开接口，能稳定拿到摘要与 PMCID，
    有 PMC 记录时再自动取免费全文。
    """
    q = urllib.parse.urlencode({"db": "pubmed", "id": pmid, "retmode": "xml"})
    raw, err = fetch(EUTILS + "efetch.fcgi?" + q)
    if err or not raw:
        return False
    try:
        import xml.etree.ElementTree as ET

        root = ET.fromstring(raw)
    except Exception:  # noqa: BLE001
        return False
    p.pmid = pmid
    p.title = _node_text(root.find(".//ArticleTitle"))[:300] or p.title
    parts = [_node_text(x) for x in root.iter("AbstractText")]
    p.abstract = " ".join(x for x in parts if x)[:4000]
    p.journal = _node_text(root.find(".//Journal/Title"))
    p.year = (_node_text(root.find(".//JournalIssue/PubDate/Year"))
              or _node_text(root.find(".//JournalIssue/PubDate/MedlineDate")))[:4]
    ids = {a.get("IdType"): (a.text or "").strip() for a in root.iter("ArticleId") if a.text}
    p.doi = ids.get("doi", "")
    p.pmcid = ids.get("pmc", "")
    p.authors = [
        " ".join(x for x in (_node_text(a.find("LastName")),
                             _node_text(a.find("Initials"))) if x)
        for a in root.iter("Author")
    ][:20]
    p.authors = [a for a in p.authors if a]
    if not p.title and not p.abstract:
        return False
    p.error = ""
    if p.pmcid and _fill_pmc_fulltext(p, p.pmcid):
        return True
    p.level = LEVEL_ABSTRACT if len(p.abstract) > 200 else LEVEL_META
    p.hint = ("PubMed 仅摘要（该记录没有 PMC 免费全文）；"
              "上传论文 PDF 或提供 PMC 链接可做全文级复现"
              if len(p.abstract) > 200 else "PubMed 仅元数据")
    return True


def _fill_pmc_fulltext(p: ParsedLink, pmcid: str) -> bool:
    """从 PMC（NCBI efetch）取免费全文并转纯文本；失败时保留摘要级结果。"""
    q = urllib.parse.urlencode({"db": "pmc", "id": pmcid, "retmode": "xml"})
    raw, err = fetch(EUTILS + "efetch.fcgi?" + q)
    if err or not raw:
        return False
    try:
        import xml.etree.ElementTree as ET

        root = ET.fromstring(raw)
    except Exception:  # noqa: BLE001
        return False
    body = root.find(".//body")
    if body is None:
        return False
    text = _text_of(ET.tostring(body, encoding="unicode"))
    if len(text) < 400:
        return False
    p.fulltext = text[:200000]
    p.pmcid = pmcid
    p.level = LEVEL_FULL
    p.hint = f"PubMed 记录，已自动获取 PMC 免费全文（{pmcid}）"
    return True


def _fill_pubmed(p: ParsedLink, html: str) -> None:
    p.title = _meta(html, "citation_title") or _meta(html, "og:title")
    p.journal = _meta(html, "citation_journal_title")
    p.year = (_meta(html, "citation_date") or "")[:4]
    p.doi = _meta(html, "citation_doi")
    p.abstract = (_meta(html, "citation_abstract") or _abstract_from_body(html)
                  or _meta(html, "description") or _meta(html, "og:description"))
    m = re.search(r"/(\d{6,9})/?", p.url)
    if m:
        p.pmid = m.group(1)
    authors = re.findall(r'<meta[^>]+name=["\']citation_author["\'][^>]+content=["\']([^"\']*)',
                         html, re.I)
    p.authors = [_text_of(a.encode("utf-8", "ignore")) for a in authors][:20]


def _fill_by_doi(p: ParsedLink, doi: str) -> None:
    """用 Crossref 反查元数据（公开接口，无需 key）。"""
    api = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
    raw, err = fetch(api)
    if err or not raw:
        p.error = err or "DOI 反查失败"
        return
    try:
        msg = json.loads(raw.decode("utf-8"))["message"]
    except (ValueError, KeyError):
        p.error = "DOI 反查返回格式异常"
        return
    p.title = (msg.get("title") or [""])[0]
    p.doi = doi
    p.year = str((msg.get("issued", {}).get("date-parts") or [[""]])[0][0])
    p.journal = (msg.get("container-title") or [""])[0]
    p.authors = [f"{a.get('given', '')} {a.get('family', '')}".strip()
                 for a in (msg.get("author") or [])][:20]
    p.abstract = re.sub(r"<[^>]+>", " ", msg.get("abstract") or "").strip()
    p.level = LEVEL_ABSTRACT if p.abstract else LEVEL_META


def _guess_title_from_text(p: ParsedLink) -> None:
    """PDF 抽完文本后，用前几行猜标题。

    为什么不用第一行：期刊模板第一行常是 "Original Article" 或栏目标签，
    标题一般在 2–6 行之间，且是前几行里最长的那一行。
    """
    lines = [ln.strip() for ln in (p.fulltext or "").splitlines()[:20] if ln.strip()]
    cand = [ln for ln in lines[1:8] if 12 <= len(ln) <= 220]
    if cand:
        p.title = max(cand, key=len)[:300]


# ---------------------------------------------------------------------------
# 方法学要点抽取（规则版，供上层结构化时兜底）
# ---------------------------------------------------------------------------
METHOD_PATTERNS = {
    "design": r"(retrospective|prospective|randomi[sz]ed|cross-sectional|case-control"
              r"|cohort|回顾性|前瞻性|随机|横断面|病例对照|队列)",
    "n_patients": r"(?:n\s*=\s*|total of\s+|enrolled\s+)(\d{2,6})"
                  r"|(\d{2,6})\s*(?:patients|participants|subjects|例|名患者)",
    "metrics": r"(AUC|AUROC|C-index|accuracy|sensitivity|specificity|F1|RMSE|ICC"
               r"|Harrell|NRI|IDI|DCA|calibration)",
    "split": r"(train(?:ing)?\s*[/:]\s*test|training set|validation set|external validation"
              r"|5-fold|10-fold|交叉验证|外部验证)",
    # 模态词必须带词边界：不加边界时 PET 会命中 "phase"\"competition"，
    # CT 会命中 "function"——一篇物理论文被识别成"CT+PET 影像"，是硬伤。
    # 全部用非捕获组 (?:...)：多组会让 re.findall 返回 tuple，取 .lower() 直接炸。
    "modality": r"(?i)\b(?:radiomics|genomic|transcriptom|patholog\w*"
                 r"|MRI|CT|PET|ultrasound)\b|影像组学|基因组|转录组|病理|超声",
    "stats": r"(LASSO|Cox|logistic|nomogram|random forest|XGBoost|LightGBM|SVM"
              r"|nomogram|列线图|随机森林)",
}


def extract_methods(text: str) -> dict[str, Any]:
    """从全文/摘要里抓方法学要点。

    这是**规则兜底**，不是最终结论：真正的结构化由 LLM 步骤做，但规则版能
    在无模型时给出可用的最小信息，也让 LLM 的输出有可核对的对象。
    """
    body = (text or "")[:60000]
    out: dict[str, Any] = {}
    m = re.search(METHOD_PATTERNS["n_patients"], body, re.I)
    if m:
        val = m.group(1) or m.group(2)
        out["n_patients"] = int(val) if val else None
    for key in ("design", "split", "modality"):
        hits = sorted(set(x.lower() for x in re.findall(METHOD_PATTERNS[key], body, re.I)))
        if hits:
            out[key] = hits[:6]
    hits = sorted(set(x.upper() for x in re.findall(METHOD_PATTERNS["metrics"], body)))
    if hits:
        out["metrics"] = hits[:10]
    hits = sorted(set(x for x in re.findall(METHOD_PATTERNS["stats"], body, re.I)))
    if hits:
        out["models"] = hits[:8]
    # 有没有公开数据/代码：决定"能不能真复现"
    out["mentions_code"] = bool(re.search(
        r"(github\.com|code is available|source code|代码已公开|开源)", body, re.I))
    out["mentions_data"] = bool(re.search(
        r"(data (?:are|is) available|publicly available|数据可获取|公开数据集|dryad|zenodo)",
        body, re.I))
    return out
