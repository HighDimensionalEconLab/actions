#!/usr/bin/env python3
"""Scan rendered PDF, HTML, notebook (.ipynb), and search index files for leaked content.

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


def matches_private_globs(rel_path: pathlib.PurePath, private_globs: list[str]) -> str | None:
    if not private_globs:
        return None
    for part in rel_path.parts:
        lower = part.lower()
        for pat in private_globs:
            if fnmatch.fnmatch(lower, pat.lower()):
                return pat
    return None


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


def extract_ipynb_text(ipynb_path: pathlib.Path) -> str:
    nb = json.loads(ipynb_path.read_text(encoding="utf-8", errors="replace"))
    chunks: list[str] = []
    for cell in nb.get("cells", []):
        if not isinstance(cell, dict):
            continue
        source = cell.get("source", "")
        if isinstance(source, list):
            chunks.append("".join(str(s) for s in source))
        else:
            chunks.append(str(source))
        for output in cell.get("outputs", []):
            if not isinstance(output, dict):
                continue
            for field in ("text", "evalue"):
                val = output.get(field)
                if isinstance(val, list):
                    chunks.append("".join(str(s) for s in val))
                elif val:
                    chunks.append(str(val))
            tb = output.get("traceback")
            if isinstance(tb, list):
                chunks.append("\n".join(str(s) for s in tb))
            data = output.get("data")
            if isinstance(data, dict):
                for mime in ("text/plain", "text/html", "text/markdown", "text/latex"):
                    mval = data.get(mime)
                    if isinstance(mval, list):
                        chunks.append("".join(str(s) for s in mval))
                    elif mval:
                        chunks.append(str(mval))
    return "\n".join(chunks)


def scan_search_json(
    search_json: pathlib.Path,
    exclude_dirs: list[tuple[str, ...]],
    public_solutions: bool,
    check_quiz_markers: bool,
    private_globs: list[str],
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
        if rel.parts:
            matched_glob = matches_private_globs(rel, private_globs)
            if matched_glob is not None:
                emit_error(
                    f"Private entry '{href}' (matching '{matched_glob}') found in {search_json}"
                )
                failed = True
                continue
            if not public_solutions and any(is_solution_entry(part) for part in rel.parts):
                emit_error(f"Solution entry '{href}' found in {search_json}")
                failed = True
                continue
            if is_excluded(rel, exclude_dirs):
                continue
            if public_solutions and any(is_solution_entry(part) for part in rel.parts):
                continue

        combined_text = "\n".join(
            str(entry.get(k) or "") for k in ("title", "section", "text")
        )
        scanned += 1
        if SOLUTION_RE.search(combined_text):
            emit_error(f"Leaked solution marker in {search_json} entry '{href}'")
            failed = True
        if check_quiz_markers:
            for label, pat in QUIZ_PATTERNS:
                if pat.search(combined_text):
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
        "--private-glob",
        action="append",
        default=[],
        help="Filename/directory glob disallowed anywhere in target_dir or search.json (repeatable)",
    )
    parser.add_argument(
        "--check-quiz-markers",
        action="store_true",
        help="Also fail on quiz answer markers ([correct], → True/False, data-answer=) in PDFs/HTML/notebooks/search.json",
    )
    parser.add_argument(
        "--scan-html",
        action="store_true",
        help="Also scan HTML, .ipynb, and search.json for solution markers (SOLUTIONS / INSTRUCTOR SOLUTIONS)",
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
    private_globs = [g.strip() for g in args.private_glob if g.strip()]

    failed = False
    pdfs: list[pathlib.Path] = []
    htmls: list[pathlib.Path] = []
    ipynbs: list[pathlib.Path] = []

    for path in sorted(target_dir.rglob("*")):
        rel = path.relative_to(target_dir)
        if "site_libs" in rel.parts:
            continue
        matched_glob = matches_private_globs(rel, private_globs)
        if matched_glob is not None:
            emit_error(f"Private path matching '{matched_glob}' found in deploy directory: {path}")
            failed = True
            continue
        if not args.public_solutions and is_solution_entry(path.name):
            emit_error(f"Solution path found in deploy directory: {path}")
            failed = True
            continue
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            pdfs.append(path)
        elif suffix == ".html":
            htmls.append(path)
        elif suffix == ".ipynb":
            ipynbs.append(path)

    if pdfs and shutil.which("pdftotext") is None:
        emit_error(
            f"Found {len(pdfs)} PDF(s) in '{target_dir}' but 'pdftotext' (poppler-utils) is not installed."
        )
        return 1

    scanned_pdfs = 0
    for pdf in pdfs:
        rel = pdf.relative_to(target_dir)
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
    scanned_ipynb = 0
    if args.scan_html or args.check_quiz_markers:
        for html in htmls:
            rel = html.relative_to(target_dir)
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

        for ipynb in ipynbs:
            rel = ipynb.relative_to(target_dir)
            if is_excluded(rel, exclude_dirs):
                continue
            if args.public_solutions and is_solution_entry(ipynb.name):
                continue
            try:
                text = extract_ipynb_text(ipynb)
            except (OSError, json.JSONDecodeError) as exc:
                emit_error(f"Failed to parse notebook {ipynb}: {exc}")
                failed = True
                continue
            scanned_ipynb += 1
            if args.scan_html and SOLUTION_RE.search(text):
                emit_error(f"Leaked solution marker detected in notebook: {ipynb}")
                failed = True
            if args.check_quiz_markers:
                for label, pat in QUIZ_PATTERNS:
                    if pat.search(text):
                        emit_error(f"Leaked quiz marker '{label}' detected in notebook: {ipynb}")
                        failed = True

        search_json = target_dir / "search.json"
        if search_json.is_file():
            s_failed, _ = scan_search_json(
                search_json,
                exclude_dirs=exclude_dirs,
                public_solutions=args.public_solutions,
                check_quiz_markers=args.check_quiz_markers,
                private_globs=private_globs,
            )
            failed = failed or s_failed

    if failed:
        return 1

    summary = f"Leak check passed: scanned {scanned_pdfs} PDF(s)"
    if args.scan_html or args.check_quiz_markers:
        summary += f", {scanned_html} HTML file(s), and {scanned_ipynb} notebook(s)"
    print(f"{summary} in '{target_dir}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
