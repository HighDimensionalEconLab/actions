"""Generate PDFs for RevealJS HTML slides with hash-based caching.

Environment variables:
    QUARTO_PROJECT_OUTPUT_DIR  Output directory (default: .lectures_output)
    PDF_CACHE_DIR              Cache directory (default: .pdf_cache)
    QUARTO_CHROMIUM            Optional system Chrome/Chromium executable path
    CI                         If set, adds --no-sandbox etc. to browser args
"""

import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

from playwright.async_api import async_playwright

SLIDE_WIDTH = 1280
SLIDE_HEIGHT = 720

LOCAL_ASSET_ATTR_RE = re.compile(
    r"""(?:src|data-src|href|data-background-image)\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)

# RevealJS print-pdf mode sets display:inline-block on slide children for
# vertical centering.  Chromium's print engine treats inline-block as an
# atomic box that cannot split across page boundaries.  When the 10%
# RevealJS margin makes the slide section taller than the PDF page, later
# slides progressively drift off the page boundary.  An inline-block child
# that doesn't fit in the remaining page space is pushed out entirely,
# producing a blank page.  Forcing display:block on list elements in print
# media fixes this without affecting flex column layouts or tables.
PRINT_FIX_CSS = """
@media print {
    .reveal .slides section > ul,
    .reveal .slides section > ol {
        display: block !important;
    }
}
"""


def compute_file_hash(file_path: str) -> str:
    hash_algo = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_algo.update(chunk)
    return hash_algo.hexdigest()


def is_revealjs_file(filepath: str) -> bool:
    with open(filepath, "r", errors="ignore") as f:
        content = f.read()
        return "site_libs/revealjs" in content


async def convert_slide(page, html_file_path: str, cache_pdf_path: str) -> bool:
    """Convert a single RevealJS HTML file to PDF. Returns True on success."""
    file_url = f"file://{os.path.abspath(html_file_path)}?print-pdf"
    print(f"  Converting: {html_file_path} -> {cache_pdf_path}")

    try:
        await page.goto(file_url, wait_until="networkidle", timeout=60000)

        # Wait for MathJax to finish rendering (if present)
        try:
            await page.evaluate("() => MathJax.startup.promise")
            print("    MathJax rendering complete")
        except Exception:
            print("    No MathJax detected (or already done)")

        # Fix inline-block elements that cause blank pages in print mode
        await page.add_style_tag(content=PRINT_FIX_CSS)

        # Brief pause for RevealJS print-pdf CSS restructuring
        await page.wait_for_timeout(2000)

        await page.pdf(
            path=cache_pdf_path,
            width=f"{SLIDE_WIDTH}px",
            height=f"{SLIDE_HEIGHT}px",
            print_background=True,
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
        )
        print(f"    Done: {cache_pdf_path}")
        return True

    except Exception as e:
        print(f"    ERROR converting {html_file_path}: {e}", file=sys.stderr)
        return False


def compute_slide_hash(html_file_path: str, relative_path: str, output_dir: str) -> str:
    """Hash rendered HTML, optional source .qmd, <stem>_files/**, and referenced local assets."""
    hasher = hashlib.sha256()
    hasher.update(compute_file_hash(html_file_path).encode("ascii"))

    source_path = os.path.splitext(relative_path)[0] + ".qmd"
    if os.path.isfile(source_path):
        hasher.update(b":qmd:")
        hasher.update(compute_file_hash(source_path).encode("ascii"))

    files_dir = os.path.splitext(html_file_path)[0] + "_files"
    seen_assets: set[str] = set()
    if os.path.isdir(files_dir):
        for root, dirs, files in os.walk(files_dir):
            dirs.sort()
            for filename in sorted(files):
                asset_path = os.path.join(root, filename)
                if os.path.isfile(asset_path):
                    abs_asset = os.path.realpath(asset_path)
                    seen_assets.add(abs_asset)
                    rel_asset = os.path.relpath(asset_path, files_dir)
                    hasher.update(b":asset:")
                    hasher.update(rel_asset.encode("utf-8"))
                    hasher.update(b"=")
                    hasher.update(compute_file_hash(asset_path).encode("ascii"))

    # Also hash local static assets referenced by the slide HTML outside site_libs/ and <stem>_files/
    abs_output_root = os.path.realpath(output_dir)
    html_dir = os.path.dirname(os.path.abspath(html_file_path))
    try:
        html_text = Path(html_file_path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        html_text = ""

    referenced_local: list[tuple[str, str]] = []
    for raw_ref in sorted(set(LOCAL_ASSET_ATTR_RE.findall(html_text))):
        ref = unquote(raw_ref.split("#", 1)[0].split("?", 1)[0]).strip()
        if (
            not ref
            or ref.startswith(("http://", "https://", "//", "data:", "mailto:", "javascript:"))
            or "site_libs/" in ref
            or ref.endswith(".html")
        ):
            continue
        candidate = (
            os.path.join(abs_output_root, ref.lstrip("/"))
            if ref.startswith("/")
            else os.path.join(html_dir, ref)
        )
        real_candidate = os.path.realpath(candidate)
        if (
            real_candidate not in seen_assets
            and os.path.isfile(real_candidate)
            and (
                real_candidate == abs_output_root
                or real_candidate.startswith(abs_output_root + os.sep)
            )
        ):
            seen_assets.add(real_candidate)
            referenced_local.append((os.path.relpath(real_candidate, abs_output_root), real_candidate))

    for rel_ref, real_candidate in sorted(referenced_local):
        hasher.update(b":ref:")
        hasher.update(rel_ref.encode("utf-8"))
        hasher.update(b"=")
        hasher.update(compute_file_hash(real_candidate).encode("ascii"))

    return hasher.hexdigest()


async def generate_pdfs(output_dir: str, cache_dir: str) -> int:
    """Walk output_dir for RevealJS HTML files, convert to PDF with caching.

    Returns the number of failures (0 = success).
    """
    os.makedirs(cache_dir, exist_ok=True)
    hash_file = os.path.join(cache_dir, ".html_hashes.json")

    if os.path.exists(hash_file):
        with open(hash_file, "r") as f:
            previous_hashes = json.load(f)
    else:
        previous_hashes = {}

    # Collect RevealJS HTML files in deterministic order
    slides = []
    for dirpath, dirnames, filenames in os.walk(output_dir):
        dirnames.sort()
        if "site_libs" in Path(dirpath).parts:
            continue
        for filename in sorted(filenames):
            if filename.endswith(".html"):
                html_file_path = os.path.join(dirpath, filename)
                if is_revealjs_file(html_file_path):
                    slides.append(html_file_path)

    if not slides:
        print("No RevealJS HTML files found.")
        return 0

    print(f"Found {len(slides)} RevealJS slide(s)")

    current_hashes = {}
    active_cache_pdfs: set[str] = set()
    slides_to_convert = []

    for html_file_path in slides:
        relative_path = os.path.relpath(html_file_path, output_dir)
        combined_hash = compute_slide_hash(html_file_path, relative_path, output_dir)

        path_hash = hashlib.md5(relative_path.encode("utf-8")).hexdigest()
        cache_pdf_name = f"{path_hash}.pdf"
        active_cache_pdfs.add(cache_pdf_name)
        cache_pdf_path = os.path.join(cache_dir, cache_pdf_name)

        pdf_file_name = os.path.splitext(os.path.basename(html_file_path))[0] + ".pdf"
        pdf_file_path = os.path.join(os.path.dirname(html_file_path), pdf_file_name)

        if (
            previous_hashes.get(relative_path) == combined_hash
            and os.path.exists(cache_pdf_path)
        ):
            print(f"Using cached PDF for {html_file_path}")
            current_hashes[relative_path] = combined_hash
            shutil.copy2(cache_pdf_path, pdf_file_path)
        else:
            slides_to_convert.append(
                (html_file_path, relative_path, combined_hash, cache_pdf_path, pdf_file_path)
            )

    failures = 0
    if slides_to_convert:
        browser_args = []
        if os.environ.get("CI"):
            browser_args = ["--no-sandbox", "--disable-gpu", "--disable-setuid-sandbox"]

        chromium_env = os.environ.get("QUARTO_CHROMIUM", "").strip()
        executable_path = (
            chromium_env
            if chromium_env and os.path.isfile(chromium_env) and os.access(chromium_env, os.X_OK)
            else None
        )

        async with async_playwright() as p:
            browser = None
            if executable_path:
                try:
                    print(f"Launching preinstalled Chromium: {executable_path}")
                    browser = await p.chromium.launch(
                        executable_path=executable_path,
                        headless=True,
                        args=browser_args,
                    )
                except Exception as exc:
                    print(
                        f"Warning: failed to launch QUARTO_CHROMIUM ({executable_path}): {exc}; "
                        "falling back to Playwright Chromium",
                        file=sys.stderr,
                    )
            if browser is None:
                if not os.path.isfile(p.chromium.executable_path):
                    subprocess.run(
                        [sys.executable, "-m", "playwright", "install", "chromium"],
                        check=True,
                    )
                browser = await p.chromium.launch(headless=True, args=browser_args)

            page = await browser.new_page()

            for (
                html_file_path,
                relative_path,
                combined_hash,
                cache_pdf_path,
                pdf_file_path,
            ) in slides_to_convert:
                success = await convert_slide(page, html_file_path, cache_pdf_path)
                if not success:
                    failures += 1
                    continue
                current_hashes[relative_path] = combined_hash
                shutil.copy2(cache_pdf_path, pdf_file_path)

            await browser.close()

    with open(hash_file, "w") as f:
        json.dump(current_hashes, f)

    if failures == 0:
        for entry in os.listdir(cache_dir):
            if entry.endswith(".pdf") and entry not in active_cache_pdfs:
                try:
                    os.unlink(os.path.join(cache_dir, entry))
                except OSError:
                    pass

    print(f"\nFinished: {len(slides) - failures}/{len(slides)} succeeded")
    return failures


if __name__ == "__main__":
    output_dir = os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", ".lectures_output")
    cache_dir = os.environ.get("PDF_CACHE_DIR", ".pdf_cache")
    print(f"Generating PDFs for RevealJS slides in {output_dir}. Cache: {cache_dir}")
    failures = asyncio.run(generate_pdfs(output_dir, cache_dir))
    sys.exit(1 if failures else 0)
