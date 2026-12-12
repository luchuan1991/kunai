# ChEBI (Chemical Entities of Biological Interest) API Reference

## Base URL
- **ChEBI REST API**: `https://www.ebi.ac.uk/chebi/backend/api/public`

## Authentication
None required. All endpoints are public.

## Rate Limits
No published hard limits. EBI general guidance: reasonable usage.

## Important Note
ChEBI 2.0 replaced the deprecated SOAP service with a public REST API. Use ChEBI REST for chemical records, ChEBI ontology parents and children, and structure searches. Free-text ontology search across ontologies (OLS4) belongs to the ontology-term-resolution skill.

---

## ChEBI 2.0 REST endpoints

| GET path (relative to the ChEBI REST base) | Parameters / purpose |
|---|---|
| `/compound/{chebi_id}/` | Full entity; numeric ID or `CHEBI:` prefix |
| `/es_search/` | `term` required; `page=1`, `size=15` defaults |
| `/ontology/parents/{chebi_id}/` | Ontology parents |
| `/ontology/children/{chebi_id}/` | Ontology children |
| `/structure_search/` | `smiles`, `search_type=connectivity|similarity|substructure` |
| `/molfile/{id}/` | Structure file; integer ID only (`/molfile/15365/`; `CHEBI:15365` returns 404) |
| `/compounds/?chebi_ids=15365,15377` | Batch fetch of several entities (comma-separated IDs) |

For similarity search, use `similarity` between 0.4 and 1.0. The default
`three_star_only=true` limits structure results to three-star entries; explicitly
set false when two-star entries are also in scope. With `three_star_only=false`, `total` and the `download=true` TSV are capped at 1000 (benzene substructure: 524 three-star entries, exactly 1000 with two-star): treat a total of 1000 as truncated and narrow the substructure or query per star level. Search pagination uses `page`
and `size`. The current schema leaves several response bodies unspecified;
inspect the returned JSON before choosing field paths, and do not assume OLS's
`response.docs` envelope applies to ChEBI REST.

Illustrative request:

```bash
curl --fail-with-body --get 'https://www.ebi.ac.uk/chebi/backend/api/public/es_search/' \
  --data-urlencode 'term=aspirin' --data-urlencode 'page=1' --data-urlencode 'size=5'
```

Synonym and trade-name searches rank derivatives first: `term=aspirin` returns 26 hits, the first five are derivatives, and acetylsalicylic acid (CHEBI:15365) itself is 13th. To pin one entity, search by InChIKey or the ChEBI name, then confirm `chebi_accession` in the returned record.

Reviewed 2026-09-30: [ChEBI OpenAPI](https://www.ebi.ac.uk/chebi/backend/api/schema/),
[ChEBI 2.0 migration](https://www.ebi.ac.uk/about/news/updates-from-data-resources/chebi-2-0-launches/).
Rechecked 2026-10-11 from the ClawsGO Beijing cloud host: the routes above, the 1000 cap, the molfile ID form and the aspirin ranking.
