"""Read personal-library metadata from Zotero on this machine."""
from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .manuscript import tex


class ZoteroUnavailable(RuntimeError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = build_opener(ProxyHandler({}), _NoRedirect())
_api = "http://127.0.0.1:23119/api/users/0/items/top"
_key = re.compile(r"[A-Z0-9]{8}")


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _reference(item):
    data = item.get("data", {})
    key = data.get("key", "")
    title = _text(data.get("title"))
    if not _key.fullmatch(key) or not title or data.get("itemType") in {"note", "attachment", "annotation"}:
        return None
    creators = data.get("creators", [])
    preferred = [c for c in creators if c.get("creatorType") in {"author", "editor"}] or creators
    authors = [(_text(c.get("name")) or " ".join(filter(None, [_text(c.get("lastName")),
               _text(c.get("firstName"))]))) for c in preferred]
    authors = [name for name in authors if name]
    date = _text(data.get("date"))
    year = re.search(r"\b\d{4}\b", date)
    year = year[0] if year else ""
    venue = next((_text(data.get(field)) for field in ("publicationTitle", "bookTitle", "proceedingsTitle",
                  "conferenceName", "publisher", "university", "institution", "websiteTitle")
                  if _text(data.get(field))), "")
    volume, issue, pages = (_text(data.get(field)) for field in ("volume", "issue", "pages"))
    location = volume + (f"({issue})" if issue else "") + (f":{pages}" if pages and (volume or issue) else pages)
    doi = _text(data.get("DOI"))
    url = _text(data.get("url"))
    locator = "doi:" + doi if doi else url
    citation = " ".join(part.rstrip(".") + "." for part in
                        (", ".join(authors), title, venue, year, location, locator) if part)
    return dict(key="zotero-" + key, title=title, year=year, authors=authors, venue=venue,
                bibitem=r"\bibitem{zotero-" + key + "} " + tex(citation))


def search(query, start):
    params = dict(format="json", itemType="-attachment || note || annotation", limit=25,
                  sort="dateModified", direction="desc", start=start)
    if query:
        params.update(q=query, qmode="titleCreatorYear")
    request = Request(_api + "?" + urlencode(params), headers={
        "Accept": "application/json", "Zotero-API-Version": "3",
    })
    try:
        with _opener.open(request, timeout=3) as response:
            total = int(response.headers.get("Total-Results", "0"))
            payload = json.loads(response.read(4_000_000))
    except HTTPError as exc:
        if exc.code in (403, 503):
            raise ZoteroUnavailable("请在 Zotero → 设置 → 高级中开启「允许本机其他应用与 Zotero 通信」，再重试。") from exc
        raise ZoteroUnavailable("Zotero 本机接口暂不可用，请检查 Zotero 设置后重试。") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ZoteroUnavailable("请打开这台电脑上的 Zotero，再重试。") from exc
    except (ValueError, TypeError) as exc:
        raise ZoteroUnavailable("Zotero 返回了无法读取的文献列表。") from exc
    if not isinstance(payload, list):
        raise ZoteroUnavailable("Zotero 返回了无法读取的文献列表。")
    refs = [_reference(item) for item in payload]
    end = start + len(payload)
    return dict(items=[ref for ref in refs if ref], total=total, next=end if end < total and payload else None)
