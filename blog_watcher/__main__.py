"""
Command line entry point. Run from the project folder:

    python -m blog_watcher                 check all sites and notify
    python -m blog_watcher --dry-run       show what was found; send and save nothing
    python -m blog_watcher --test-notify   send one test message

The exit code is 1 if any site or notification failed, so that GitHub marks the
run as failed and you can see that something needs attention.
"""

import argparse
import logging
import sys
from pathlib import Path

from .config import load_sites
from .notifiers import configured_notifiers, send
from .sources import fetch_posts, resolve_title
from .state import State

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("blog_watcher")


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
        if send(channels, f"New post: {site.name}", resolve_title(post), post.url):
            state.add(site.name, [post.url])
        else:
            ok = False
    return ok


def main(argv=None) -> int:
    """Parse the options, run the requested action and return the exit code."""
    parser = argparse.ArgumentParser(prog="blog_watcher")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "sites.json")
    parser.add_argument("--state", type=Path, default=ROOT / "state" / "seen.json")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-notify", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.test_notify:
        ok = send(configured_notifiers(), "Blog Watcher", "Test message",
                  "https://certificates.dev/blog?tech=angular")
        return 0 if ok else 1

    sites = load_sites(args.config)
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
