import unittest
from supportxmr_monitor.api import (
    ApiError,
    WorkerSample,
    parse_all_workers,
    parse_stats,
)

ALL_WORKERS = {
    "global": {
        "lts": 1780248089,
        "identifer": "global",
        "hash": 359470,
        "totalHash": 21404891987,
    },
    "153": {
        "lts": 1780247955,
        "identifer": "153",
        "hash": 5992,
        "totalHash": 367203540,
    },
    "rig-a": {
        "lts": 1780248029,
        "identifer": "rig-a",
        "hash": "6225",
        "totalHash": "418001400",
    },
    "rig-b": {
        "lts": 1780248046,
        "identifer": "rig-b",
        "hash": 0,
        "totalHash": 443750940,
    },
    "broken": "not-a-dict",
}
STATS = {
    "hash": 359470,
    "totalHashes": 21402252242,
    "validShares": 80697,
    "amtDue": 16016978438,
    "amtPaid": 0,
}


class TestParsing(unittest.TestCase):
    def test_skips_global_and_invalid(self):
        workers = parse_all_workers(ALL_WORKERS)
        names = sorted(w.name for w in workers)
        self.assertEqual(names, ["153", "rig-a", "rig-b"])

    def test_coerces_string_numbers(self):
        workers = {w.name: w for w in parse_all_workers(ALL_WORKERS)}
        self.assertEqual(workers["rig-a"].hashrate, 6225.0)
        self.assertEqual(workers["rig-a"].total_hashes, 418001400)
        self.assertEqual(workers["rig-b"].hashrate, 0.0)

    def test_parse_stats(self):
        stats = parse_stats(STATS)
        self.assertEqual(stats["pool_hashrate"], 359470.0)
        self.assertEqual(stats["valid_shares"], 80697)
        self.assertEqual(stats["amount_due"], 16016978438)

    def test_bad_payloads_raise(self):
        with self.assertRaises(ApiError):
            parse_all_workers(["not", "a", "dict"])
        with self.assertRaises(ApiError):
            parse_stats("nope")

    def test_worker_sample_from_api_falls_back_to_key(self):
        sample = WorkerSample.from_api(
            "only-key", {"hash": 10, "totalHash": 20, "lts": 5}
        )
        self.assertEqual(sample.name, "only-key")


if __name__ == "__main__":
    unittest.main()
