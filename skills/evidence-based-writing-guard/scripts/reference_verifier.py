#!/usr/bin/env python3
"""
Reference Verifier — batch verify PMIDs and DOIs via PubMed + CrossRef.
Outputs a detailed verification report distinguishing VERIFIED / NOT_FOUND / ERROR.

Usage:
    python reference_verifier.py --pmids 22386035,36804760
    python reference_verifier.py --dois 10.1016/S0140-6736(12)60033-6
    python reference_verifier.py --input refs.json --output report.json

No external dependencies — uses only Python standard library.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PUBMED_API_KEY = "61a8f54f8401b095a2cdce952046a2990508"
PUBMED_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
MAX_RETRIES = 2
RATE_LIMIT_SLEEP = 0.35


def _get(url: str, timeout: int = 20) -> bytes:
    """HTTP GET with retry."""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES:
                time.sleep(2.0)
    raise last_error


def verify_pmid(pmid: str) -> dict:
    """Verify a PMID via PubMed esummary."""
    url = (f"{PUBMED_BASE}/esummary.fcgi?"
           f"db=pubmed&id={pmid}&retmode=json&api_key={PUBMED_API_KEY}")
    try:
        data = json.loads(_get(url).decode())
        result = data.get("result", {})
        if pmid in result.get("uids", []):
            s = result[pmid]
            return {
                "identifier": pmid,
                "type": "PMID",
                "status": "VERIFIED",
                "source": "PubMed",
                "title": s.get("title", ""),
                "authors": [a.get("name", "") for a in s.get("authors", [])],
                "year": (s.get("pubdate") or "")[:4],
                "journal": s.get("source", ""),
                "doi": (s.get("elocationid") or "").replace("doi: ", ""),
                "volume": s.get("volume", ""),
                "pages": s.get("pages", ""),
            }
        return {"identifier": pmid, "type": "PMID", "status": "NOT_FOUND", "source": "PubMed"}
    except Exception as e:
        return {"identifier": pmid, "type": "PMID", "status": "ERROR", "error": str(e)}


def verify_doi(doi: str) -> dict:
    """Verify a DOI via CrossRef."""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "ReferenceVerifier/2.0")
    try:
        data = json.loads(_get(url).decode())
        msg = data.get("message", {})
        authors = []
        for a in msg.get("author", [])[:6]:
            given = a.get("given", "")
            family = a.get("family", "")
            authors.append(f"{given} {family}".strip())
        year = ""
        for date_part in ["published-print", "published-online", "created"]:
            dp = msg.get(date_part, {}) or {}
            dates = dp.get("date-parts", [[None]])
            if dates and dates[0] and dates[0][0]:
                year = str(dates[0][0])
                break
        return {
            "identifier": doi,
            "type": "DOI",
            "status": "VERIFIED",
            "source": "CrossRef",
            "title": (msg.get("title") or [""])[0],
            "authors": authors,
            "year": year,
            "journal": (msg.get("container-title") or [""])[0],
            "volume": msg.get("volume", ""),
            "pages": msg.get("page", ""),
            "cited_by": msg.get("is-referenced-by-count", 0),
        }
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"identifier": doi, "type": "DOI", "status": "NOT_FOUND", "source": "CrossRef"}
        return {"identifier": doi, "type": "DOI", "status": "ERROR", "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"identifier": doi, "type": "DOI", "status": "ERROR", "error": str(e)}


def verify_references(pmids: list = None, dois: list = None, input_file: str = None) -> dict:
    """Batch verify all references, return report."""
    pmids = pmids or []
    dois = dois or []

    if input_file:
        with open(input_file, "r", encoding="utf-8") as f:
            refs = json.load(f)
        pmids.extend(refs.get("pmids", []))
        dois.extend(refs.get("dois", []))

    # Deduplicate
    pmids = list(set(p.strip() for p in pmids if p.strip()))
    dois = list(set(d.strip() for d in dois if d.strip()))

    total = len(pmids) + len(dois)
    details = []
    verified = not_found = errors = 0

    for i, pmid in enumerate(pmids, 1):
        result = verify_pmid(pmid)
        details.append(result)
        if result["status"] == "VERIFIED":
            verified += 1
        elif result["status"] == "NOT_FOUND":
            not_found += 1
        else:
            errors += 1
        if total > 1:
            print(f"  [{i}/{total}] PMID:{pmid} → {result['status']}", file=sys.stderr)
        time.sleep(RATE_LIMIT_SLEEP)

    for i, doi in enumerate(dois, len(pmids) + 1):
        result = verify_doi(doi)
        details.append(result)
        if result["status"] == "VERIFIED":
            verified += 1
        elif result["status"] == "NOT_FOUND":
            not_found += 1
        else:
            errors += 1
        if total > 1:
            print(f"  [{i}/{total}] DOI:{doi[:50]} → {result['status']}", file=sys.stderr)
        time.sleep(RATE_LIMIT_SLEEP)

    return {
        "summary": {
            "total": total,
            "verified": verified,
            "not_found": not_found,
            "errors": errors,
            "pass_rate": f"{verified}/{total}" if total > 0 else "0/0",
        },
        "references": details,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch reference verifier")
    parser.add_argument("--pmids", help="Comma-separated PMIDs")
    parser.add_argument("--dois", help="Comma-separated DOIs")
    parser.add_argument("--input", help="Input JSON file with 'pmids' and 'dois' keys")
    parser.add_argument("--output", default="verification_report.json", help="Output JSON path")
    args = parser.parse_args()

    pmids = args.pmids.split(",") if args.pmids else None
    dois = args.dois.split(",") if args.dois else None

    print(f"Verifying {len(pmids or [])} PMIDs + {len(dois or [])} DOIs...", file=sys.stderr)
    report = verify_references(pmids, dois, args.input)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    s = report["summary"]
    print(f"\n{'─'*40}", file=sys.stderr)
    print(f"  Total: {s['total']} | Verified: {s['verified']} | Not Found: {s['not_found']} | Errors: {s['errors']}", file=sys.stderr)
    print(f"  Pass rate: {s['pass_rate']}", file=sys.stderr)
    print(f"  Report: {args.output}", file=sys.stderr)
