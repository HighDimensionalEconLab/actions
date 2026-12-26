# Release Notes

## v1.5.0

- **Node 24 modernization**: Upgraded `astral-sh/setup-uv` (`v10`), `actions/cache` (`v6`), `actions/upload-pages-artifact` (`v5`), `actions/upload-artifact` (`v7`), `julia-actions/setup-julia` (`v3`), and `julia-actions/cache` (`v3`).
- **Pre-upload leak protection**:
  - Sanitizes `output-dir` (removes `.venv`, `.git`, `.env*`, `.secrets.env`, `*.pem`, `*.key`) and excludes `*_solutions.ipynb` from `.notebooks` by default (`exclude-solution-notebooks: 'true'`).
  - Adds shared `quarto-build/scripts/check_pdf_leaks.py` (fails closed when PDFs exist without `pdftotext`) and built-in source/PDF/quiz-marker checks before any artifact upload.
  - Adds optional `leak-check` hook executed *before* uploading Pages or notebooks artifacts.
- **Faster, more reliable CI**:
  - Installs TinyTeX via `rstudio/tinytex-releases/releases/latest` redirect (avoids unauthenticated GitHub API `403` rate limits) with fallback to `quarto install tinytex --no-prompt`.
  - Reuses preinstalled runner Chromium (`/usr/bin/google-chrome`) instead of downloading a duplicate Quarto Chromium.
  - Skips `upload-pages-artifact` (`pages-artifact: 'auto'`) and notebooks artifact upload (`upload-notebooks-on-pr: 'false'`) on `pull_request` events while still preparing and leak-checking both.
  - Passes `QUARTO_PROJECT_OUTPUT_DIR` and `PDF_CACHE_DIR` into `slides_to_pdf.py` and bumps Playwright to `>=1.66.0`.
- **Shell safety**: Removed `${{ inputs.* }}` interpolation from all `run:` blocks in favor of `env:` bindings.
- **New `netlify-preview` composite action**: Stages a trimmed, leak-verified copy of rendered output in a temp directory, isolates `NETLIFY_AUTH_TOKEN` to `netlify-cli@27`, deploys the preview, and posts/updates a sticky PR comment.

## v1.4.2

Fix blank pages in Playwright PDF generation caused by RevealJS print-pdf
mode setting `display: inline-block` on slide children. Chromium's print
engine treats inline-block as an atomic box that cannot split across page
boundaries, producing blank pages when combined with the RevealJS margin.

## v1.4.1

This release includes updates and bug fixes.