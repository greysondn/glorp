---
description: Install glorp from a checkout.
---

# Install glorp

You need Python 3.11 or later. Glorp is not on PyPI, and the package there with the same name is someone else's.

Run these from the repository's folder.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -e .
```

```powershell
glorp --help
```

## Editor support

These are separate repositories, each with its own instructions:

- [vscode-glorp](https://greysondn.github.io/vscode-glorp/): coloring and error marks in VS Code and VSCodium.
- [glorp-language-server](https://greysondn.github.io/glorp-language-server/): error marks in other editors.
- [tree-sitter-glorp](https://greysondn.github.io/tree-sitter-glorp/): the grammar.
- [pygments-glorp](https://greysondn.github.io/pygments-glorp/): highlighting in documents.
