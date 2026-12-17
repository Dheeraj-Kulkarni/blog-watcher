"""Offline tests: network calls are replaced, so nothing is downloaded
or sent."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from blog_watcher import http
from blog_watcher.__main__ import check_site, send_digest
from blog_watcher.config import Site
from blog_watcher.sources import Post, fetch_posts, resolve_published_at
from blog_watcher.state import State

HTML = Site("h", "html", "https://example.com/blog", "/blog/[^/]+")
FEED = Site("f", "feed", "https://example.com/rss")
FEED_2 = Site("g", "feed", "https://example.com/other-rss")


class WatcherTests(unittest.TestCase):
    def test_html_filters_and_deduplicates(self):
        page = (
            '<a href="/blog">no</a><a href="/blog/a?x=1">a</a>'
            '<a href="/blog/a">a</a>'
            '<a href="https://other.com/blog/b">no</a>'
        )
        with patch.object(http, "get_text", return_value=page):
            self.assertEqual([p.url for p in fetch_posts(HTML)],
                             ["https://example.com/blog/a"])

    def test_rss_and_atom(self):
        rss = (
            "<rss><channel><item><title>T</title>"
            "<link>https://e.com/1</link>"
            "<pubDate>Thu, 17 Dec 2026 10:00:00 +0000</pubDate>"
            "</item></channel></rss>"
        )
        atom = (
            '<feed xmlns="http://www.w3.org/2005/Atom">'
            "<entry><title>T</title>"
            '<link href="https://e.com/1"/>'
            "<published>2026-12-17T10:00:00Z</published>"
            "</entry></feed>"
        )
        for body in (rss, atom):
            with patch.object(http, "get_text", return_value=body):
                post = fetch_posts(FEED)[0]
                self.assertEqual(
                    (post.url, post.title),
                    ("https://e.com/1", "T"),
                )
                self.assertEqual(
                    post.published_at,
                    datetime(2026, 12, 17, 10, tzinfo=timezone.utc),
                )

    def test_html_article_publication_date(self):
        page = (
            '<meta property="article:published_time" '
            'content="2026-12-16T08:30:00Z">'
        )
        with patch.object(http, "get_text", return_value=page):
            self.assertEqual(
                resolve_published_at(Post("https://example.com/article")),
                datetime(2026, 12, 16, 8, 30, tzinfo=timezone.utc),
            )

    def test_digest_limits_recent_posts_per_site(self):
        now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
        posts_by_site = {
            "f": [
                Post("https://example.com/recent-1", "Recent 1",
                     now - timedelta(hours=1)),
                Post("https://example.com/recent-2", "Recent 2",
                     now - timedelta(hours=2)),
                Post("https://example.com/recent-3", "Recent 3",
                     now - timedelta(hours=3)),
                Post("https://example.com/recent-4", "Recent 4",
                     now - timedelta(hours=4)),
                Post("https://example.com/old", "Old",
                     now - timedelta(hours=25)),
                Post("https://example.com/undated", "Undated"),
            ],
            "g": [
                Post("https://example.com/other", "Other site",
                     now - timedelta(hours=4)),
            ],
        }
        with patch(
            "blog_watcher.__main__.fetch_posts",
            side_effect=lambda site: posts_by_site[site.name],
        ), patch(
            "blog_watcher.__main__.send",
            return_value=True,
        ) as send:
            self.assertTrue(
                send_digest([FEED, FEED_2], [], hours=24, now=now)
            )

        self.assertEqual(send.call_count, 1)
        message = send.call_args.args[2]
        self.assertIn("Recent 1", message)
        self.assertIn("Recent 2", message)
        self.assertIn("Recent 3", message)
        self.assertIn("Other site", message)
        self.assertNotIn("Recent 4", message)
        self.assertNotIn("Old", message)
        self.assertNotIn("Undated", message)

    def test_first_run_silent_then_retry_until_delivered(self):
        sent = []

        def broken(*_):
            raise OSError("down")

        with tempfile.TemporaryDirectory() as folder:
            state = State(Path(folder) / "seen.json")
            with patch.object(
                http,
                "get_text",
                return_value='<a href="/blog/a">a</a>',
            ):
                check_site(HTML, state, [lambda *m: sent.append(m)])
            self.assertEqual(sent, [])
            with patch.object(
                http,
                "get_text",
                return_value='<a href="/blog/b">b</a>',
            ):
                self.assertFalse(check_site(HTML, state, [broken]))
                check_site(HTML, state, [lambda *m: sent.append(m)])
                check_site(HTML, state, [lambda *m: sent.append(m)])
            self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()
