"""Pure parsing and URL-building helpers for Google Scholar."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup, Tag


SCHOLAR_BASE_URL = "https://scholar.google.com"
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
CITATIONS_PATTERN = re.compile(r"(?:cited by|citations?)\s+(\d+)", re.IGNORECASE)
VERSIONS_PATTERN = re.compile(r"(?:all\s+)?(\d+)\s+versions?", re.IGNORECASE)


class ScholarScraperError(Exception):
    """A safe, user-facing scraper error."""


@dataclass(frozen=True)
class SearchSource:
    label: str
    url: str
    source_type: str
    query: str | None = None


def _text(node: Tag | None) -> str:
    if node is None:
        return ""
    return " ".join(node.stripped_strings)


def _absolute_url(value: str | None) -> str | None:
    if not value:
        return None
    return urljoin(SCHOLAR_BASE_URL, value)


def _parse_count(pattern: re.Pattern[str], text: str) -> int:
    match = pattern.search(text)
    return int(match.group(1)) if match else 0


def detect_blocked_page(html: str) -> bool:
    """Return whether Scholar served a CAPTCHA, consent, or automated-traffic page."""
    lowered = html.lower()
    markers = (
        "unusual traffic from your computer network",
        "our systems have detected unusual traffic",
        'id="captcha"',
        'class="g-recaptcha"',
        "please show you're not a robot",
        "enable javascript to continue",
    )
    return any(marker in lowered for marker in markers)


def set_page_offset(url: str, offset: int) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    if "/citations" in parsed.path:
        query["cstart"] = [str(offset)]
        query["pagesize"] = ["100"]
    else:
        query["start"] = [str(offset)]
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            urlencode(query, doseq=True),
            "",
        )
    )


def build_search_url(
    query: str,
    *,
    language: str,
    sort_by: str,
    from_year: int | None,
    to_year: int | None,
    reviews_only: bool,
    patents: bool,
    document_type: str,
) -> str:
    params: dict[str, Any] = {"q": query, "hl": language, "num": 20}
    if sort_by == "date":
        params["scisbd"] = "1"
    if from_year is not None:
        params["as_ylo"] = from_year
    if to_year is not None:
        params["as_yhi"] = to_year
    if reviews_only:
        params["as_rr"] = "1"
    if patents:
        params["as_sdt"] = "0,5"
    if document_type in {"pdf", "html"}:
        params["as_filetype"] = document_type
    return f"{SCHOLAR_BASE_URL}/scholar?{urlencode(params)}"


def stable_publication_id(item: dict[str, Any]) -> str:
    identity = (
        str(item.get("cluster_id") or "")
        or str(item.get("result_id") or "")
        or f"{item.get('title', '')}|{item.get('url', '')}|{item.get('year', '')}"
    )
    return hashlib.sha256(identity.strip().casefold().encode("utf-8")).hexdigest()


def parse_attribution(value: str) -> tuple[list[str], str | None, int | None]:
    pieces = [piece.strip() for piece in value.split(" - ") if piece.strip()]
    authors = [author.strip() for author in pieces[0].split(",")] if pieces else []
    publication = None
    year_match = YEAR_PATTERN.search(value)
    year = int(year_match.group()) if year_match else None
    if len(pieces) > 1:
        publication = YEAR_PATTERN.sub("", pieces[1]).rstrip(" ,–—-").strip() or None
    return [author for author in authors if author], publication, year


def parse_search_results(
    html: str, source: SearchSource, page_offset: int
) -> tuple[list[dict[str, Any]], bool]:
    """Parse a standard Scholar result or author-profile publication page."""
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, Any]] = []

    if "/citations?" in source.url:
        profile = parse_author_profile(soup)
        for row in soup.select("tr.gsc_a_tr"):
            title_node = row.select_one(".gsc_a_at")
            if title_node is None:
                continue
            year_value = _text(row.select_one(".gsc_a_y"))
            citation_node = row.select_one(".gsc_a_ac")
            citation_text = _text(citation_node)
            citation_url = citation_node.get("href") if citation_node else None
            author_year = _text(row.select_one(".gs_gray"))
            snippet = " ".join(
                text
                for text in (
                    author_year,
                    _text(row.select_one(".gsc_a_t .gs_gray:last-child")),
                )
                if text
            )
            items.append(
                {
                    "type": "PUBLICATION",
                    "source_type": "author_profile",
                    "source": source.label,
                    "source_url": source.url,
                    "search_query": None,
                    "result_position": len(items) + page_offset + 1,
                    "title": _text(title_node),
                    "url": _absolute_url(title_node.get("href")),
                    "document_url": _absolute_url(title_node.get("href")),
                    "document_type": "HTML",
                    "authors": (
                        [value.strip() for value in author_year.split(",") if value.strip()]
                        if author_year
                        else []
                    ),
                    "publication": snippet if snippet and snippet != author_year else None,
                    "year": int(year_value) if year_value.isdigit() else None,
                    "snippet": "",
                    "cited_by_count": (
                        int(citation_text) if citation_text.isdigit() else 0
                    ),
                    "cited_by_url": _absolute_url(citation_url),
                    "related_articles_url": None,
                    "versions_count": 0,
                    "versions_url": None,
                    "result_id": row.get("id"),
                    "cluster_id": None,
                    "author_profile": profile,
                }
            )
        has_next = bool(soup.select_one(".gsc_a_mbl, #gsc_bpf_more"))
        return items, has_next

    for result in soup.select(".gs_r.gs_or.gs_scl, .gs_r"):
        title_node = result.select_one("h3.gs_rt a")
        if title_node is None:
            continue
        attribution = _text(result.select_one(".gs_a"))
        authors, publication, year = parse_attribution(attribution)
        action_text = _text(result.select_one(".gs_fl"))
        cited_link = next(
            (
                node
                for node in result.select(".gs_fl a")
                if "cites=" in str(node.get("href", ""))
            ),
            None,
        )
        related_link = next(
            (
                node
                for node in result.select(".gs_fl a")
                if "/scholar?q=related:" in str(node.get("href", ""))
            ),
            None,
        )
        versions_link = next(
            (
                node
                for node in result.select(".gs_fl a")
                if "cluster=" in str(node.get("href", ""))
            ),
            None,
        )
        document_link = result.select_one(".gs_ggs a, .gs_or_ggsm a")
        title_text = _text(title_node)
        document_text = _text(result.select_one(".gs_ggs, .gs_or_ggsm"))
        document_type = "PDF" if "[PDF]" in title_text + document_text else "HTML"
        cited_url = _absolute_url(cited_link.get("href") if cited_link else None)
        related_url = _absolute_url(
            related_link.get("href") if related_link else None
        )
        versions_url = _absolute_url(
            versions_link.get("href") if versions_link else None
        )
        result_id = result.get("data-cid") or result.get("data-did") or None
        cluster_id = None
        if versions_url:
            parsed_cluster = parse_qs(urlparse(versions_url).query).get("cluster")
            cluster_id = parsed_cluster[0] if parsed_cluster else None
        items.append(
            {
                "type": "PUBLICATION",
                "source_type": source.source_type,
                "source": source.label,
                "source_url": source.url,
                "search_query": source.query,
                "result_position": len(items) + page_offset + 1,
                "title": re.sub(r"^\[(?:PDF|HTML)\]\s*", "", title_text),
                "url": _absolute_url(title_node.get("href")),
                "document_url": _absolute_url(
                    document_link.get("href") if document_link else None
                )
                or _absolute_url(title_node.get("href")),
                "document_type": document_type,
                "authors": authors,
                "publication": publication,
                "year": year,
                "snippet": _text(result.select_one(".gs_rs")),
                "cited_by_count": _parse_count(CITATIONS_PATTERN, action_text),
                "cited_by_url": cited_url,
                "related_articles_url": related_url,
                "versions_count": _parse_count(VERSIONS_PATTERN, action_text),
                "versions_url": versions_url,
                "result_id": result_id,
                "cluster_id": cluster_id,
                "full_attribution": attribution or None,
                "author_profile": None,
            }
        )

    has_next = bool(
        soup.select_one(".gs_ico_nav_next, #gs_nm button.gs_btnPR.gs_in_ib.gs_btn_half")
    )
    return items, has_next


def parse_author_profile(soup: BeautifulSoup) -> dict[str, Any]:
    name = _text(soup.select_one("#gsc_prf_in"))
    metrics: dict[str, int | None] = {}
    for label, value in zip(
        soup.select("#gsc_rsb_st .gsc_rsb_sth"),
        soup.select("#gsc_rsb_st .gsc_rsb_std"),
    ):
        key = _text(label).casefold().replace(" ", "_") or "metric"
        text = _text(value)
        metrics[key] = int(text) if text.isdigit() else None
    return {
        "name": name or None,
        "affiliation": _text(soup.select_one(".gsc_prf_il")) or None,
        "interests": [
            _text(node) for node in soup.select(".gsc_prf_inta") if _text(node)
        ],
        "scholar_url": _absolute_url(
            soup.select_one("#gsc_prf_ivh") and soup.select_one("#gsc_prf_ivh").get("href")
        ),
        "metrics": metrics,
    }
