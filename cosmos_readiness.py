"""Fail-closed public Cosmos readiness probe.

This Space can observe the public gateway only. It cannot mint payment
authorization or create a GPU lease, so the probe never reports READY without
a current scheduler receipt and a separately observed GPU identifier.
"""
from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.request

COSMOS_MODEL_ID = "SZLHOLDINGS/cosmos3-nano-vlm-forge-run2"
# Keep aligned with szl-inference-gateway's CosmosProfile, never Hub HEAD.
COSMOS_MODEL_SHA = "63ca28e1c5a82a14a0213d650ae723039e435eab"
_GPU_UUID = re.compile(r"GPU-[A-Za-z0-9][A-Za-z0-9._:-]{0,123}")
COSMOS_ROUTE = "/v1/cosmos/generate"
DEFAULT_GATEWAY = "https://inference.a-11-oy.com"


MAX_LEASE_SECONDS = 300


def _valid_window(issued: object, expires: object, now: object) -> bool:
    """Match the gateway's half-open scheduler window without coercing JSON."""
    return (
        type(issued) is int and type(expires) is int
        and (type(now) is int or type(now) is float)
        and 0 < expires - issued <= MAX_LEASE_SECONDS
        and issued <= now < expires
    )


def _lease_current(receipt: object, observed_gpu_uuid: object) -> bool:
    """Only the private caller supplies the scheduler record and local device ID."""
    if type(receipt) is not dict or type(observed_gpu_uuid) is not str:
        return False
    lease_id = receipt.get("lease_id")
    return (
        _GPU_UUID.fullmatch(observed_gpu_uuid) is not None
        and receipt.get("gpu_uuid") == observed_gpu_uuid
        and receipt.get("owner") == "cosmos" and receipt.get("state") == "LEASED"
        and receipt.get("dedicated") is True and receipt.get("busy") is False
        and type(lease_id) is str and bool(lease_id.strip())
        and _valid_window(receipt.get("issued_at"), receipt.get("expires_at"), time.time())
    )


def _unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("ambiguous gateway response")
        data[key] = value
    return data


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("unexpected gateway redirect")


def _get_json(url: str, timeout: float) -> tuple[int, object]:
    request = urllib.request.Request(url, headers={"User-Agent": "szl-cosmos-readiness/1"})
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(65537)
        if len(payload) > 65536:
            raise ValueError("gateway response exceeds 64 KiB")
        return response.status, json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)


def probe_cosmos_gateway(
    gateway: str = DEFAULT_GATEWAY,
    *,
    timeout: float = 8.0,
    lease_receipt: dict[str, object] | None = None,
    observed_gpu_uuid: str | None = None,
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
    # The public guard verifies the catalogue. Its HTTP 200 is not an
    # observation of a running inference backend, even with a pinned row.
    health = health_body if isinstance(health_body, dict) else {}
    metadata_only = health.get("scope") == "model_metadata"
    healthy = (
        health_status == 200 and not metadata_only
        and ("ok" in health or "status" in health)
        and health.get("ok", True) is True
        and health.get("status", "ok") == "ok"
        and health.get("ready", True) is True
        and health.get("inference_verified", True) is True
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
    # Check expiry after both reads, even if the network was slow.
    lease_ok = _lease_current(lease_receipt, observed_gpu_uuid)
    if healthy and revision_ok and lease_ok:
        return "Cosmos profile READY — generation and payment authorization remain unverified"
    reasons = []
    if not healthy:
        if metadata_only:
            reasons.append("inference backend health (gateway reports model metadata only)")
        else:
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
