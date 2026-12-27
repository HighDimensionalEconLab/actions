# Netlify PR Preview Action

A composite GitHub Action that stages a trimmed, leak-verified copy of rendered Quarto output (HTML + PDFs) into a temporary directory, deploys a preview to Netlify using `netlify-cli@27`, and posts/updates a sticky PR comment with the live preview URL.

`NETLIFY_AUTH_TOKEN` is passed strictly to the `netlify-cli` command via environment variable (never during `quarto render` or workspace leak-check scripts, and never as a CLI flag).

## Usage

```yaml
- name: Deploy PR Preview to Netlify
  if: github.event_name == 'pull_request'
  uses: HighDimensionalEconLab/actions/netlify-preview@v1
  with:
    dir: '.lectures_output'
    netlify-auth-token: ${{ secrets.NETLIFY_AUTH_TOKEN }}
    netlify-site-id: ${{ secrets.NETLIFY_SITE_ID }}
    private-globs: 'exams exam.* exam_* exam-* exam[0-9]* midterm* *_midterm* final_exam* *_final_exam* final_[0-9]* *_final_[0-9]* final-* final.* finals* *question_bank* *test_bank*'
    public-solutions: 'false'
    marker-exclude-dirs: ''
    check-quiz-markers: 'false'
```

## Inputs

| Input | Description | Default |
|-------|-------------|---------|
| `dir` | Directory containing rendered site output | `.lectures_output` |
| `netlify-auth-token` | Netlify personal access token (skips deploy gracefully if empty) | `''` |
| `netlify-site-id` | Netlify project/site ID (skips deploy gracefully if empty) | `''` |
| `public-solutions` | Allow `*_solutions.*` files in preview output | `false` |
| `include-ipynb` | Include `*.ipynb` files in preview output | `false` |
| `private-globs` | Space-separated filename globs excluded from staging and blocked by leak checks | `exams exam.* exam_* exam-* exam[0-9]* midterm* *_midterm* final_exam* *_final_exam* final_[0-9]* *_final_[0-9]* final-* final.* finals* *question_bank* *test_bank*` |
| `marker-exclude-dirs` | Space-separated directory names excluded from `SOLUTION`/quiz marker scans | `''` |
| `check-quiz-markers` | Fail if `[correct]`, `→ True`, or `→ False` appear in non-excluded PDF/HTML | `false` |
| `alias` | Netlify deploy alias (defaults to `pr-<number>` on PRs) | `''` |
| `post-comment` | Post or update a sticky PR comment with the preview URL | `true` |

## Trimming & Leak Protection

1. Copies `dir/` to a temporary directory via `rsync -a`, excluding `.*` (all hidden files/dirs), `*.qmd`, `*.tex`, `*.bib`, `*.pem`, `*.key`, `*.ipynb` (unless `include-ipynb: 'true'`), `*_solutions.*`/`*_solutions_files` (unless `public-solutions: 'true'`), and every pattern in `private-globs`.
2. Prunes empty directories and strips any excluded private/solution entries from `search.json`, `listings.json`, and `sitemap.xml`.
3. Runs `_extensions/assessment/check_deploy_leaks.sh` (if present in the caller repository) against the staged directory.
4. Runs `quarto-build/scripts/check_pdf_leaks.py` (including `--private-glob` and `search.json` `title`/`section`/`text` checks) against the staged directory; fails closed if PDFs exist and `pdftotext` is unavailable.
5. Deploys only after all checks pass; deletes the temporary directory via `trap` / `always()`.
