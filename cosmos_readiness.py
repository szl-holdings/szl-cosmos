"""Fail-closed public Cosmos readiness probe.

This Space can observe the public gateway only. It cannot mint payment
authorization or create a GPU lease, so the probe never reports READY without
an explicit lease receipt.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Mapping

COSMOS_MODEL_ID = "SZLHOLDINGS/cosmos3-nano-vlm-forge-run2"
COSMOS_ROUTE = "/v1/cosmos/generate"
DEFAULT_GATEWAY = "https://inference.a-11-oy.com"


def _get_json(url: str, timeout: float) -> tuple[int, object]:
    request = urllib.request.Request(url, headers={"User-Agent": "szl-cosmos-readiness/1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read(65537).decode("utf-8"))


def probe_cosmos_gateway(
    gateway: str = DEFAULT_GATEWAY,
    *,
    timeout: float = 8.0,
    lease_receipt: Mapping[str, object] | None = None,
) -> str:
    """Return a human-readable HOLD or READY observation."""
    if not isinstance(gateway, str) or not gateway.startswith("https://"):
        return "Cosmos readiness HOLD — gateway must be canonical HTTPS"
    try:
        health_status, health_body = _get_json(gateway.rstrip("/") + "/health", timeout)
        model_status, model_body = _get_json(gateway.rstrip("/") + "/v1/models", timeout)
    except (OSError, ValueError, TypeError, urllib.error.URLError) as exc:
        return f"Cosmos readiness HOLD — gateway probe failed closed: {type(exc).__name__}"
    healthy = health_status == 200 and isinstance(health_body, dict) and (
        health_body.get("status") == "ok" or health_body.get("ok") is True
    )
    models = model_body.get("data", []) if isinstance(model_body, dict) else []
    if not isinstance(models, list):
        models = []
    model_ids = {
        item.get("id") for item in models if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    lease_ok = (
        isinstance(lease_receipt, Mapping)
        and lease_receipt.get("state") == "LEASED"
        and lease_receipt.get("owner") == "cosmos"
        and bool(lease_receipt.get("gpu_uuid"))
    )
    if healthy and model_status == 200 and COSMOS_MODEL_ID in model_ids and lease_ok:
        return f"Cosmos readiness READY — {COSMOS_MODEL_ID} served with a dedicated lease"
    reasons = []
    if not healthy:
        reasons.append("backend health")
    if model_status != 200 or COSMOS_MODEL_ID not in model_ids:
        reasons.append("Cosmos model listing")
    if not lease_ok:
        reasons.append("dedicated GPU lease receipt")
    return "Cosmos readiness HOLD — missing " + ", ".join(reasons)


def main() -> None:
    print(probe_cosmos_gateway())


if __name__ == "__main__":
    main()
