#!/usr/bin/env python3
"""Scan rendered PDF (and optionally HTML) files for leaked solution or quiz markers.

Uses `pdftotext` from poppler-utils to extract text from PDFs. Fails closed if any
PDF exists and `pdftotext` is not installed.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys

SOLUTION_MARKERS = ("SOLUTIONS", "INSTRUCTOR SOLUTIONS")
QUIZ_MARKERS = ("[correct]", "\u2192 True", "\u2192 False")


def is_excluded(rel_path: pathlib.PurePath, exclude_dirs: set[str]) -> bool:
    return any(part in exclude_dirs for part in rel_path.parts[:-1])


def is_solution_file(path: pathlib.Path) -> bool:
    return path.stem.endswith("_solutions")


def emit_error(message: str) -> None:
    prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else "ERROR: "
    print(f"{prefix}{message}", file=sys.stderr)


def extract_pdf_text(pdf_path: pathlib.Path) -> str:
    result = subprocess.run(
        ["pdftotext", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"pdftotext failed on {pdf_path} (exit {result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target_dir", type=pathlib.Path, help="Directory to scan")
    parser.add_argument(
        "--public-solutions",
        action="store_true",
        help="Allow *_solutions.pdf files and skip scanning their contents for solution markers",
    )
    parser.add_argument(
        "--exclude-dir",
        action="append",
        default=[],
        help="Directory name whose contents are excluded from marker scans (repeatable)",
    )
    parser.add_argument(
        "--check-quiz-markers",
        action="store_true",
        help="Also fail on quiz answer markers ([correct], → True, → False) in PDFs and HTML",
    )
    args = parser.parse_args(argv)

    target_dir = args.target_dir
    if not target_dir.is_dir():
        emit_error(f"Directory does not exist: {target_dir}")
        return 1

    exclude_dirs = {d.strip("/") for d in args.exclude_dir if d.strip("/")}
    pdfs = sorted(p for p in target_dir.rglob("*.pdf") if p.is_file())
    htmls = sorted(
        p for p in target_dir.rglob("*.html") if p.is_file() and "site_libs" not in p.parts
    )

    if pdfs and shutil.which("pdftotext") is None:
        emit_error(
            f"Found {len(pdfs)} PDF(s) in '{target_dir}' but 'pdftotext' (poppler-utils) is not installed."
        )
        return 1

    failed = False
    scanned_pdfs = 0
    for pdf in pdfs:
        rel = pdf.relative_to(target_dir)
        if not args.public_solutions and is_solution_file(pdf):
            emit_error(f"Solution PDF found in deploy directory: {pdf}")
            failed = True
            continue
        if is_excluded(rel, exclude_dirs):
            continue
        if args.public_solutions and is_solution_file(pdf):
            continue

        try:
            text = extract_pdf_text(pdf)
        except RuntimeError as exc:
            emit_error(str(exc))
            failed = True
            continue

        scanned_pdfs += 1
        for marker in SOLUTION_MARKERS:
            if marker in text:
                emit_error(f"Leaked solution marker '{marker}' detected in PDF: {pdf}")
                failed = True
        if args.check_quiz_markers:
            for marker in QUIZ_MARKERS:
                if marker in text:
                    emit_error(f"Leaked quiz marker '{marker}' detected in PDF: {pdf}")
                    failed = True

    scanned_html = 0
    if args.check_quiz_markers:
        for html in htmls:
            rel = html.relative_to(target_dir)
            if is_excluded(rel, exclude_dirs):
                continue
            if args.public_solutions and is_solution_file(html):
                continue
            text = html.read_text(encoding="utf-8", errors="replace")
            scanned_html += 1
            for marker in QUIZ_MARKERS:
                if marker in text:
                    emit_error(f"Leaked quiz marker '{marker}' detected in HTML: {html}")
                    failed = True

    if failed:
        return 1

    summary = f"PDF leak check passed: scanned {scanned_pdfs} PDF(s)"
    if args.check_quiz_markers:
        summary += f" and {scanned_html} HTML file(s)"
    print(f"{summary} in '{target_dir}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
