#!/usr/bin/env python3
"""Prune stale or deleted document directories from .quarto/_freeze before quarto render.

Quarto copies .quarto/_freeze/<doc>/figure-* into <doc>_files/figure-* before checking
the .qmd MD5 hash, so removing mismatched/deleted <doc> freezer directories prevents
stale figures from carrying over as orphan files when a .qmd is modified.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import shutil


def main() -> int:
    freeze_root = pathlib.Path(".quarto/_freeze")
    if not freeze_root.is_dir():
        return 0

    for exec_dir in list(freeze_root.rglob("execute-results")):
        if not exec_dir.is_dir():
            continue
        doc_dir = exec_dir.parent
        rel_stem = doc_dir.relative_to(freeze_root)
        if rel_stem.parts and rel_stem.parts[0] == "site_libs":
            continue

        src_file = None
        for ext in (".qmd", ".Rmd", ".rmd", ".ipynb"):
            cand = pathlib.Path(f"{rel_stem.as_posix()}{ext}")
            if cand.is_file():
                src_file = cand
                break

        if src_file is None:
            shutil.rmtree(doc_dir, ignore_errors=True)
            continue

        norm_bytes = (
            src_file.read_text(encoding="utf-8", errors="surrogateescape")
            .replace("\r\n", "\n")
            .encode("utf-8", errors="surrogateescape")
        )
        expected_md5 = hashlib.md5(norm_bytes).hexdigest()

        stale = False
        for jf in exec_dir.glob("*.json"):
            try:
                jdata = json.loads(jf.read_text(encoding="utf-8"))
                if jdata.get("hash") != expected_md5:
                    stale = True
                    break
            except (OSError, json.JSONDecodeError):
                stale = True
                break

        if stale:
            shutil.rmtree(doc_dir, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
