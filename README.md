# akash-guna.github.io

My resume and website, both built from one file: [`cv.yaml`](cv.yaml).

## How it works

- **Edit** `cv.yaml` (on github.com or locally) and push to `master`.
- **Build:** the *Build resume and site* action renders `resume.pdf` with [RenderCV](https://docs.rendercv.com) and the site from `site/index.html.j2`, then publishes both to GitHub Pages. On pull requests it only builds, and the PDF is attached to the run as `resume-pdf` so you can check it before merging.
- **New papers:** every Monday the *Update papers* action looks me up on Semantic Scholar and arXiv and opens a pull request adding any paper whose title isn't in `cv.yaml`. Settings for that are in [`papers.yaml`](papers.yaml).

The old 2020 Anokha events site is kept under `legacy/anokha-2020/` and is served at `/legacy/anokha-2020/`.

## One-time setup

1. **Pages source:** Settings > Pages > Build and deployment > Source: **GitHub Actions**. Until this is set, merging to `master` will not publish the new site correctly.
2. **Paper PRs:** Settings > Actions > General > Workflow permissions: tick **Allow GitHub Actions to create and approve pull requests**.

## Build locally

```bash
pip install -r requirements.txt
rendercv render cv.yaml --pdf-path build/resume.pdf
python scripts/build_site.py --out _site --pdf build/resume.pdf
python -m http.server -d _site
```

## Layout

| Path | What it is |
| --- | --- |
| `cv.yaml` | The single source: profile, education, experience, publications, projects |
| `papers.yaml` | Name variants and ignore list for the paper updater |
| `site/` | Page template and stylesheet |
| `scripts/build_site.py` | Turns `cv.yaml` into `_site/index.html` |
| `scripts/update_papers.py` | Adds new papers from Semantic Scholar and arXiv |
| `.github/workflows/` | The two actions |
| `legacy/` | The previous site, unchanged |
