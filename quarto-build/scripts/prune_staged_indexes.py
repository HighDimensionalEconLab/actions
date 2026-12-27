#!/usr/bin/env python3
"""Prune excluded private/solution entries from staged search.json, listings.json, and sitemap.xml."""

from __future__ import annotations

import fnmatch
import json
import os
import pathlib
import re
import sys
from urllib.parse import urlparse


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: prune_staged_indexes.py <stage_dir>", file=sys.stderr)
        return 1

    stage = pathlib.Path(sys.argv[1])
    public_solutions = os.environ.get("INPUT_PUBLIC_SOLUTIONS") == "true"
    priv_globs = [g.lower() for g in os.environ.get("INPUT_PRIVATE_GLOBS", "").split() if g]

    def should_prune_rel(raw_ref: str) -> bool:
        if not raw_ref or raw_ref.startswith(("http://", "https://", "mailto:")):
            return False
        clean = raw_ref.lstrip("/").split("#", 1)[0].split("?", 1)[0]
        if not clean:
            return False
        rel = pathlib.PurePosixPath(clean)
        for part in rel.parts:
            lp = part.lower()
            if not public_solutions and (
                fnmatch.fnmatch(lp, "*_solutions.*") or fnmatch.fnmatch(lp, "*_solutions_files")
            ):
                return True
            if any(fnmatch.fnmatch(lp, g) for g in priv_globs):
                return True
        if clean.endswith((".html", ".pdf", ".ipynb")) and not (stage / clean).is_file():
            return True
        return False

    search_json = stage / "search.json"
    if search_json.is_file():
        try:
            data = json.loads(search_json.read_text(encoding="utf-8"))
            if isinstance(data, list):
                filtered = [
                    e
                    for e in data
                    if not (
                        isinstance(e, dict)
                        and should_prune_rel(str(e.get("href") or e.get("objectID") or ""))
                    )
                ]
                if len(filtered) != len(data):
                    search_json.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
        except (OSError, json.JSONDecodeError):
            pass

    listings_json = stage / "listings.json"
    if listings_json.is_file():
        try:
            ldata = json.loads(listings_json.read_text(encoding="utf-8"))
            if isinstance(ldata, list):
                changed = False
                new_ldata = []
                for block in ldata:
                    if not isinstance(block, dict):
                        new_ldata.append(block)
                        continue
                    if should_prune_rel(str(block.get("listing") or "")):
                        changed = True
                        continue
                    items = block.get("items")
                    if isinstance(items, list):
                        kept = [it for it in items if not should_prune_rel(str(it))]
                        if len(kept) != len(items):
                            block = dict(block, items=kept)
                            changed = True
                    new_ldata.append(block)
                if changed:
                    listings_json.write_text(json.dumps(new_ldata, indent=2), encoding="utf-8")
        except (OSError, json.JSONDecodeError):
            pass

    sitemap_xml = stage / "sitemap.xml"
    if sitemap_xml.is_file():
        try:
            xml_text = sitemap_xml.read_text(encoding="utf-8")

            def keep_url(match: re.Match[str]) -> str:
                loc_m = re.search(r"<loc>([^<]+)</loc>", match.group(0))
                if not loc_m:
                    return match.group(0)
                parsed = urlparse(loc_m.group(1).strip())
                path = parsed.path.lstrip("/")
                return "" if should_prune_rel(path) else match.group(0)

            new_xml = re.sub(r"<url>\s*.*?\s*</url>", keep_url, xml_text, flags=re.DOTALL)
            if new_xml != xml_text:
                sitemap_xml.write_text(new_xml, encoding="utf-8")
        except OSError:
            pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
