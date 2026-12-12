# API Configuration

## PubMed E-utilities

| Parameter | Value |
|-----------|-------|
| Base URL | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils` |
| API Key | `61a8f54f8401b095a2cdce952046a2990508` |
| Rate limit (with key) | 10 requests/second |
| Rate limit (without key) | 3 requests/second |

**Endpoints:**
- `esearch.fcgi` — Search for PMIDs
- `efetch.fcgi` — Fetch full records (XML)
- `esummary.fcgi` — Fetch summaries (JSON)

**Usage in scripts:**
```python
params = {"db": "pubmed", "term": query, "retmax": 20, "retmode": "json", "api_key": API_KEY}
```

---

## OpenAlex

| Parameter | Value |
|-----------|-------|
| Base URL | `https://api.openalex.org/works` |
| API Key | Not required (free tier) |
| Rate limit | 10 requests/second (without key), 100 req/s (with key) |

**Key parameters:**
- `search` — Full-text search query
- `filter` — Date/citation/type filters
- `sort` — `cited_by_count:desc` or `publication_date:desc`

---

## CrossRef

| Parameter | Value |
|-----------|-------|
| Base URL | `https://api.crossref.org/works/` |
| API Key | Not required |
| Rate limit | 50 requests/second |

**Usage:**
```python
url = f"https://api.crossref.org/works/{doi}"
```
Returns full metadata including title, authors, journal, citation count.

---

## DuckDuckGo (Web Search)

| Parameter | Value |
|-----------|-------|
| Endpoint | `https://lite.duckduckgo.com/lite/` |
| API Key | Not required |
| Note | HTML scraping, no official API. Use as fallback only. |

---

## Rate Limiting Best Practices

1. Add `time.sleep(0.35)` between PubMed calls (with API key)
2. CrossRef and OpenAlex are more lenient — no sleep needed under 10 req/s
3. DuckDuckGo: max 1 query per 2 seconds
4. All scripts include built-in rate limiting
