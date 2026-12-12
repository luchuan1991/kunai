#!/usr/bin/env python3
"""
PubMed E-utilities API search script — optimized for biomedical systematic reviews.
Supports MeSH terms, Boolean operators, field tags, date filtering, and retry logic.

Usage:
    python pubmed_search.py --query "kidney disease[Mesh] AND AI[tiab]" --max 30 --since 2023
    python pubmed_search.py --query "chronic kidney disease AND deep learning" --max 20 --sort relevance --output results.json

No external dependencies — uses only Python standard library.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API_KEY = "61a8f54f8401b095a2cdce952046a2990508"
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
MAX_RETRIES = 3
RETRY_DELAY = 2.0  # seconds between retries


def _api_request(url: str, timeout: int = 30, max_retries: int = MAX_RETRIES) -> bytes:
    """Send HTTP request with retry + exponential backoff."""
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            last_error = e
            if attempt < max_retries:
                wait = RETRY_DELAY * (2 ** (attempt - 1))
                print(f"  [Retry {attempt}/{max_retries}] after {wait:.1f}s...", file=sys.stderr)
                time.sleep(wait)
    raise last_error


def search_pubmed(query: str, max_results: int = 20, since_year: int = None, sort: str = "date") -> dict:
    """Search PubMed and return structured article metadata.

    Returns:
        {"count": int, "returned": int, "results": [{title, pmid, doi, authors, journal, abstract, ...}]}
    """
    params = {
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "api_key": API_KEY,
        "sort": "date" if sort == "date" else "relevance",
    }
    if since_year:
        params["mindate"] = str(since_year)
        params["datetype"] = "pdat"

    # ── Step 1: Search for PMIDs ──
    search_url = f"{BASE_URL}/esearch.fcgi?{urllib.parse.urlencode(params)}"
    search_data = json.loads(_api_request(search_url).decode())
    id_list = search_data.get("esearchresult", {}).get("idlist", [])
    total_count = search_data.get("esearchresult", {}).get("count", "0")

    if not id_list:
        return {"count": 0, "returned": 0, "results": []}

    # ── Step 2: Fetch full records as XML ──
    time.sleep(0.35)  # Rate limit: ~3 req/s
    fetch_params = {
        "db": "pubmed",
        "id": ",".join(id_list),
        "retmode": "xml",
        "api_key": API_KEY,
    }
    fetch_url = f"{BASE_URL}/efetch.fcgi?{urllib.parse.urlencode(fetch_params)}"
    xml_data = _api_request(fetch_url).decode("utf-8")

    # ── Step 3: Parse XML ──
    root = ET.fromstring(xml_data)
    results = []
    for article in root.findall(".//PubmedArticle"):
        try:
            parsed = _parse_article(article)
            if parsed:
                results.append(parsed)
        except Exception:
            continue

    return {"count": int(total_count), "returned": len(results), "results": results}


def _parse_article(elem: ET.Element) -> dict:
    """Parse a single PubMedArticle XML element."""
    medline = elem.find(".//MedlineCitation")
    article = medline.find(".//Article")

    pmid = medline.findtext("PMID", "")

    title = article.findtext(".//ArticleTitle", "")

    # Authors
    authors = []
    for author in article.findall(".//Author"):
        last = author.findtext("LastName", "") or ""
        fore = author.findtext("ForeName", "") or ""
        if last or fore:
            authors.append(f"{last} {fore}".strip())

    # Journal metadata
    journal = article.findtext(".//Journal/Title", "")
    year = article.findtext(".//Journal/JournalIssue/PubDate/Year", "")
    if not year:
        year = (article.findtext(".//Journal/JournalIssue/PubDate/MedlineDate") or "")[:4]
    volume = article.findtext(".//Journal/JournalIssue/Volume", "")
    issue = article.findtext(".//Journal/JournalIssue/Issue", "")
    pages = article.findtext(".//Pagination/MedlinePgn", "")

    # DOI & PMC
    doi = ""
    pmc = ""
    for eid in elem.iter("ArticleId"):
        id_type = eid.get("IdType", "")
        if id_type == "doi" and not doi:
            doi = eid.text or ""
        elif id_type == "pmc" and not pmc:
            pmc = (eid.text or "").replace("PMC", "")

    # Publication types
    pub_types = []
    for pt in article.findall(".//PublicationTypeList/PublicationType"):
        pub_types.append(pt.text or "")

    # MeSH headings
    mesh_headings = []
    for mh in medline.findall(".//MeshHeadingList/MeshHeading"):
        desc = mh.findtext("DescriptorName", "")
        if desc:
            qualifiers = [q.text for q in mh.findall("QualifierName") if q is not None and q.text]
            heading = f"{desc}/{ '/'.join(qualifiers)}" if qualifiers else desc
            mesh_headings.append(heading)

    # Abstract
    abstract_parts = article.findall(".//Abstract/AbstractText")
    abstract = " ".join(
        a.get("Label", "") + ": " + (a.text or "")
        if a.get("Label") else (a.text or "")
        for a in abstract_parts if a.text
    ).strip()
    abstract = abstract[:600]

    # Language
    lang = article.findtext(".//Language", "")

    return {
        "id": f"pmid_{pmid}",
        "pmid": pmid,
        "title": title,
        "authors": authors[:8],
        "first_author": authors[0] if authors else "",
        "last_author": authors[-1] if len(authors) > 1 else (authors[0] if authors else ""),
        "journal": journal,
        "year": year,
        "volume": volume,
        "issue": issue,
        "pages": pages,
        "doi": doi,
        "pmc": pmc,
        "publication_types": pub_types,
        "mesh_headings": mesh_headings[:10],
        "language": lang,
        "abstract": abstract,
        "source": "PubMed",
        "verified": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="PubMed E-utilities search — biomedical literature retrieval"
    )
    parser.add_argument("--query", required=True, help="PubMed query string (MeSH terms, Boolean operators)")
    parser.add_argument("--max", type=int, default=20, dest="max_results", help="Max results (default: 20)")
    parser.add_argument("--since", type=int, help="Earliest publication year (e.g., 2023)")
    parser.add_argument("--sort", choices=["date", "relevance"], default="date")
    parser.add_argument("--output", help="Output JSON file path")
    args = parser.parse_args()

    print(f"Searching PubMed: {args.query[:80]}...", file=sys.stderr)
    result = search_pubmed(args.query, args.max_results, args.since, args.sort)

    n = result["returned"]
    print(f"Found {result['count']} total, returned {n} articles.", file=sys.stderr)

    for i, r in enumerate(result["results"][:3], 1):
        short_title = r["title"][:80].strip()
        print(f"  [{i}] PMID:{r['pmid']} — {short_title}", file=sys.stderr)

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"✓ Saved to {args.output}", file=sys.stderr)
    else:
        print(output)
