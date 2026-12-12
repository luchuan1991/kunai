#!/usr/bin/env python3
"""
Web search helper — DuckDuckGo fallback for CNKI, Wanfang, guidelines, grey literature.
Use as supplementary source when PubMed/OpenAlex lack coverage (e.g., Chinese-language publications).

Usage:
    python web_search_ref.py --query "中国 CKD 流行病学 2024" --max 10
    python web_search_ref.py --query "KDIGO guideline chronic kidney disease 2025" --max 5

No external dependencies — uses only Python standard library.
"""

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SEARCH_URL = "https://lite.duckduckgo.com/lite/"
MAX_RETRIES = 2
RETRY_DELAY = 2.0


def _get(url: str, timeout: int = 15) -> str:
    """GET with retry."""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)
    raise last_error


def search_web(query: str, max_results: int = 10) -> dict:
    """Search DuckDuckGo Lite and extract structured results.

    Returns:
        {"count": int, "results": [{title, url, snippet, domain, source}]}
    """
    params = urllib.parse.urlencode({"q": query})
    url = f"{SEARCH_URL}?{params}"
    html_content = _get(url, timeout=20)

    results = []
    # Pattern: link → title + URL, followed by snippet
    link_pattern = re.compile(
        r'<a[^>]*rel="nofollow"[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        re.DOTALL
    )
    snippet_pattern = re.compile(
        r'<td class="result-snippet"[^>]*>(.*?)</td>',
        re.DOTALL
    )

    # Find all link blocks
    for match in link_pattern.finditer(html_content):
        if len(results) >= max_results:
            break
        url = match.group(1)
        title = html.unescape(re.sub(r'<[^>]+>', '', match.group(2))).strip()

        # Filter out noise
        if not title or len(title) < 8:
            continue
        if any(skip in url.lower() for skip in ["duckduckgo.com", "://ad", ".googlead"]):
            continue

        # Look for nearest snippet after this link
        snippet = ""
        near_context = html_content[match.end():match.end() + 2000]
        snip_match = snippet_pattern.search(near_context)
        if snip_match:
            snippet = html.unescape(re.sub(r'<[^>]+>', '', snip_match.group(1)))[:300]

        # Extract domain
        domain_match = re.search(r'https?://(?:www\.)?([^/]+)', url)
        domain = domain_match.group(1) if domain_match else ""

        results.append({
            "title": title,
            "url": url,
            "snippet": snippet or "(no preview available)",
            "domain": domain,
            "source": "WebSearch",
            "verified": False,
        })

    return {"count": len(results), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DuckDuckGo web search helper")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--max", type=int, default=10, dest="max_results", help="Max results (default: 10)")
    parser.add_argument("--output", help="Output JSON file path")
    args = parser.parse_args()

    print(f"Searching web: {args.query[:80]}...", file=sys.stderr)
    result = search_web(args.query, args.max_results)

    print(f"Found {result['count']} results.", file=sys.stderr)
    for i, r in enumerate(result["results"][:3], 1):
        print(f"  [{i}] {r['domain']} — {r['title'][:60]}", file=sys.stderr)

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"✓ Saved to {args.output}", file=sys.stderr)
    else:
        print(output)
