# Release Notes

## v1.6.1

- Extract inline Python helper blocks (`build_config.py`, `prune_stale_freeze.py`, `prune_staged_indexes.py`) into `quarto-build/scripts/` to fix a bash heredoc delimiter indentation error inside `Render Quarto Project` when `use-freezer` is enabled.

## v1.6.0

- **Quarto execution freezer & `.jupyter_cache` caching (`use-freezer: 'true'`)**:
  - Passes `--use-freezer` by default and caches `_freeze` / `.quarto/_freeze` (plus dependency-scoped `**/.jupyter_cache/**`) across runs so untouched Julia and Python documents thaw directly without booting kernels.
  - Cache keys hash architecture, Quarto/Julia versions, active profile, `quarto-args`, lockfiles (`uv.lock`, `Manifest.toml`), `_quarto*.yml`, `_metadata.yml`, `_extensions/**`, `_*` included partials (including `quizzes/_*.qmd`), nested `scripts/**` and `data/**` trees, and side-input files (`*.py`, `*.jl`, `*.js`, `*.csv`, `*.json`, `*.jsonl`, `*.yaml`, `*.gz`, `*.zip`, `*.parquet`, `*.bib`, `*.tex`, `*.lua`, etc.).
  - Prunes stale `.quarto/_freeze/<doc>` directories before `quarto render` when a `.qmd` changes or is deleted so renamed/deleted figures never carry over as orphans, and preserves git-tracked `_freeze/` files when present.
- **Persistent Julia `QuartoNotebookRunner` environment**: Pre-instantiates Quarto's `julia-engine` server environment inside `~/.julia/scratchspaces/quarto-notebook-runner-<quarto>-<julia>` with `JULIA_LOAD_PATH="@:@stdlib"` (matching Quarto's runtime load path and persisted by `julia-actions/cache@v3`) and exports `QUARTO_JULIA_PROJECT`, avoiding ~100s of tmpfs resolution and precompilation on every Julia build; removes the unused `**/.cache/**` cache step.
- **TinyTeX & LaTeX package caching (`cache-tinytex: 'true'`)**: Caches `~/.TinyTeX` keyed on runner architecture and `latex-packages` (with proper x86_64 and ARM64 `aarch64-linux` binary paths), skipping TinyTeX downloads and CTAN `tlmgr` calls on cache hits with automatic self-healing.
- **Playwright / Chromium deduplication & RevealJS PDF asset hashing**:
  - Verifies and reuses preinstalled runner Chrome (`/usr/bin/google-chrome` via `QUARTO_CHROMIUM`) in `slides_to_pdf.py`, skipping the ~300 MB Playwright Chromium download whenever system Chrome is present (with pinned `scripts/uv.lock`, `chrome-headless-shell` support, and self-healing fallback).
  - Hashes companion `<stem>_files/` assets and referenced local static images alongside rendered HTML and `.qmd` sources, prunes orphaned cached PDFs, and skips browser startup completely when all slide PDFs hit `.pdf_cache`.
- **Built-in HuggingFace caching & disk cleanup (`cache-huggingface: 'auto'`, `free-disk-space: 'auto'`)**: Parses active `pyproject.toml` dependencies via `tomllib` to cache `~/.cache/huggingface` with exact content-addressed keys (avoiding per-commit multi-GB re-uploads) and free unused runner toolchains (~25 GB) when PyTorch / NVIDIA CUDA dependencies are active.
- **Hardened leak checks & Netlify staging**:
  - Expands `check_pdf_leaks.py` to scan `*.ipynb` cell sources/outputs, reject non-public `*_solutions.*` and `--private-glob` paths across all file types, and inspect `title`, `section`, and `text` in `search.json`.
  - Updates `netlify-preview` to prune excluded private/solution entries from `search.json`, `listings.json`, and `sitemap.xml` during staging, and refines default `private-globs` so `examples/` and `final_practice_problems` are preserved while `exams`, `midterm*`, `*_midterm*`, `final_exam*`, `final_[0-9]*`, `*question_bank*`, and `*test_bank*` are blocked.
- **Release tag safety (`release.yml`)**: Adds concurrency serialization, `origin/main` ancestry checks, draft/prerelease guards, and `sort -V` highest-semver checks before moving floating major tags (`v1`).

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