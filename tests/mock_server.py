"""Local mock of the SupportXMR API for manual/visual testing of the GUI.

Run it, then point the app at it::

    python3 tests/mock_server.py 8765 &
    SUPPORTXMR_BASE_URL=http://127.0.0.1:8765 python3 monitor.py

The mock alternates its worker set on each ``allWorkers`` request so you can
watch workers appear, disappear and come back, plus active/idle states.
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

# Two scenarios; the server alternates between them on each allWorkers poll.
SCENARIOS = [
    {
        "rig-alpha": {
            "identifer": "rig-alpha",
            "hash": 5200,
            "totalHash": 418001400,
            "lts": 0,
        },
        "rig-bravo": {
            "identifer": "rig-bravo",
            "hash": 17300,
            "totalHash": 754282050,
            "lts": 0,
        },
        "rig-charlie": {
            "identifer": "rig-charlie",
            "hash": 0,
            "totalHash": 205196505,
            "lts": 0,
        },
        "rig-delta": {
            "identifer": "rig-delta",
            "hash": 8100,
            "totalHash": 466782990,
            "lts": 0,
        },
    },
    {
        "rig-alpha": {
            "identifer": "rig-alpha",
            "hash": 6100,
            "totalHash": 419500000,
            "lts": 0,
        },
        "rig-bravo": {
            "identifer": "rig-bravo",
            "hash": 16800,
            "totalHash": 758000000,
            "lts": 0,
        },
        # rig-charlie and rig-delta disappear here
        "rig-echo": {
            "identifer": "rig-echo",
            "hash": 9400,
            "totalHash": 12000000,
            "lts": 0,
        },
    },
]


class Handler(BaseHTTPRequestHandler):
    poll = 0

    def log_message(self, *args):  # silence default logging
        pass

    def _send(self, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        import time

        now = int(time.time())
        if self.path.endswith("/stats/allWorkers"):
            scenario = SCENARIOS[Handler.poll % len(SCENARIOS)]
            Handler.poll += 1
            data = {
                "global": {"identifer": "global", "hash": 0, "totalHash": 0, "lts": now}
            }
            total = 0
            for name, w in scenario.items():
                entry = dict(w)
                entry["lts"] = now if entry["hash"] > 0 else now - 1200
                data[name] = entry
                total += entry["hash"]
            data["global"]["hash"] = total
            self._send(data)
        elif self.path.endswith("/stats"):
            scenario = SCENARIOS[Handler.poll % len(SCENARIOS)]
            total = sum(w["hash"] for w in scenario.values())
            self._send(
                {
                    "hash": total,
                    "totalHashes": 21402252242,
                    "validShares": 80697,
                    "amtDue": 16016978438,
                    "amtPaid": 0,
                }
            )
        else:
            self.send_response(404)
            self.end_headers()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = HTTPServer(("127.0.0.1", port), Handler)
    print(f"Mock SupportXMR API on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
