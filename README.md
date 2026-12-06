# Google Scholar Scraper

Scrape publication intelligence from Google Scholar searches and author profiles
without maintaining a headless browser. The Actor supports multi-query research,
year and document filters, proxy rotation, pagination, source deduplication,
citation/version links, and clean exportable records.

## Why use this Actor?

Unlike single-query Google Scholar scrapers, this Actor can combine several
topics, public author profiles, and advanced Scholar URLs in one run. It returns
a normalized publication row for downstream spreadsheets, literature reviews,
monitoring pipelines, APIs, and AI systems.

- Search multiple queries concurrently.
- Crawl publications from author-profile URLs.
- Accept advanced cited-by, related-article, and search URLs.
- Filter by year, sorting, PDF/HTML, reviews, and patents.
- Extract authors, publication, year, snippet, citation count, version count,
  document URL, cited-by URL, and related-article URL.
- Deduplicate records across all sources.
- Rotate proxy sessions and retry Google Scholar block responses.
- Produce a final `SUMMARY` record with source-level success details.

## Quick start

```json
{
  "searchQueries": [
    "large language models",
    "retrieval augmented generation"
  ],
  "fromYear": 2023,
  "maxItems": 50,
  "sortBy": "relevance",
  "proxyConfiguration": {
    "useApifyProxy": true,
    "apifyProxyGroups": ["RESIDENTIAL"]
  }
}
```

Click **Start**, then open the run's **Output** tab. Use Apify's dataset export
to download JSON, CSV, Excel, or another supported format.

## Author profiles

Provide a public author profile URL containing its `user` parameter:

```json
{
  "profileUrls": [
    "https://scholar.google.com/citations?user=YOUR_AUTHOR_ID&hl=en"
  ],
  "maxPagesPerSource": 5
}
```

Each publication includes author-profile details such as name, affiliation,
research interests, and metrics when those values are visible on Scholar.

## Input reference

| Field | Default | Description |
| --- | --- | --- |
| `searchQueries` | `[]` | Multiple Scholar search phrases or DOI values. |
| `profileUrls` | `[]` | Public Scholar author-profile URLs. |
| `startUrls` | `[]` | Advanced Scholar, cited-by, related, or profile URLs. |
| `maxItems` | `100` | Global publication limit across all sources. |
| `maxPagesPerSource` | `10` | Pagination limit for each source. |
| `fromYear` | none | Earliest publication year. |
| `toYear` | none | Latest publication year. |
| `sortBy` | `relevance` | Use `relevance` or `date`. |
| `documentType` | `any` | Use `any`, `pdf`, or `html`. |
| `reviewsOnly` | `false` | Restrict search results to review articles. |
| `includePatents` | `false` | Include patents in search results. |
| `deduplicate` | `true` | Remove repeat publications across sources. |
| `language` | `en` | Scholar interface language. |
| `proxyConfiguration` | Apify residential | Proxy and custom-proxy settings. |
| `concurrency` | `2` | Concurrent source crawls. |
| `maxRetries` | `4` | Rotating retry attempts for each blocked/failed page. |
| `requestTimeoutSeconds` | `30` | Timeout for an individual page request. |

At least one `searchQueries`, `profileUrls`, or `startUrls` value is required.
The legacy `keyword` string is accepted for API compatibility, but
`searchQueries` is recommended.

## Output fields

Each `PUBLICATION` record can include:

- Stable `publication_id`
- Title and publication URL
- Best document URL and document type
- Parsed authors, venue, and year
- Search snippet/full attribution
- Citation count and cited-by URL
- Version count and version URL
- Related-article URL
- Scholar result/cluster identifiers
- Query/profile source context
- Author profile details for profile crawls

The last dataset item is `SUMMARY`. It reports source counts, failures, output
count, proxy use, and per-source page/retry diagnostics.

## Reliability and responsible use

Google Scholar can rate-limit automated requests. Keep concurrency low and use
Apify Proxy, preferably residential proxies, for consistent results. The Actor
rotates proxy sessions on retries and applies exponential backoff. A blocked
source is reported in the summary rather than converted into empty successful
records.

Only scrape and process content you are authorized to access. Respect applicable
terms, privacy requirements, and local law.

## Local development

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Run locally with Apify CLI by placing input in
`storage/key_value_stores/default/INPUT.json`.

For deployment, Store checks, pricing, smoke tests, and incident handling, see
[PUBLISHING.md](PUBLISHING.md).
