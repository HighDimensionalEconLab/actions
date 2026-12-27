# Release Notes

## v1.6.0

- **Quarto execution freezer caching (`use-freezer: 'true'`)**: Passes `--use-freezer` by default and caches `_freeze` / `.quarto/_freeze` across runs so untouched Julia and Python documents thaw directly without re-executing kernels. Cache keys hash Quarto/Julia versions, active profile, lockfiles (`uv.lock`, `Manifest.toml`), `_quarto*.yml`, `_metadata.yml`, `_extensions/**`, `_*` included partials, and side-input helper/data files (`*.py`, `*.jl`, `*.csv`, `*.json`, `*.parquet`, `*.bib`, `*.tex`, `*.lua`, etc.) so shared dependency edits invalidate cleanly.
- **Persistent Julia `QuartoNotebookRunner` environment**: Pre-instantiates Quarto's `julia-engine` server environment inside `~/.julia/scratchspaces/quarto-notebook-runner-<quarto>-<julia>` (persisted by `julia-actions/cache@v3`) and exports `QUARTO_JULIA_PROJECT`, avoiding ~100s of tmpfs resolution and precompilation on every Julia build; removes the unused `**/.cache/**` cache step.
- **TinyTeX & LaTeX package caching (`cache-tinytex: 'true'`)**: Caches `~/.TinyTeX` keyed on runner architecture and `latex-packages`, skipping TinyTeX downloads and CTAN `tlmgr` calls on cache hits with automatic self-healing if binaries are missing.
- **Playwright / Chromium deduplication & RevealJS PDF asset hashing**:
  - Reuses preinstalled runner Chrome (`/usr/bin/google-chrome` via `QUARTO_CHROMIUM`) in `slides_to_pdf.py`, skipping the ~300 MB Playwright Chromium download whenever system Chrome is present (and caching `~/.cache/ms-playwright` otherwise).
  - Hashes companion `<stem>_files/` figures/assets alongside rendered HTML and `.qmd` sources so figure changes reliably invalidate `.pdf_cache`, and skips launching headless Chrome altogether when all slide PDFs hit cache.
- **Built-in HuggingFace caching & disk cleanup (`cache-huggingface: 'auto'`, `free-disk-space: 'auto'`)**: Automatically caches `~/.cache/huggingface` when HuggingFace/Transformers dependencies are present and frees unused runner toolchains (~25 GB) when PyTorch / NVIDIA CUDA wheels are detected.
- **Safer default `private-globs` in `netlify-preview`**: Refined default `private-globs` from `exam* midterm* final*` to `exams exam.* exam_* exam-* exam[0-9]* midterm* final_exam* final-* final.* finals*` so public `examples/` directories and `final_practice_problems` pages are preserved while all exam directories and files remain excluded and leak-checked.

## v1.5.0

- **Node 24 modernization**: Upgraded `astral-sh/setup-uv` (`v10.4.2`), `actions/cache` (`v6`), `actions/upload-pages-artifact` (`v5`), `actions/upload-artifact` (`v7`), `julia-actions/setup-julia` (`v3`), and `julia-actions/cache` (`v3`).
- **Pre-upload leak protection**:
  - Sanitizes `output-dir` (guarded against `.` or `/`; removes nested `.venv`, `.git`, `.env*`, `.secrets.env`, `*.pem`, `*.key` including symlinks) and excludes dotfiles, `*_solutions.*`, and `*_solutions_files` from `.notebooks` by default (`exclude-solution-notebooks: 'true'`).
  - Adds shared `quarto-build/scripts/check_pdf_leaks.py` (word-boundary `SOLUTIONS`, case-insensitive extensions, path-prefix exclusions, `data-answer=`/entity quiz markers, optional HTML/`search.json` scan; fails closed when PDFs exist without `pdftotext`) and runs it on both `output-dir` and `.notebooks` before any artifact upload.
  - Adds optional `leak-check` hook executed *before* uploading Pages or notebooks artifacts.
  - Adds optional `openai-api-key` input scoped strictly to `quarto render`.
- **Faster, more reliable CI**:
  - Installs TinyTeX via `rstudio/tinytex-releases/releases/latest` redirect (avoids unauthenticated GitHub API `403` rate limits) with fallback to `quarto install tinytex --no-prompt`.
  - Reuses preinstalled runner Chromium (`/usr/bin/google-chrome`) instead of downloading a duplicate Quarto Chromium.
  - **Behavior change on PRs**: `pages-artifact` defaults to `'auto'` (skips upload on `pull_request`), `upload-notebooks-on-pr` defaults to `'false'`, and `exclude-solution-notebooks` defaults to `'true'`. Callers that need the old behavior can opt back in explicitly.
  - Fixes `slides_to_pdf.py` to hash rendered HTML (not only `.qmd`), record hashes only on successful conversion, and respect `QUARTO_PROJECT_OUTPUT_DIR` / `PDF_CACHE_DIR`; bumps Playwright to `>=1.66.0`.
- **Shell safety**: Removed `${{ inputs.* }}` interpolation from all `run:` blocks in favor of `env:` bindings, normalized multi-line list inputs, and parsed `quarto-args` with `shlex.split`.
- **New `netlify-preview` composite action**: Isolates staging/leak checks from `NETLIFY_AUTH_TOKEN`, strips hidden/`*.ipynb`/`*.pem`/`*.key`/private files, deploys via `netlify-cli@27`, cleans up staged temp dir, and posts/updates a bot-verified sticky PR comment using the PR head SHA.

## v1.4.2

Fix blank pages in Playwright PDF generation caused by RevealJS print-pdf
mode setting `display: inline-block` on slide children. Chromium's print
engine treats inline-block as an atomic box that cannot split across page
boundaries, producing blank pages when combined with the RevealJS margin.

## v1.4.1

This release includes updates and bug fixes.