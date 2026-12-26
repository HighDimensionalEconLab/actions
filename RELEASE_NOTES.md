# Release Notes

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