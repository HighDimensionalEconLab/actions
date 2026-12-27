# Quarto Build Action

A composite GitHub Action for building Quarto projects with Python (`uv`), optional Julia, TinyTeX, pre-upload leak checks, and PDF generation support.

## Features

- **Node 24 runtime**: Uses `setup-uv@v10.4.2`, `actions/cache@v6`, `upload-pages-artifact@v5`, `upload-artifact@v7`, `setup-julia@v3`, and `julia-actions/cache@v3`
- **Comprehensive built-in caching**:
  - Python `uv` wheels (`setup-uv`), `.jupyter_cache` cell execution, and auto-detected HuggingFace models (`~/.cache/huggingface`)
  - Julia depot (`~/.julia`) plus a persistent `QUARTO_JULIA_PROJECT` scratchspace environment for `QuartoNotebookRunner` (avoids re-resolving and precompiling in tmpfs on every run)
  - Quarto execution freezer (`--use-freezer` over `_freeze` / `.quarto/_freeze`) keyed on Quarto/Julia versions, profile, lockfiles, extensions, metadata, helper/data files, and included `_*` partials
  - TinyTeX + installed LaTeX packages (`~/.TinyTeX` keyed on architecture and `latex-packages`)
  - Preinstalled runner Chromium reuse (`/usr/bin/google-chrome` via `QUARTO_CHROMIUM`, skipping redundant Playwright Chromium downloads and skipping browser startup completely when all RevealJS slide PDFs hit `.pdf_cache`)
  - Automatic runner disk cleanup (`free-disk-space: 'auto'`) when PyTorch / NVIDIA CUDA dependencies are present
- **Pre-upload leak protection**: Sanitizes `output-dir` and `.notebooks`, strips `*_solutions.*` from `.notebooks` by default, checks source files and PDF/HTML/quiz markers via `check_pdf_leaks.py`, and runs an optional caller `leak-check` hook *before* uploading any artifact
- **PR-aware artifacts**: Skips `github-pages` and `notebooks` artifact uploads on `pull_request` events by default while still running all builds and leak checks

## Usage

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - uses: HighDimensionalEconLab/actions/quarto-build@v1
        with:
          apt-packages: 'ffmpeg graphviz librsvg2-bin poppler-utils'
          quarto-profile: 'lectures'
          build-slide-pdfs: 'false'
          notebooks-artifact: 'false'
          leak-check: |
            bash _extensions/assessment/check_deploy_leaks.sh \
              --private 'exam*' --private 'midterm*' --private 'final*' \
              .lectures_output

      - if: github.event_name == 'pull_request'
        uses: HighDimensionalEconLab/actions/netlify-preview@v1
        with:
          netlify-auth-token: ${{ secrets.NETLIFY_AUTH_TOKEN }}
          netlify-site-id: ${{ secrets.NETLIFY_SITE_ID }}
```

## Inputs

| Input | Description | Default |
|-------|-------------|---------|
| `apt-packages` | Space-separated list of apt packages to install | `ffmpeg graphviz librsvg2-bin poppler-utils` |
| `latex-packages` | Space-separated LaTeX packages to install via `tlmgr` | `pgfplots standalone environ trimspaces dvisvgm tikz-qtree luatex85 pdftexcmds` |
| `use-freezer` | Enable Quarto `--use-freezer` and cache `_freeze` / `.quarto/_freeze` (`true`, `false`, or `auto` = Julia only) | `true` |
| `cache-tinytex` | Cache `~/.TinyTeX` and installed LaTeX packages across runs | `true` |
| `cache-huggingface` | Cache `~/.cache/huggingface` (`auto`, `true`, or `false`) | `auto` |
| `free-disk-space` | Free unused runner toolchains before setup (`auto`, `true`, or `false`) | `auto` |
| `pdf-cache-dir` | Directory for PDF cache | `.pdf_cache` |
| `quarto-args` | Additional arguments to pass to `quarto render` | `''` |
| `quarto-profile` | Quarto profile(s) to use (comma-separated) | `lectures` |
| `output-dir` | Output directory for rendered Quarto project | `.lectures_output` |
| `pages-artifact` | Upload GitHub Pages artifact (`true`, `false`, or `auto` = skip on PRs) | `auto` |
| `notebooks-artifact` | Prepare `.notebooks` directory (and upload when enabled) | `true` |
| `upload-notebooks-on-pr` | Upload `notebooks` artifact on `pull_request` events | `false` |
| `exclude-solution-notebooks` | Exclude/remove `*_solutions.*` from `.notebooks` before checks and upload | `true` |
| `artifact-name` | Name for the notebooks artifact | `notebooks` |
| `notebooks-source-dir` | Directory with additional notebook repository files to copy | `notebooks_repo` |
| `include-uv-lock` | Include `pyproject.toml` and `uv.lock` in notebooks artifact | `true` |
| `include-pip-requirements` | Include `pip freeze` `requirements.txt` in notebooks artifact | `true` |
| `include-julia-project` | Include Julia `Project.toml` and `Manifest.toml` in notebooks artifact | `true` |
| `build-slide-pdfs` | Whether to build RevealJS slide PDFs using Playwright | `true` |
| `openai-api-key` | Optional `OPENAI_API_KEY` scoped strictly to `quarto render` | `''` |
| `check-pdf-leaks` | Run `scripts/check_pdf_leaks.py` on `output-dir` and `.notebooks` before uploads | `true` |
| `public-solutions` | Allow `*_solutions.*` in `output-dir` during built-in checks | `false` |
| `marker-exclude-dirs` | Space-separated directory prefixes excluded from marker scans | `''` |
| `check-quiz-markers` | Fail if quiz answer markers (`[correct]`, `→ True/False`, `data-answer=`) appear in non-excluded PDF/HTML | `false` |
| `leak-check` | Optional bash command/script run after `.notebooks` prep and before uploads | `''` |

## License

MIT
