"""
Remembers which posts you have already been told about.

The file maps each site name to a list of post URLs:

    {"certificates-dev-angular": ["https://certificates.dev/blog/..."]}
"""

import json
from pathlib import Path


class State:
    """Seen posts, stored in a JSON file."""

    def __init__(self, path: Path):
        self.path = path
        self.data = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {}
        )

    def is_new_site(self, site: str) -> bool:
        return site not in self.data

    def has_seen(self, site: str, url: str) -> bool:
        return url in self.data.get(site, [])

    def add(self, site: str, urls: list[str]) -> None:
        """
        Record URLs and save immediately.

        The file is written to a temporary name first and then swapped in,
        so an interrupted run cannot leave it half written.
        """
        self.data[site] = sorted(set(self.data.get(site, [])) | set(urls))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self.data, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(self.path)
