---
title: SZL Cosmos
emoji: "🌌"
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Public revision atlas for SZL Holdings
---

# SZL Cosmos - Public evidence atlas

An interactive, responsive three-dimensional projection of anonymous public Hub model, dataset and Space metadata. Coordinates are illustrative; colors indicate repository type. Repository counts are not counts of trained or production-qualified models.

The Python backend fetches public metadata with no credential, validates explicit visibility and immutable revision, follows bounded pagination, and serves a maximum 30-second timestamped cache. Browser views expire after at most 30 seconds. Upstream failures clear expired data, return HTTP 503 and trigger a cooldown. No frozen mixed-visibility asset list, external JavaScript CDN, live-receipt assertion or revenue claim is included.

Run offline checks with `python -m unittest discover -s tests -v`. Docker uses a digest-pinned base and hash-pinned Gunicorn. Source changes and runtime deployment are distinct stages.
