"""Offline tests: network calls are replaced, so nothing is downloaded or sent."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blog_watcher import http
from blog_watcher.__main__ import check_site
from blog_watcher.config import Site
from blog_watcher.sources import fetch_posts
from blog_watcher.state import State

HTML = Site("h", "html", "https://example.com/blog", "/blog/[^/]+")
FEED = Site("f", "feed", "https://example.com/rss")


class WatcherTests(unittest.TestCase):
    def test_html_filters_and_deduplicates(self):
        page = ('<a href="/blog">no</a><a href="/blog/a?x=1">a</a>'
                '<a href="/blog/a">a</a><a href="https://other.com/blog/b">no</a>')
        with patch.object(http, "get_text", return_value=page):
            self.assertEqual([p.url for p in fetch_posts(HTML)],
                             ["https://example.com/blog/a"])

    def test_rss_and_atom(self):
        rss = "<rss><channel><item><title>T</title><link>https://e.com/1</link></item></channel></rss>"
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title>'
                '<link href="https://e.com/1"/></entry></feed>')
        for body in (rss, atom):
            with patch.object(http, "get_text", return_value=body):
                post = fetch_posts(FEED)[0]
                self.assertEqual((post.url, post.title), ("https://e.com/1", "T"))

    def test_first_run_silent_then_retry_until_delivered(self):
        sent = []

        def broken(*_):
            raise OSError("down")

        with tempfile.TemporaryDirectory() as folder:
            state = State(Path(folder) / "seen.json")
            with patch.object(http, "get_text", return_value='<a href="/blog/a">a</a>'):
                check_site(HTML, state, [lambda *m: sent.append(m)])
            self.assertEqual(sent, [])
            with patch.object(http, "get_text", return_value='<a href="/blog/b">b</a>'):
                self.assertFalse(check_site(HTML, state, [broken]))
                check_site(HTML, state, [lambda *m: sent.append(m)])
                check_site(HTML, state, [lambda *m: sent.append(m)])
            self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()
