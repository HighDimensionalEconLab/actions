#!/usr/bin/env python3
"""Scan rendered PDF, HTML, and search index files for leaked solution or quiz markers.

Uses `pdftotext` from poppler-utils to extract text from PDFs. Fails closed if any
PDF exists and `pdftotext` is not installed.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

SOLUTION_RE = re.compile(r"\b(?:INSTRUCTOR\s+)?SOLUTIONS\b")
QUIZ_PATTERNS = (
    ("[correct]", re.compile(r"\[correct\]")),
    ("→ True/False", re.compile(r"(?:→|&rarr;|&#8594;|&#x2192;)\s*(?:True|False)\b", re.IGNORECASE)),
    ("data-answer=", re.compile(r"\bdata-answer\s*=")),
)


def is_excluded(rel_path: pathlib.PurePath, exclude_dirs: list[tuple[str, ...]]) -> bool:
    dir_parts = rel_path.parts[:-1]
    for pattern_parts in exclude_dirs:
        if len(dir_parts) >= len(pattern_parts) and dir_parts[: len(pattern_parts)] == pattern_parts:
            return True
    return False


def is_solution_entry(name: str) -> bool:
    lower = name.lower()
    return fnmatch.fnmatch(lower, "*_solutions.*") or fnmatch.fnmatch(lower, "*_solutions_files")


def emit_error(message: str) -> None:
    prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else "ERROR: "
    print(f"{prefix}{message}", file=sys.stderr)


def extract_pdf_text(pdf_path: pathlib.Path) -> str:
    result = subprocess.run(
        ["pdftotext", "--", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"pdftotext failed on {pdf_path} (exit {result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout


def scan_search_json(
    search_json: pathlib.Path,
    exclude_dirs: list[tuple[str, ...]],
    public_solutions: bool,
    check_quiz_markers: bool,
) -> tuple[bool, int]:
    try:
        entries = json.loads(search_json.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError) as exc:
        emit_error(f"Failed to parse {search_json}: {exc}")
        return True, 0

    if not isinstance(entries, list):
        return False, 0

    failed = False
    scanned = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        href = str(entry.get("href") or entry.get("objectID") or "").lstrip("/")
        rel = pathlib.PurePosixPath(href.split("#", 1)[0].split("?", 1)[0])
        if rel.parts and is_excluded(rel, exclude_dirs):
            continue
        if public_solutions and rel.name and is_solution_entry(rel.name):
            continue
        text = str(entry.get("text") or "")
        scanned += 1
        if SOLUTION_RE.search(text):
            emit_error(f"Leaked solution marker in {search_json} entry '{href}'")
            failed = True
        if check_quiz_markers:
            for label, pat in QUIZ_PATTERNS:
                if pat.search(text):
                    emit_error(f"Leaked quiz marker '{label}' in {search_json} entry '{href}'")
                    failed = True
    return failed, scanned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target_dir", type=pathlib.Path, help="Directory to scan")
    parser.add_argument(
        "--public-solutions",
        action="store_true",
        help="Allow *_solutions.* files and skip scanning their contents for solution markers",
    )
    parser.add_argument(
        "--exclude-dir",
        action="append",
        default=[],
        help="Relative directory prefix excluded from marker scans (repeatable, e.g. slides or docs/slides)",
    )
    parser.add_argument(
        "--check-quiz-markers",
        action="store_true",
        help="Also fail on quiz answer markers ([correct], → True/False, data-answer=) in PDFs/HTML/search.json",
    )
    parser.add_argument(
        "--scan-html",
        action="store_true",
        help="Also scan HTML files and search.json for solution markers (SOLUTIONS / INSTRUCTOR SOLUTIONS)",
    )
    args = parser.parse_args(argv)

    target_dir = args.target_dir
    if not target_dir.is_dir():
        emit_error(f"Directory does not exist: {target_dir}")
        return 1

    exclude_dirs = [
        tuple(p for p in d.strip("/").split("/") if p)
        for d in args.exclude_dir
        if d.strip("/")
    ]

    pdfs: list[pathlib.Path] = []
    htmls: list[pathlib.Path] = []
    for path in sorted(target_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(target_dir)
        if "site_libs" in rel.parts:
            continue
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            pdfs.append(path)
        elif suffix == ".html":
            htmls.append(path)

    if pdfs and shutil.which("pdftotext") is None:
        emit_error(
            f"Found {len(pdfs)} PDF(s) in '{target_dir}' but 'pdftotext' (poppler-utils) is not installed."
        )
        return 1

    failed = False
    scanned_pdfs = 0
    for pdf in pdfs:
        rel = pdf.relative_to(target_dir)
        if not args.public_solutions and is_solution_entry(pdf.name):
            emit_error(f"Solution PDF found in deploy directory: {pdf}")
            failed = True
            continue
        if is_excluded(rel, exclude_dirs):
            continue
        if args.public_solutions and is_solution_entry(pdf.name):
            continue

        try:
            text = extract_pdf_text(pdf)
        except RuntimeError as exc:
            emit_error(str(exc))
            failed = True
            continue

        scanned_pdfs += 1
        if SOLUTION_RE.search(text):
            emit_error(f"Leaked solution marker detected in PDF: {pdf}")
            failed = True
        if args.check_quiz_markers:
            for label, pat in QUIZ_PATTERNS:
                if pat.search(text):
                    emit_error(f"Leaked quiz marker '{label}' detected in PDF: {pdf}")
                    failed = True

    scanned_html = 0
    if args.scan_html or args.check_quiz_markers:
        for html in htmls:
            rel = html.relative_to(target_dir)
            if not args.public_solutions and is_solution_entry(html.name):
                emit_error(f"Solution HTML found in deploy directory: {html}")
                failed = True
                continue
            if is_excluded(rel, exclude_dirs):
                continue
            if args.public_solutions and is_solution_entry(html.name):
                continue
            text = html.read_text(encoding="utf-8", errors="replace")
            scanned_html += 1
            if args.scan_html and SOLUTION_RE.search(text):
                emit_error(f"Leaked solution marker detected in HTML: {html}")
                failed = True
            if args.check_quiz_markers:
                for label, pat in QUIZ_PATTERNS:
                    if pat.search(text):
                        emit_error(f"Leaked quiz marker '{label}' detected in HTML: {html}")
                        failed = True

        search_json = target_dir / "search.json"
        if search_json.is_file():
            s_failed, _ = scan_search_json(
                search_json,
                exclude_dirs=exclude_dirs,
                public_solutions=args.public_solutions,
                check_quiz_markers=args.check_quiz_markers,
            )
            failed = failed or s_failed

    if failed:
        return 1

    summary = f"Leak check passed: scanned {scanned_pdfs} PDF(s)"
    if args.scan_html or args.check_quiz_markers:
        summary += f" and {scanned_html} HTML file(s)"
    print(f"{summary} in '{target_dir}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
