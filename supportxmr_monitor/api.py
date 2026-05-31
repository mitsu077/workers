"""HTTP client and parsing for the SupportXMR pool API.

The pool exposes a public JSON API. The two endpoints used here are:

* ``/api/miner/{address}/stats``            -> aggregated miner statistics
* ``/api/miner/{address}/stats/allWorkers`` -> per-worker statistics

No third-party dependencies are required; only the Python standard library is
used so the program runs anywhere a CPython interpreter with Tkinter exists.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List

# The base URL can be overridden (e.g. to point at a local mock during testing)
# via the SUPPORTXMR_BASE_URL environment variable.
DEFAULT_BASE_URL = os.environ.get("SUPPORTXMR_BASE_URL", "https://www.supportxmr.com")
USER_AGENT = "supportxmr-monitor/1.0 (+https://github.com/mitsu077/workers)"

# The pool returns a synthetic "global" worker that is the aggregate of every
# real worker. It must never be displayed as a real worker in the table.
AGGREGATE_KEYS = {"global"}


class ApiError(Exception):
    """Raised when the pool API cannot be reached or returns invalid data."""


@dataclass
class WorkerSample:
    """A single point-in-time reading for one worker from the pool."""

    name: str
    hashrate: float  # current hashrate in H/s
    total_hashes: int
    last_share_ts: int  # unix seconds of the worker's last seen share

    @classmethod
    def from_api(cls, key: str, payload: dict) -> "WorkerSample":
        # The API uses the (misspelled) field "identifer"; fall back to the key.
        name = str(payload.get("identifer") or payload.get("identifier") or key)
        return cls(
            name=name,
            hashrate=_to_float(payload.get("hash")),
            total_hashes=int(_to_float(payload.get("totalHash"))),
            last_share_ts=int(_to_float(payload.get("lts"))),
        )


@dataclass
class PoolSnapshot:
    """Everything we fetched in a single poll cycle."""

    workers: List[WorkerSample]
    pool_hashrate: float  # aggregated hashrate reported by the pool (H/s)
    total_hashes: int
    valid_shares: int
    amount_due: int  # atomic units (piconero)
    amount_paid: int


def _to_float(value) -> float:
    """Coerce API values (ints, floats, strings or None) to float."""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _http_get_json(url: str, timeout: float) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:  # pragma: no cover - network dependent
        raise ApiError(f"HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:  # pragma: no cover - network dependent
        raise ApiError(f"Network error for {url}: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:  # pragma: no cover - network dependent
        raise ApiError(f"Connection problem for {url}: {exc}") from exc

    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(f"Invalid JSON from {url}") from exc


def parse_all_workers(data: dict) -> List[WorkerSample]:
    """Parse the ``/stats/allWorkers`` payload, skipping the ``global`` entry."""
    if not isinstance(data, dict):
        raise ApiError("Unexpected allWorkers payload (expected an object)")
    workers: List[WorkerSample] = []
    for key, payload in data.items():
        if key in AGGREGATE_KEYS or not isinstance(payload, dict):
            continue
        workers.append(WorkerSample.from_api(key, payload))
    return workers


def parse_stats(data: dict) -> Dict[str, float]:
    """Parse the aggregated ``/stats`` payload."""
    if not isinstance(data, dict):
        raise ApiError("Unexpected stats payload (expected an object)")
    return {
        "pool_hashrate": _to_float(data.get("hash")),
        "total_hashes": int(_to_float(data.get("totalHashes"))),
        "valid_shares": int(_to_float(data.get("validShares"))),
        "amount_due": int(_to_float(data.get("amtDue"))),
        "amount_paid": int(_to_float(data.get("amtPaid"))),
    }


class SupportXmrClient:
    """Thin client around the public SupportXMR miner API."""

    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout: float = 20.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _miner_url(self, address: str, suffix: str) -> str:
        address = address.strip()
        return f"{self.base_url}/api/miner/{address}{suffix}"

    def fetch_snapshot(self, address: str) -> PoolSnapshot:
        """Fetch aggregated stats and per-worker stats for ``address``."""
        address = address.strip()
        if not address:
            raise ApiError("Wallet address is empty")

        stats = parse_stats(self._http_get_json(self._miner_url(address, "/stats")))
        workers = parse_all_workers(
            self._http_get_json(self._miner_url(address, "/stats/allWorkers"))
        )
        return PoolSnapshot(
            workers=workers,
            pool_hashrate=stats["pool_hashrate"],
            total_hashes=stats["total_hashes"],
            valid_shares=stats["valid_shares"],
            amount_due=stats["amount_due"],
            amount_paid=stats["amount_paid"],
        )

    def _http_get_json(self, url: str) -> object:
        return _http_get_json(url, self.timeout)
