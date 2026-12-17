"""
Command line entry point. Run from the project folder:

    python -m blog_watcher                 check all sites and notify
    python -m blog_watcher --dry-run       show posts; do not send or save
    python -m blog_watcher --test-notify   send one test message
    python -m blog_watcher --digest-hours 24 send a 24-hour digest

The exit code is 1 if any site or notification failed, so that GitHub marks the
run as failed and you can see that something needs attention.
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import load_sites
from .notifiers import configured_notifiers, send
from .sources import fetch_posts, resolve_published_at, resolve_title
from .state import State

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("blog_watcher")
DIGEST_MAX_CHARS = 3500
DIGEST_MAX_PER_SITE = 3


def _split_digest(
    entries: list[str], max_chars: int = DIGEST_MAX_CHARS
) -> list[str]:
    """Split a digest into messages small enough for notification services."""
    chunks = []
    current = ""
    for entry in entries:
        addition = f"\n\n{entry}" if current else entry
        if current and len(current) + len(addition) > max_chars:
            chunks.append(current)
            current = entry
        else:
            current += addition
    if current:
        chunks.append(current)
    return chunks


def send_digest(sites: list, channels: list, hours: int = 24,
                max_per_site: int = DIGEST_MAX_PER_SITE,
                now: datetime | None = None) -> bool:
    """Send a recent-post digest without changing seen state."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    dated_posts = []
    failed = False

    for site in sites:
        try:
            posts = fetch_posts(site)
            undated = 0
            recent_posts = []
            for post in posts:
                published_at = post.published_at
                if published_at is None and site.type == "html":
                    try:
                        published_at = resolve_published_at(post)
                    except OSError as error:
                        log.warning("%s: could not read date for %s: %s",
                                    site.name, post.url, error)
                        undated += 1
                        continue
                if published_at is None:
                    undated += 1
                elif cutoff <= published_at <= now:
                    recent_posts.append((published_at, site.name, post))
            recent_posts.sort(key=lambda item: item[0], reverse=True)
            dated_posts.extend(recent_posts[:max_per_site])
            log.info("%s: selected %d of %d post(s) from the last %d hours",
                     site.name, min(len(recent_posts), max_per_site),
                     len(recent_posts), hours)
            if undated:
                log.warning("%s: skipped %d post(s) without publication dates",
                            site.name, undated)
        except Exception:
            log.exception("%s: digest check failed", site.name)
            failed = True

    if not dated_posts:
        log.info("No dated posts found in the last %d hours", hours)
        return not failed

    dated_posts.sort(key=lambda item: item[0], reverse=True)
    entries = [
        f"{published_at:%Y-%m-%d %H:%M UTC} | {site_name}\n"
        f"{post.title or post.url}\n{post.url}"
        for published_at, site_name, post in dated_posts
    ]
    chunks = _split_digest(entries)
    log.info("Sending %d post(s) in %d digest message(s)",
             len(dated_posts), len(chunks))
    for index, chunk in enumerate(chunks, 1):
        heading = f"Blog Watcher: last {hours} hours ({index}/{len(chunks)})"
        if not send(channels, heading, chunk, ""):
            failed = True
    return not failed


def check_site(site, state: State, channels: list) -> bool:
    """
    Check one site and notify about its new posts.

    A site seen for the first time only has its current posts recorded, so that
    adding a platform does not flood you with old articles. A post is recorded
    only after it was delivered; otherwise it is retried on the next run.

    Returns:
        False if any notification could not be delivered.
    """
    posts = fetch_posts(site)

    if state.is_new_site(site.name):
        state.add(site.name, [post.url for post in posts])
        log.info("%s: first run, recorded %d posts", site.name, len(posts))
        return True

    new = [post for post in posts if not state.has_seen(site.name, post.url)]
    log.info("%s: %d new post(s)", site.name, len(new))

    ok = True
    for post in reversed(new):  # listings are newest first; send oldest first
        if send(
            channels, f"New post: {site.name}", resolve_title(post), post.url
        ):
            state.add(site.name, [post.url])
        else:
            ok = False
    return ok


def main(argv=None) -> int:
    """Parse the options, run the requested action and return the exit code."""
    parser = argparse.ArgumentParser(prog="blog_watcher")
    parser.add_argument(
        "--config", type=Path, default=ROOT / "config" / "sites.json"
    )
    parser.add_argument(
        "--state", type=Path, default=ROOT / "state" / "seen.json"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-notify", action="store_true")
    parser.add_argument(
        "--digest-hours",
        type=int,
        help="send a digest of dated posts from the last N hours",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.test_notify:
        ok = send(configured_notifiers(), "Blog Watcher", "Test message",
                  "https://certificates.dev/blog?tech=angular")
        return 0 if ok else 1

    sites = load_sites(args.config)
    if args.digest_hours is not None:
        if args.digest_hours < 1:
            parser.error("--digest-hours must be at least 1")
        return 0 if send_digest(
            sites, configured_notifiers(), args.digest_hours
        ) else 1

    channels = [] if args.dry_run else configured_notifiers()
    state = State(args.state)
    failed = False

    for site in sites:
        try:  # one broken site must not stop the others
            if args.dry_run:
                for post in fetch_posts(site):
                    log.info("%s: %s", site.name, post.url)
            elif not check_site(site, state, channels):
                failed = True
        except Exception:
            log.exception("%s: check failed", site.name)
            failed = True

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
