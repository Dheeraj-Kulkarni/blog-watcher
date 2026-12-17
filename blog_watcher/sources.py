"""
Turns a site into a list of posts.

Two source types are supported:

    html  Reads the links on a listing page and keeps those whose path matches
          the site's link_pattern. Works only if the links are present in the
          HTML the server sends (not added later by JavaScript).
    feed  Reads an RSS 2.0 or Atom feed. Prefer this when a site offers one,
          because feeds rarely change when a site is redesigned.

To support another kind of source (for example a JSON API), write a function
that takes a Site and returns a list of Post, then add it to FETCHERS and to
SOURCE_TYPES in config.py.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from . import http
from .config import Site

ATOM = "{http://www.w3.org/2005/Atom}"


@dataclass(frozen=True)
class Post:
    """
    A single article.

    Attributes:
        url:   Permanent link. It identifies the post.
        title: Headline. Empty for html sources until resolve_title() runs.
        published_at: Publication time when provided by the feed.
    """

    url: str
    title: str = ""
    published_at: datetime | None = None


def _parse_published_at(value: str | None) -> datetime | None:
    """Parse common RSS and Atom date formats and return a UTC timestamp."""
    if not value:
        return None

    value = value.strip()
    try:
        published_at = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return published_at.astimezone(timezone.utc)


class _PageParser(HTMLParser):
    """Collects every link on a page, plus its og:title meta tag."""

    def __init__(self):
        super().__init__()
        self.hrefs: list[str] = []
        self.title = ""
        self.published_at = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.hrefs.append(attrs["href"])
        elif tag == "meta":
            name = attrs.get("property", attrs.get("name", "")).lower()
            if name == "og:title":
                self.title = attrs.get("content") or ""
            elif name in (
                "article:published_time",
                "datepublished",
                "date",
                "pubdate",
            ):
                self.published_at = attrs.get("content") or ""
        elif tag == "time" and attrs.get("datetime") and not self.published_at:
            self.published_at = attrs["datetime"]


def _parse_page(url: str) -> _PageParser:
    parser = _PageParser()
    parser.feed(http.get_text(url))
    return parser


def fetch_html(site: Site) -> list[Post]:
    """
    Return the posts linked from a listing page, in page order.

    A link counts as a post when it is on the same host as the listing page and
    its path fully matches site.link_pattern. Query strings and #anchors are
    removed so that one article is never counted twice.
    """
    host = urlparse(site.url).netloc
    urls = []
    for href in _parse_page(site.url).hrefs:
        link = urlparse(urljoin(site.url, href))
        if link.netloc == host and re.fullmatch(site.link_pattern, link.path):
            urls.append(f"{link.scheme}://{link.netloc}{link.path}")
    return [Post(url) for url in dict.fromkeys(urls)]


def fetch_feed(site: Site) -> list[Post]:
    """Return the posts listed in an RSS or Atom feed, in feed order."""
    root = ET.fromstring(http.get_text(site.url).strip())
    posts = []

    for item in root.iter("item"):  # RSS
        link = (item.findtext("link") or "").strip()
        if link:
            published_at = _parse_published_at(
                item.findtext("pubDate")
                or item.findtext("{http://purl.org/dc/elements/1.1/}date")
                or item.findtext("published")
                or item.findtext("updated")
            )
            posts.append(Post(
                link,
                (item.findtext("title") or "").strip(),
                published_at,
            ))

    for entry in root.iter(f"{ATOM}entry"):  # Atom
        for link in entry.findall(f"{ATOM}link"):
            if link.get("rel", "alternate") == "alternate":
                title = (entry.findtext(f"{ATOM}title") or "").strip()
                published_at = _parse_published_at(
                    entry.findtext(f"{ATOM}published")
                    or entry.findtext(f"{ATOM}updated")
                )
                posts.append(Post(
                    urljoin(site.url, link.get("href")),
                    title,
                    published_at,
                ))
                break

    return posts


FETCHERS = {"html": fetch_html, "feed": fetch_feed}


def fetch_posts(site: Site) -> list[Post]:
    """
    Fetch a site's posts using the fetcher for its type.

    Raises:
        RuntimeError: if nothing is found, which usually means the layout
                      changed or link_pattern is wrong.
    """
    posts = FETCHERS[site.type](site)
    if not posts:
        raise RuntimeError("no posts found; check the url and link_pattern")
    return posts


def resolve_title(post: Post) -> str:
    """
    Return a readable headline for a post.

    Uses the feed title if there is one, otherwise the article's og:title, and
    falls back to the last part of the URL. Only called for new posts, to avoid
    downloading every article on every run.
    """
    if post.title:
        return post.title
    fallback = (
        post.url.rstrip("/")
        .rsplit("/", 1)[-1]
        .replace("-", " ")
        .replace("_", " ")
    )
    try:
        return _parse_page(post.url).title or fallback
    except OSError:
        return fallback


def resolve_published_at(post: Post) -> datetime | None:
    """Read an article's publication metadata when a feed date is absent."""
    if post.published_at is not None:
        return post.published_at
    return _parse_published_at(_parse_page(post.url).published_at)
