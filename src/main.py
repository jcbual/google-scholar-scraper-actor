"""Apify Actor entry point for Google Scholar Scraper."""

from __future__ import annotations

import asyncio
import random
from typing import Any
from urllib.parse import urlparse

import httpx
from apify import Actor, Event

from .core import (
    ScholarScraperError,
    SearchSource,
    build_search_url,
    detect_blocked_page,
    parse_search_results,
    set_page_offset,
    stable_publication_id,
)


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _string_list(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ScholarScraperError(f"{name} must be an array of strings.")
    normalized = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ScholarScraperError(f"{name} must contain only non-empty strings.")
        normalized.append(item.strip())
    return list(dict.fromkeys(normalized))


def _integer(
    value: Any, name: str, minimum: int, maximum: int, *, nullable: bool = False
) -> int | None:
    if value is None and nullable:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ScholarScraperError(f"{name} must be an integer.")
    if not minimum <= value <= maximum:
        raise ScholarScraperError(
            f"{name} must be between {minimum} and {maximum}."
        )
    return value


def validate_input(actor_input: Any) -> dict[str, Any]:
    if actor_input is None:
        actor_input = {}
    if not isinstance(actor_input, dict):
        raise ScholarScraperError("Input must be an object.")

    queries = _string_list(actor_input.get("searchQueries"), "searchQueries")
    legacy_keyword = actor_input.get("keyword")
    if legacy_keyword is not None:
        if not isinstance(legacy_keyword, str) or not legacy_keyword.strip():
            raise ScholarScraperError("keyword must be a non-empty string.")
        queries.append(legacy_keyword.strip())
    profile_urls = _string_list(actor_input.get("profileUrls"), "profileUrls")
    start_urls = _string_list(actor_input.get("startUrls"), "startUrls")
    if not queries and not profile_urls and not start_urls:
        raise ScholarScraperError(
            "Provide at least one searchQueries, profileUrls, or startUrls value."
        )

    for value in [*profile_urls, *start_urls]:
        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or parsed.netloc not in {"scholar.google.com", "scholar.googleusercontent.com"}
        ):
            raise ScholarScraperError(
                f"URL must be an HTTPS Google Scholar URL: {value}"
            )

    sort_by = actor_input.get("sortBy", "relevance")
    document_type = actor_input.get("documentType", "any")
    if sort_by not in {"relevance", "date"}:
        raise ScholarScraperError("sortBy must be relevance or date.")
    if document_type not in {"any", "pdf", "html"}:
        raise ScholarScraperError("documentType must be any, pdf, or html.")

    from_year = _integer(
        actor_input.get("fromYear"), "fromYear", 1800, 2200, nullable=True
    )
    to_year = _integer(
        actor_input.get("toYear"), "toYear", 1800, 2200, nullable=True
    )
    if from_year is not None and to_year is not None and from_year > to_year:
        raise ScholarScraperError("fromYear cannot be greater than toYear.")

    max_items = _integer(actor_input.get("maxItems", 100), "maxItems", 1, 10_000)
    max_pages = _integer(
        actor_input.get("maxPagesPerSource", 10), "maxPagesPerSource", 1, 100
    )
    concurrency = _integer(
        actor_input.get("concurrency", 2), "concurrency", 1, 10
    )
    retries = _integer(actor_input.get("maxRetries", 4), "maxRetries", 0, 10)
    timeout = _integer(
        actor_input.get("requestTimeoutSeconds", 30),
        "requestTimeoutSeconds",
        5,
        120,
    )
    language = actor_input.get("language", "en")
    if not isinstance(language, str) or not language.strip() or len(language) > 10:
        raise ScholarScraperError("language must be a short language code.")

    booleans = {}
    for key, default in (
        ("reviewsOnly", False),
        ("includePatents", False),
        ("deduplicate", True),
    ):
        value = actor_input.get(key, default)
        if not isinstance(value, bool):
            raise ScholarScraperError(f"{key} must be true or false.")
        booleans[key] = value

    proxy_options = actor_input.get(
        "proxyConfiguration", {"useApifyProxy": True}
    )
    if not isinstance(proxy_options, dict):
        raise ScholarScraperError("proxyConfiguration must be an object.")

    return {
        "searchQueries": list(dict.fromkeys(queries)),
        "profileUrls": profile_urls,
        "startUrls": start_urls,
        "sortBy": sort_by,
        "documentType": document_type,
        "fromYear": from_year,
        "toYear": to_year,
        "language": language.strip(),
        "maxItems": max_items,
        "maxPagesPerSource": max_pages,
        "concurrency": concurrency,
        "maxRetries": retries,
        "requestTimeoutSeconds": timeout,
        "proxyConfiguration": proxy_options,
        **booleans,
    }


def build_sources(options: dict[str, Any]) -> list[SearchSource]:
    sources = [
        SearchSource(
            label=query,
            query=query,
            source_type="search",
            url=build_search_url(
                query,
                language=options["language"],
                sort_by=options["sortBy"],
                from_year=options["fromYear"],
                to_year=options["toYear"],
                reviews_only=options["reviewsOnly"],
                patents=options["includePatents"],
                document_type=options["documentType"],
            ),
        )
        for query in options["searchQueries"]
    ]
    sources.extend(
        SearchSource(label=url, url=url, source_type="author_profile")
        for url in options["profileUrls"]
    )
    sources.extend(
        SearchSource(label=url, url=url, source_type="start_url")
        for url in options["startUrls"]
    )
    return sources


async def fetch_page(
    source: SearchSource,
    page_offset: int,
    options: dict[str, Any],
    proxy_configuration: Any | None,
    attempt: int,
) -> str:
    url = set_page_offset(source.url, page_offset)
    proxy_info = (
        await proxy_configuration.new_proxy_info(
            session_id=f"gs_{page_offset}_{attempt}_{random.randrange(1_000_000)}"
        )
        if proxy_configuration
        else None
    )
    proxy_url = proxy_info.url if proxy_info else None
    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        timeout=options["requestTimeoutSeconds"],
        follow_redirects=True,
        proxy=proxy_url,
    ) as client:
        response = await client.get(url)
        if response.status_code in {403, 429, 503}:
            raise ScholarScraperError(
                f"Google Scholar returned HTTP {response.status_code}."
            )
        response.raise_for_status()
        html = response.text
        if detect_blocked_page(html):
            raise ScholarScraperError(
                "Google Scholar returned a CAPTCHA or automated-traffic verification page."
            )
        return html


async def scrape_source(
    source: SearchSource,
    options: dict[str, Any],
    proxy_configuration: Any | None,
    remaining_slot: Any,
    seen_ids: set[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    outputs: list[dict[str, Any]] = []
    pages_succeeded = 0
    blocked_retries = 0
    failure = None
    page_offset = 0

    for page_number in range(options["maxPagesPerSource"]):
        if remaining_slot["value"] <= 0:
            break
        html = None
        for attempt in range(options["maxRetries"] + 1):
            try:
                html = await fetch_page(
                    source,
                    page_offset,
                    options,
                    proxy_configuration,
                    attempt,
                )
                break
            except (ScholarScraperError, httpx.HTTPError) as exc:
                failure = str(exc)
                if attempt >= options["maxRetries"]:
                    break
                blocked_retries += 1
                await asyncio.sleep(min(1.5 * (2**attempt), 12) + random.random())
        if html is None:
            break

        pages_succeeded += 1
        page_items, has_next = parse_search_results(html, source, page_offset)
        if not page_items:
            break
        for item in page_items:
            item_id = stable_publication_id(item)
            if options["deduplicate"] and item_id in seen_ids:
                continue
            seen_ids.add(item_id)
            if remaining_slot["value"] <= 0:
                break
            item["publication_id"] = item_id
            outputs.append(item)
            remaining_slot["value"] -= 1
        if not has_next or remaining_slot["value"] <= 0:
            break
        page_offset += 100 if "/citations" in source.url else 20

    return outputs, {
        "source": source.label,
        "pages_succeeded": pages_succeeded,
        "publications_found": len(outputs),
        "blocked_retries": blocked_retries,
        "error": failure if not outputs else None,
    }


async def main() -> None:
    """Run the Google Scholar Scraper Actor."""
    async with Actor:
        async def handle_aborting() -> None:
            Actor.log.warning("Actor abort requested; stopping gracefully.")
            await Actor.exit()

        Actor.on(Event.ABORTING, handle_aborting)
        try:
            options = validate_input(await Actor.get_input())
            sources = build_sources(options)
            proxy_configuration = await Actor.create_proxy_configuration(
                actor_proxy_input=options["proxyConfiguration"]
            )
            if options["proxyConfiguration"].get("useApifyProxy") and not proxy_configuration:
                Actor.log.warning(
                    "Apify Proxy is unavailable locally; continuing without it."
                )

            semaphore = asyncio.Semaphore(options["concurrency"])
            remaining_slot = {"value": options["maxItems"]}
            seen_ids: set[str] = set()

            async def run_source(
                source: SearchSource,
            ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
                async with semaphore:
                    return await scrape_source(
                        source,
                        options,
                        proxy_configuration,
                        remaining_slot,
                        seen_ids,
                    )

            results = await asyncio.gather(
                *(run_source(source) for source in sources)
            )
            output_items = [item for items, _ in results for item in items]
            source_reports = [report for _, report in results]
            charged_items = 0
            for item in output_items:
                charge_result = await Actor.push_data(
                    item, charged_event_name="publication"
                )
                charged_items += 1
                if charge_result.event_charge_limit_reached:
                    Actor.log.info("User charge limit reached; completing the run.")
                    break

            summary = {
                "type": "SUMMARY",
                "sources_requested": len(sources),
                "sources_succeeded": sum(
                    report["pages_succeeded"] > 0 for report in source_reports
                ),
                "sources_failed": sum(
                    report["pages_succeeded"] == 0 for report in source_reports
                ),
                "publications_output": charged_items,
                "max_items_reached": remaining_slot["value"] == 0,
                "proxy_used": proxy_configuration is not None,
                "source_reports": source_reports,
            }
            await Actor.push_data(summary)
            Actor.log.info(
                "Scholar scraping complete: sources=%d, publications=%d",
                len(sources),
                charged_items,
            )
        except ScholarScraperError as exc:
            Actor.log.error("Google Scholar Scraper failed: %s", exc)
            raise RuntimeError(str(exc)) from None
