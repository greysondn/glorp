---
description: Build the site on your machine, and publish it with GitHub Actions.
---

# Build and publish these docs

The site is built with MkDocs and the [Lab Lattice theme](https://greysondn.github.io/mkdocs-lab-lattice/), with its `glorp` extra, which compiles a grammar and so needs a C compiler.

## Build on your machine

Run these from the repository's folder.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements-docs.txt
```

```powershell
mkdocs serve
```

The site is at `http://127.0.0.1:8000/glorp/`. To check it the way the workflow does:

```powershell
mkdocs build --strict
```

The first build needs the network, because the `selfhost` plugin downloads what the pages load from other hosts.

## Publish

The workflow in `.github/workflows/docs.yaml` runs on each push to `main`, and can be started by hand. It builds with `--strict`, then publishes to the `gh-pages` branch with [mike](https://github.com/jimporter/mike) as version `dev`, alias `latest`.

Set the repository up once:

1. Under Settings, Actions, General, set Workflow permissions to "Read and write permissions".
2. Push `main` and wait for the workflow to create the `gh-pages` branch.
3. Under Settings, Pages, choose "Deploy from a branch", branch `gh-pages`, folder `/ (root)`.

The first run therefore publishes the site to a branch that nobody is serving, as designed.
