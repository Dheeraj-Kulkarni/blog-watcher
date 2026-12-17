"""
Blog Watcher: notifies you when a followed blog publishes a new post.

Flow of one run:

    config/sites.json -> sources (download and parse) -> state (what is new?)
                      -> notifiers (ntfy / Telegram)  -> state (remember it)
"""
