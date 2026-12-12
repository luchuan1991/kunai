#!/usr/bin/env python3
"""
OpenAlex API search — free, no key required, 250M+ scholarly works.
Ideal for cross-disciplinary literature discovery and open-access links.

Usage:
    python openalex_search.py --query "chronic kidney disease machine learning" --max 30 --since 2023
    python openalex_search.py --query "TCM kidney syndrome AI" --max 10 --sort citedness --output results.json

No external dependencies — uses only Python standard library.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.openalex.org/works"
MAX_RETRIES = 3
RETRY_DELAY = 1.5


def _api_request(url: str, timeout: int = 30) -> bytes:
    """GET with retry + backoff."""
    last_error = None
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "OpenAlexSearch/2.0 (mailto:noreply@example.com)")
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            last_error = e
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * (2 ** (attempt - 1)))
    raise last_error


def search_openalex(query: str, max_results: int = 20,
                    since_year: int = None, sort: str = "citedness",
                    article_types: list = None) -> dict:
    """Search OpenAlex with pagination support.

    Args:
        query: search string (natural language)
        max_results: return at most N results
        since_year: publication year lower bound
        sort: "citedness" (most-cited first) or "date" (newest first)
        article_types: filter by type, e.g. ["journal-article", "review"]
    """
    all_results = []
    cursor = "*"
    fetched_count = 0
    filters = []

    if since_year:
        filters.append(f"from_publication_date:{since_year}-01-01")
    if article_types:
        type_filter = ",".join(article_types)
        filters.append(f"type:{type_filter}")

    per_page = min(max_results, 200)

    while cursor and len(all_results) < max_results:
        params = {
            "search": query,
            "per_page": per_page,
            "cursor": cursor,
            "sort": f"cited_by_count:desc" if sort == "citedness" else f"publication_date:desc",
        }
        if filters:
            params["filter"] = ",".join(filters)
        url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"
        data = json.loads(_api_request(url).decode())

        for work in data.get("results", []):
            if len(all_results) >= max_results:
                break
            all_results.append(_parse_work(work))
            fetched_count += 1

        cursor = data.get("meta", {}).get("next_cursor")
        if cursor:
            time.sleep(0.15)  # Polite rate limit

    total_count = data.get("meta", {}).get("count", 0)
    return {"count": total_count, "returned": len(all_results), "results": all_results}


def _parse_work(work: dict) -> dict:
    """Extract structured metadata from an OpenAlex Work object."""
    authors = [a.get("author", {}).get("display_name", "")
               for a in work.get("authorships", [])
               if a.get("author", {}).get("display_name")]

    source = (work.get("primary_location") or {}).get("source") or {}
    journal = source.get("display_name", "")

    ids = work.get("ids", {}) or {}
    doi = (ids.get("doi") or "").replace("https://doi.org/", "")
    pmid = (ids.get("pmid") or "").replace("https://pubmed.ncbi.nlm.nih.gov/", "")

    # Reconstruct abstract from inverted index
    inverted = work.get("abstract_inverted_index") or {}
    abstract = _reconstruct_abstract(inverted)[:600]

    # Concepts / keywords
    concepts = [c.get("display_name", "") for c in work.get("concepts", [])[:5]]

    return {
        "id": work.get("id", "").split("/")[-1],
        "title": work.get("title", ""),
        "authors": authors[:8],
        "first_author": authors[0] if authors else "",
        "journal": journal,
        "year": str(work.get("publication_year", "")),
        "doi": doi,
        "pmid": pmid,
        "type": work.get("type", ""),
        "abstract": abstract,
        "concepts": concepts,
        "cited_by": work.get("cited_by_count", 0),
        "oa_url": (work.get("open_access") or {}).get("oa_url", ""),
        "source": "OpenAlex",
        "verified": True,
    }


def _reconstruct_abstract(inverted_index: dict) -> str:
    """Reconstruct continuous text from OpenAlex inverted index."""
    if not inverted_index:
        return ""
    word_positions = [(pos, word) for word, positions in inverted_index.items() for pos in positions]
    word_positions.sort()
    return " ".join(w for _, w in word_positions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OpenAlex literature search")
    parser.add_argument("--query", required=True, help="Search query (natural language)")
    parser.add_argument("--max", type=int, default=20, dest="max_results", help="Max results (default: 20)")
    parser.add_argument("--since", type=int, help="Earliest publication year")
    parser.add_argument("--sort", choices=["citedness", "date"], default="citedness",
                        help="Sort by citedness or date")
    parser.add_argument("--type", dest="article_types", default="journal-article,review",
                        help="Article types, comma-separated (default: journal-article,review)")
    parser.add_argument("--output", help="Output JSON file path")
    args = parser.parse_args()

    types = [t.strip() for t in args.article_types.split(",")] if args.article_types else None

    print(f"Searching OpenAlex: {args.query[:80]}...", file=sys.stderr)
    result = search_openalex(args.query, args.max_results, args.since, args.sort, types)

    n = result["returned"]
    print(f"Found {result['count']} total, returned {n} articles.", file=sys.stderr)

    for i, r in enumerate(result["results"][:3], 1):
        short = r["title"][:80].strip()
        info = f"cited: {r['cited_by']}" if r["cited_by"] else ""
        print(f"  [{i}] {short}  ({info})", file=sys.stderr)

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"✓ Saved to {args.output}", file=sys.stderr)
    else:
        print(output)
