# Actions

Reusable GitHub Actions for HighDimensionalEconLab Quarto course and research sites:

- [`quarto-build`](quarto-build/README.md): Sets up Python (`uv`), optional Julia, Quarto, and TinyTeX, renders a Quarto project, runs pre-upload leak checks, and uploads Pages/notebooks artifacts.
- [`netlify-preview`](netlify-preview/README.md): Stages a trimmed, leak-verified copy of rendered output, deploys a Netlify PR preview, and maintains a sticky PR comment.