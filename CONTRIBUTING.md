# Contributing to MindBlowing

Thank you for helping improve **MindBlowing**!

## How to Contribute

1. **Fork & Branch**: Create a feature branch from `main` (e.g. `feat/new-shader-preset`).
2. **Test Locally**:
   - Validate Python backend: `python3 -m py_compile app/server.py`
   - Validate shell scripts: `bash -n scripts/install-blueprint1.sh scripts/check-conflicts.sh app/launch.sh`
   - Validate catalog & UI JS: `python3 -m json.tool web/catalog.json >/dev/null && node --check web/app.js`
   - Run `./scripts/check-conflicts.sh` on Ubuntu 24.04+ / Linux Mint 22+ to verify PipeWire and display-server compatibility.
3. **Catalog Additions**:
   - When adding a repository to `web/catalog.json`, include accurate `display` (`x11`, `wayland`, `both`), `gpu` (`none`, `integrated`, `midrange`, `rtx3060`), and `ubuntu24` (`ready`, `avoid`, `incompatible`, `kernel-caveat`) metadata.
4. **Pull Requests**: Open a PR with a clear description of the change and hardware tested.
