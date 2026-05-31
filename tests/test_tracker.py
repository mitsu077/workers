import os
import tempfile
import unittest
from supportxmr_monitor.api import PoolSnapshot, WorkerSample
from supportxmr_monitor.tracker import (
    STATUS_ACTIVE,
    STATUS_GONE,
    STATUS_IDLE,
    STATUS_NEW,
    WorkerTracker,
)


def snapshot(workers, pool_hashrate=0.0):
    return PoolSnapshot(
        workers=workers,
        pool_hashrate=pool_hashrate,
        total_hashes=0,
        valid_shares=0,
        amount_due=0,
        amount_paid=0,
    )


def worker(name, hashrate=1000.0, last_share_ts=10_000, total=5000):
    return WorkerSample(
        name=name, hashrate=hashrate, total_hashes=total, last_share_ts=last_share_ts
    )


class TestTracker(unittest.TestCase):
    def test_new_then_active(self):
        tr = WorkerTracker(idle_after=300)
        events = tr.update(snapshot([worker("a", last_share_ts=1000)]), now=1100)
        self.assertEqual(tr.workers["a"].status, STATUS_NEW)
        self.assertEqual([e.kind for e in events], ["appeared"])
        tr.update(snapshot([worker("a", last_share_ts=1200)]), now=1300)
        self.assertEqual(tr.workers["a"].status, STATUS_ACTIVE)

    def test_disappear_and_return(self):
        tr = WorkerTracker(idle_after=300)
        tr.update(
            snapshot(
                [worker("a", last_share_ts=1000), worker("b", last_share_ts=1000)]
            ),
            now=1100,
        )
        tr.update(snapshot([worker("a", last_share_ts=1000)]), now=1200)  # b gone
        events = tr.update(snapshot([worker("a", last_share_ts=1000)]), now=1300)
        # b already gone -> no duplicate disappear event
        self.assertEqual(tr.workers["b"].status, STATUS_GONE)
        self.assertFalse(tr.workers["b"].present)
        self.assertEqual(tr.workers["b"].hashrate, 0.0)
        self.assertEqual(events, [])
        # b returns
        ret = tr.update(
            snapshot(
                [worker("a", last_share_ts=1000), worker("b", last_share_ts=1290)]
            ),
            now=1300,
        )
        self.assertEqual(tr.workers["b"].status, STATUS_ACTIVE)
        self.assertTrue(tr.workers["b"].present)
        self.assertEqual([e.kind for e in ret], ["returned"])

    def test_disappear_emits_one_event(self):
        tr = WorkerTracker()
        tr.update(snapshot([worker("a"), worker("b")]), now=100)
        ev = tr.update(snapshot([worker("a")]), now=200)
        self.assertEqual([e.kind for e in ev], ["disappeared"])
        self.assertEqual(ev[0].worker, "b")

    def test_idle_when_zero_or_stale(self):
        tr = WorkerTracker(idle_after=300)
        tr.update(snapshot([worker("z", hashrate=0.0, last_share_ts=1000)]), now=1100)
        tr.update(snapshot([worker("z", hashrate=0.0, last_share_ts=1000)]), now=1200)
        self.assertEqual(tr.workers["z"].status, STATUS_IDLE)
        # stale last share (older than idle_after) even with hashrate
        tr.update(snapshot([worker("z", hashrate=500.0, last_share_ts=1000)]), now=5000)
        self.assertEqual(tr.workers["z"].status, STATUS_IDLE)

    def test_totals_and_counts(self):
        tr = WorkerTracker(idle_after=300)
        tr.update(
            snapshot([worker("a", 1000, 9000), worker("b", 2000, 9000)]), now=9100
        )
        tr.update(
            snapshot([worker("a", 1000, 9200), worker("b", 2000, 9200)]), now=9300
        )
        self.assertEqual(tr.total_hashrate(), 3000.0)
        counts = tr.counts()
        self.assertEqual(counts["active"], 2)
        self.assertEqual(counts["present"], 2)
        self.assertEqual(counts["total"], 2)

    def test_total_hashrate_excludes_gone(self):
        tr = WorkerTracker()
        tr.update(snapshot([worker("a", 1000), worker("b", 2000)]), now=100)
        tr.update(snapshot([worker("a", 1000)]), now=200)  # b gone
        self.assertEqual(tr.total_hashrate(), 1000.0)

    def test_persistence_roundtrip(self):
        tr = WorkerTracker(idle_after=120)
        tr.update(
            snapshot([worker("a", 1000, 9000), worker("b", 2000, 9000)]), now=9100
        )
        tr.update(snapshot([worker("a", 1000, 9000)]), now=9200)  # b gone -> event
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            tr.save(path)
            self.assertTrue(os.path.exists(path))
            restored = WorkerTracker()
            self.assertTrue(restored.load(path))
            self.assertEqual(set(restored.workers), {"a", "b"})
            self.assertEqual(restored.workers["b"].status, STATUS_GONE)
            self.assertEqual(restored.idle_after, 120)
            self.assertTrue(any(e.kind == "disappeared" for e in restored.events))

    def test_load_missing_file(self):
        tr = WorkerTracker()
        self.assertFalse(tr.load("/nonexistent/path/state.json"))


if __name__ == "__main__":
    unittest.main()
