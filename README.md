# Blog Watcher

Get a phone notification when a blog you follow publishes a new post.
Runs free on GitHub Actions. Python 3.10+, no third-party packages.

## Project structure

```
blog-watcher/
├── blog_watcher/
│   ├── __main__.py     command line and main flow
│   ├── config.py       loads and validates sites.json
│   ├── sources.py      reads HTML pages and RSS/Atom feeds
│   ├── notifiers.py    ntfy and Telegram
│   ├── state.py        remembers seen posts
│   └── http.py         network requests
├── config/sites.json   the platforms you watch
├── state/seen.json     created automatically
├── tests/              offline unit tests
└── .github/workflows/  schedule and test automation
```

## Run on your computer

Open a terminal in the project folder.

```bash
python -m unittest -v              # run the tests
python -m blog_watcher --dry-run   # list found posts; sends and saves nothing
```

To send notifications, first set your ntfy topic:

```bash
export NTFY_TOPIC="your-secret-topic"      # macOS / Linux
$env:NTFY_TOPIC = "your-secret-topic"      # Windows PowerShell
python -m blog_watcher --test-notify
python -m blog_watcher
```

## Deploy on GitHub Actions

1. Create a repository and upload all files, including the `.github` folder.
2. Install the ntfy app and subscribe to a hard-to-guess topic name.
3. Settings > Secrets and variables > Actions: add the secret `NTFY_TOPIC`.
4. Actions > Watch blogs > Run workflow, with the test box ticked.
5. Run it again unticked to record the existing posts.

It then runs every 15 minutes by itself. Scheduled runs can be delayed by
GitHub, so this is not instant delivery. Edit `cron` in `watch.yml` to change
the polling interval.

To get a one-time digest of up to 3 dated posts per site from the last 24 hours,
open **Actions > Watch blogs > Run workflow** and check **Send up to 3 dated
posts per site from the last 24 hours**. The digest does not change the
watcher's seen state. Articles or feed entries without publication dates are
skipped.

## Add a platform

Add an entry to the `sites` list in `config/sites.json`, separated by a comma.

A site with an RSS or Atom feed (preferred):

```json
{ "name": "my-feed", "type": "feed", "url": "https://example.com/rss.xml" }
```

A web page without a feed:

```json
{ "name": "my-page", "type": "html", "url": "https://example.com/articles",
  "link_pattern": "/articles/[^/]+" }
```

`link_pattern` is a regular expression for the path of an article link. Open an
article, look at its address, and replace the changing part with `[^/]+`.
In JSON, write a backslash twice (`\\d`).

Then run `python -m blog_watcher --dry-run` and check that only articles are listed.

- `name` must be unique.
- `"enabled": false` pauses a site.
- The first run of a new site records its posts without notifying you.

## Telegram (optional)

Create a bot with @BotFather and send it a message. Find your chat ID at
`https://api.telegram.org/bot<TOKEN>/getUpdates`, then add the secrets
`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## Troubleshooting

| Problem | What to do |
|---|---|
| `no posts found` | Check `url` and `link_pattern`. Pages built by JavaScript do not work; look for a feed. |
| `Set NTFY_TOPIC...` | The environment variable or secret is missing. |
| Push fails in Actions | Settings > Actions > General > Workflow permissions: allow read and write. |
| Schedule stopped | Public repositories pause schedules after 60 days of inactivity. Re-enable in the Actions tab. |

## Limits

- Scheduled runs can start late.
- Only the first page of a listing is checked.
- Private repositories have a monthly limit on free Actions minutes.
