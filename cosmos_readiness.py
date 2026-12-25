"""Fail-closed public Cosmos readiness probe.

This Space can observe the public gateway only. It cannot mint payment
authorization or create a GPU lease, so the probe never reports READY without
an explicit lease receipt.
"""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from typing import Mapping

COSMOS_MODEL_ID = "SZLHOLDINGS/cosmos3-nano-vlm-forge-run2"
# Keep aligned with szl-inference-gateway's CosmosProfile, never Hub HEAD.
COSMOS_MODEL_SHA = "63ca28e1c5a82a14a0213d650ae723039e435eab"
_GPU_UUID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
COSMOS_ROUTE = "/v1/cosmos/generate"
DEFAULT_GATEWAY = "https://inference.a-11-oy.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("unexpected gateway redirect")


def _get_json(url: str, timeout: float) -> tuple[int, object]:
    request = urllib.request.Request(url, headers={"User-Agent": "szl-cosmos-readiness/1"})
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(65537)
        if len(payload) > 65536:
            raise ValueError("gateway response exceeds 64 KiB")
        return response.status, json.loads(payload.decode("utf-8"))


def probe_cosmos_gateway(
    gateway: str = DEFAULT_GATEWAY,
    *,
    timeout: float = 8.0,
    lease_receipt: Mapping[str, object] | None = None,
) -> str:
    """Report profile evidence only. The public button has no trusted lease input."""
    if not isinstance(gateway, str) or gateway not in (DEFAULT_GATEWAY, DEFAULT_GATEWAY + "/"):
        return "Cosmos readiness HOLD — gateway must be canonical HTTPS"
    try:
        health_status, health_body = _get_json(gateway.rstrip("/") + "/health", timeout)
        model_status, model_body = _get_json(gateway.rstrip("/") + "/v1/models", timeout)
    except (
        OSError, ValueError, TypeError, urllib.error.URLError,
        http.client.HTTPException, RecursionError,
    ) as exc:
        return f"Cosmos readiness HOLD — gateway probe failed closed: {type(exc).__name__}"
    healthy = (
        health_status == 200 and isinstance(health_body, dict)
        and ("ok" in health_body or "status" in health_body)
        and health_body.get("ok", True) is True
        and health_body.get("status", "ok") == "ok"
    )
    models = model_body.get("data") if isinstance(model_body, dict) else None
    valid_list = (
        model_status == 200 and isinstance(models, list)
        and all(isinstance(item, dict) and isinstance(item.get("id"), str)
                and item["id"].strip() for item in models)
    )
    matching = [row for row in models if row["id"] == COSMOS_MODEL_ID] if valid_list else []
    listed = len(matching) == 1
    # Only the exact model row's explicit immutable revision is evidence.
    # A new Hub HEAD or an alias without runtime provenance cannot substitute.
    revision_ok = listed and matching[0].get("revision") == COSMOS_MODEL_SHA
    lease_ok = (
        isinstance(lease_receipt, Mapping)
        and lease_receipt.get("state") == "LEASED"
        and lease_receipt.get("owner") == "cosmos"
        and lease_receipt.get("dedicated") is True
        and lease_receipt.get("busy") is False
        and isinstance(lease_receipt.get("gpu_uuid"), str)
        and _GPU_UUID.fullmatch(lease_receipt["gpu_uuid"]) is not None
    )
    if healthy and revision_ok and lease_ok:
        return "Cosmos profile READY — generation and payment authorization remain unverified"
    reasons = []
    if not healthy:
        reasons.append("backend health")
    if not listed:
        reasons.append("unambiguous Cosmos model listing")
    elif not revision_ok:
        reasons.append("pinned Cosmos model revision")
    if not lease_ok:
        reasons.append("dedicated GPU lease receipt")
    return "Cosmos readiness HOLD — missing " + ", ".join(reasons)


def main() -> None:
    print(probe_cosmos_gateway())


if __name__ == "__main__":
    main()
