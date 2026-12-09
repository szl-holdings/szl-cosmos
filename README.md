# szl-cosmos (GitHub backing mirror)

Backing mirror for the deployed HF Space SZLHOLDINGS/szl-cosmos (Docker SDK, free-tier cpu-basic). The Space repo is the source-of-record; this mirror is a restored copy, not authoritative.

> **Honest repair note (2026-12-09).** The original mirror README and every mirrored application blob were lost to a serialization error during the 2026-12-08 LAP148 estate-wire lap: all mirrored files were written as 15-byte placeholder strings while WIRE_MANIFEST.json recorded them as legitimate mirrors. Nothing on the restore branch is fabricated: every application file is restored verbatim from the Space repository (byte sizes verified in the rewritten WIRE_MANIFEST.json), and this README is an honest replacement note, not a reconstruction of lost text.

## What runs where
- Deployed app: the Space above, serving the Gradio v3 Cosmos estate showcase (nebula backdrop, live fail-closed verdicts from szl-frontier-receipts-holo, champion-retention gauntlet, x402 gateway probe tab).
- This mirror: CI = unittest (tests/), py_compile app.py, docker build . - all must pass before merge to main.

## Boot fix included
The v3 app imports gradio, but the deployed image pinned only gunicorn with --require-hashes, and a self-launching Gradio app cannot be imported as a gunicorn WSGI callable. This restore pins a 53-wheel hashed gradio closure in requirements.txt (gunicorn pin kept) and serves the app with CMD python app.py.
