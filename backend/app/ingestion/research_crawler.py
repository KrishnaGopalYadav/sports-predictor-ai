"""Conservative RSS/Atom ingestion for administrator-approved research sources.

The crawler stores feed excerpts and citations only. It does not spider arbitrary
websites, bypass access controls, or download full article bodies.
"""
from __future__ import annotations

import email.utils
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.sports.platform_models import ResearchSource

USER_AGENT = "SportsPredictorResearchBot/0.1 (+admin-configured RSS/Atom; contact project owner)"
MAX_FEED_BYTES = 3_000_000
MAX_ITEMS = 100
MAX_EXCERPT_CHARS = 12_000


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "svg", "noscript"}:
            self._skip += 1
        elif tag.lower() in {"p", "br", "li", "div"} and not self._skip:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "svg", "noscript"} and self._skip:
            self._skip -= 1
        elif tag.lower() in {"p", "br", "li", "div"} and not self._skip:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _clean_markup(value: str) -> str:
    parser = _TextExtractor()
    parser.feed(value or "")
    return " ".join(" ".join(parser.parts).split())[:MAX_EXCERPT_CHARS]


def validate_feed_url(value: str, required_host: str | None = None) -> urllib.parse.SplitResult:
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("only credential-free HTTPS feed URLs are permitted")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("feed URL has an invalid port") from exc
    if port not in (None, 443) or parsed.fragment:
        raise ValueError("only standard HTTPS URLs without fragments are permitted")
    host = parsed.hostname.lower().rstrip(".")
    if required_host and host != required_host.lower().rstrip("."):
        raise ValueError("feed URL must remain on the registered host")
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("local and private network sources are not permitted")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise ValueError("feed host could not be resolved") from exc
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("feed host must resolve only to public IP addresses")
    return parsed


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_public_url(url: str, host: str, headers: dict[str, str] | None = None):
    validate_feed_url(url, required_host=host)
    opener = urllib.request.build_opener(_NoRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        return opener.open(request, timeout=12)
    except urllib.error.HTTPError as exc:
        if exc.code in {301, 302, 303, 307, 308}:
            raise ValueError("redirects are disabled; register the final HTTPS feed URL") from exc
        raise


def _robots_allows(feed_url: str, host: str) -> tuple[bool, int]:
    from urllib.robotparser import RobotFileParser

    parsed = validate_feed_url(feed_url, required_host=host)
    robots_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/robots.txt", "", ""))
    parser = RobotFileParser(robots_url)
    try:
        with _open_public_url(robots_url, host) as response:
            payload = response.read(256_000).decode("utf-8", errors="replace")
            status = getattr(response, "status", 200)
        if status != 200:
            return False, 0
        parser.parse(payload.splitlines())
        delay = parser.crawl_delay(USER_AGENT) or parser.crawl_delay("*") or 0
        return parser.can_fetch(USER_AGENT, feed_url), max(0, int(delay))
    except urllib.error.HTTPError as exc:
        # A missing robots file permits access; authorization and server errors fail closed.
        if exc.code == 404:
            return True, 0
        return False, 0
    except (OSError, ValueError):
        return False, 0


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ET.Element, names: set[str]) -> str:
    for child in element.iter():
        if _local_name(child.tag) in names and child.text and child.text.strip():
            return child.text.strip()
    return ""


def _feed_items(payload: bytes) -> list[dict]:
    if b"<!DOCTYPE" in payload[:4096].upper() or b"<!ENTITY" in payload[:4096].upper():
        raise ValueError("XML declarations with document types or entities are not accepted")
    root = ET.fromstring(payload)
    entries = [node for node in root.iter() if _local_name(node.tag) in {"item", "entry"}]
    items = []
    for item in entries[:MAX_ITEMS]:
        title = _child_text(item, {"title"})
        link = ""
        for child in item:
            if _local_name(child.tag) == "link":
                link = child.attrib.get("href") or (child.text or "").strip()
                if link:
                    break
        excerpt = _child_text(item, {"description", "summary", "encoded", "content"})
        published = _child_text(item, {"published", "updated", "pubdate", "date"})
        if title and link:
            items.append({"title": title[:500], "url": link[:2000],
                          "excerpt": _clean_markup(excerpt), "published": published})
    return items


def _published_timestamp(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat()


def crawl_research_source(db: Session, source_id: int, now: datetime | None = None) -> dict:
    """Fetch one due, approved RSS/Atom source and ingest feed summaries."""
    now = now or datetime.now(timezone.utc)
    source = db.get(ResearchSource, source_id)
    if source is None:
        raise LookupError("research source not found")
    if not source.enabled:
        return {"source_id": source.id, "status": "disabled", "documents_ingested": 0}
    if source.license_status != "approved":
        return {"source_id": source.id, "status": "not_approved", "documents_ingested": 0}
    # Do not allow multiple feeds on a domain to defeat the configured crawl interval.
    same_host = db.scalars(select(ResearchSource).where(
        ResearchSource.hostname == source.hostname,
        ResearchSource.id != source.id,
        ResearchSource.last_crawled_at.is_not(None),
    )).all()
    for sibling in same_host:
        last = sibling.last_crawled_at
        if last and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last and (now - last).total_seconds() < max(300, source.crawl_interval_seconds, sibling.crawl_interval_seconds):
            source.next_crawl_at = last + timedelta(seconds=max(300, source.crawl_interval_seconds, sibling.crawl_interval_seconds))
            source.last_error = "deferred to honor the registered host crawl interval"
            db.commit()
            return {"source_id": source.id, "status": "host_throttled", "documents_ingested": 0,
                    "next_crawl_at": source.next_crawl_at.isoformat()}

    allowed, crawl_delay = _robots_allows(source.feed_url, source.hostname)
    if not allowed:
        source.last_error = "robots.txt disallows this feed or could not be checked"
        source.last_crawled_at = now
        source.next_crawl_at = now + timedelta(seconds=max(3600, source.crawl_interval_seconds))
        db.commit()
        return {"source_id": source.id, "status": "robots_disallowed_or_unavailable", "documents_ingested": 0}

    request_headers = {"Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml"}
    if source.etag:
        request_headers["If-None-Match"] = source.etag
    if source.last_modified:
        request_headers["If-Modified-Since"] = source.last_modified
    try:
        with _open_public_url(source.feed_url, source.hostname, request_headers) as response:
            status = getattr(response, "status", 200)
            if status == 304:
                source.last_http_status = status
                source.last_error = None
                source.last_crawled_at = now
                source.next_crawl_at = now + timedelta(seconds=max(source.crawl_interval_seconds, crawl_delay))
                db.commit()
                return {"source_id": source.id, "status": "not_modified", "documents_ingested": 0}
            raw = response.read(MAX_FEED_BYTES + 1)
            if len(raw) > MAX_FEED_BYTES:
                raise ValueError("feed exceeds maximum size")
            source.etag = response.headers.get("ETag") or source.etag
            source.last_modified = response.headers.get("Last-Modified") or source.last_modified
            source.last_http_status = status
        items = _feed_items(raw)
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            source.last_http_status = 304
            source.last_error = None
            source.last_crawled_at = now
            source.next_crawl_at = now + timedelta(seconds=max(source.crawl_interval_seconds, crawl_delay))
            db.commit()
            return {"source_id": source.id, "status": "not_modified", "documents_ingested": 0}
        source.last_http_status = exc.code
        source.last_error = str(exc)[:1000]
        source.last_crawled_at = now
        source.next_crawl_at = now + timedelta(seconds=max(900, source.crawl_interval_seconds))
        db.commit()
        raise
    except Exception as exc:
        source.last_error = str(exc)[:1000]
        source.last_crawled_at = now
        source.next_crawl_at = now + timedelta(seconds=max(900, source.crawl_interval_seconds))
        db.commit()
        raise

    from app.api.platform_routes import add_research_document
    entities = json.loads(source.entities_json or "[]")
    ingested = duplicates = 0
    for item in items:
        excerpt = item["excerpt"]
        content = f"{item['title']}\n\n{excerpt}" if excerpt else item["title"]
        if len(content.strip()) < 40:
            continue
        article_url = urllib.parse.urljoin(source.feed_url, item["url"])
        article = urllib.parse.urlsplit(article_url)
        try:
            article_port = article.port
        except ValueError:
            continue
        article_host = article.hostname or ""
        if (article.scheme.lower() != "https" or article.username or article.password
                or article_port not in (None, 443)
                or article_host.lower().rstrip(".") != source.hostname.lower().rstrip(".")):
            continue
        doc = {
            "sport": source.sport_scope,
            "title": item["title"],
            "source_name": source.source_name,
            "source_url": article_url,
            "content": content,
            "published_at": _published_timestamp(item["published"]),
            "competition_key": source.competition_key,
            "season_key": source.season_key,
            "language": source.language,
            "entities": entities,
            "license_status": source.license_status,
            "reuse_policy": "metadata_only",
            "metadata": {"ingest_method": "rss_atom_summary", "terms_url": source.terms_url,
                         "registered_source_id": source.id, "source_host": source.hostname},
        }
        result = add_research_document(doc, db)
        ingested += int(not result.get("duplicate", False))
        duplicates += int(result.get("duplicate", False))

    source.last_error = None
    source.last_http_status = 200
    source.last_crawled_at = now
    source.next_crawl_at = now + timedelta(seconds=max(source.crawl_interval_seconds, crawl_delay))
    db.commit()
    return {"source_id": source.id, "status": "completed", "feed_items": len(items),
            "documents_ingested": ingested, "duplicates": duplicates,
            "next_crawl_at": source.next_crawl_at.isoformat()}
