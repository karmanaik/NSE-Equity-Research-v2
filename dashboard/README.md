# Static dashboard

Run `python scripts/build_dashboard_data.py` from the repository root after installing the project (`pip install -e .`) and generating research reports. Serve this directory over HTTP, for example `python -m http.server 8000 --directory dashboard`.

The static app reads `data/dashboard.json`; it does not read the repository's Python modules directly. Keep the JSON schema versioned. Empty data is a supported state.
