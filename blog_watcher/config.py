"""
Loads and validates the list of sites to watch.

The list lives in config/sites.json so that platforms can be added without
touching Python code. Mistakes are reported before any network request, with
the name of the offending entry.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

SOURCE_TYPES = ("html", "feed")


@dataclass(frozen=True)
class Site:
    """
    One platform to watch.

    Attributes:
        name:         Unique id and key under which seen posts are stored.
                      Renaming a site makes it count as a new one.
        type:         "html" for a web page, "feed" for RSS or Atom.
        url:          The listing page or feed address.
        link_pattern: (html only) Regular expression that the whole path of an
                      article link must match, e.g. "/blog/[^/]+".
        enabled:      Set to false to pause a site without deleting it.
    """

    name: str
    type: str
    url: str
    link_pattern: str = ""
    enabled: bool = True


def load_sites(path: Path) -> list[Site]:
    """
    Read the config file and return the enabled sites.

    Raises:
        ValueError: if an entry is incomplete, unknown or duplicated.
    """
    entries = json.loads(path.read_text(encoding="utf-8"))["sites"]
    sites, names = [], set()

    for entry in entries:
        try:
            site = Site(**entry)
        except TypeError as error:
            raise ValueError(f"Bad site entry {entry}: {error}") from error

        if site.name in names:
            raise ValueError(f"Duplicate site name: {site.name}")
        if site.type not in SOURCE_TYPES:
            raise ValueError(
                f"{site.name}: type must be one of " f"{SOURCE_TYPES}"
            )
        if site.type == "html":
            if not site.link_pattern:
                raise ValueError(
                    f"{site.name}: html sites need a link_pattern"
                )
            re.compile(site.link_pattern)

        names.add(site.name)
        if site.enabled:
            sites.append(site)

    return sites
