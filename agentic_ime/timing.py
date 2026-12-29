"""Simulate speculative conversion from aggregate counts, never input text."""

import json
import threading
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from agentic_ime.common import root

DELAYS = (100, 200, 300, 500)


def now_ms():
    return time.monotonic_ns() // 1_000_000


class Totals:
    def __init__(self):
        self.rows = {
            d: dict(starts=0, used=0, ready=0, saved_ms=0, pauses=0) for d in DELAYS
        }
        self.samples = self.gap = self.wait = self.intervals = 0
        self.writer = None
        self.saved = None

    def finish(self, gap, used=False, continued=False):
        self.intervals += 1
        for delay, row in self.rows.items():
            if gap >= delay:
                row["starts"] += 1
                row["used"] += int(used)
                row["pauses"] += int(continued)

    def success(self, gap, wait):
        self.samples += 1
        self.gap += gap
        self.wait += wait
        for delay, row in self.rows.items():
            lead = max(0, gap - delay)
            row["saved_ms"] += min(wait, lead)
            if gap >= delay and lead >= wait:
                row["ready"] += 1

    def snapshot(self):
        return dict(
            samples=self.samples,
            gap_ms=self.gap,
            wait_ms=self.wait,
            delays={d: r.copy() for d, r in self.rows.items()},
        )

    def flush(self):
        version = self.intervals, self.samples
        if (
            self.intervals
            and self.saved != version
            and not (self.writer and self.writer.is_alive())
        ):
            self.writer = threading.Thread(
                target=self.write, args=(version, self.snapshot()), daemon=True
            )
            self.writer.start()
        return True

    def write(self, version, data):
        tmp = None
        try:
            for row in data["delays"].values():
                row["unused"] = row["starts"] - row["used"]
                if data["samples"]:
                    row["mean_wait_ms"] = round(
                        (data["wait_ms"] - row["saved_ms"]) / data["samples"], 1
                    )
                    row["ready_pct"] = round(100 * row["ready"] / data["samples"], 1)
            root.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", dir=root, delete=False) as f:
                tmp = Path(f.name)
                json.dump(data, f, indent=2)
            tmp.replace(root / "timing.json")
            self.saved = version
        except OSError:
            if tmp:
                tmp.unlink(missing_ok=True)


totals = Totals()


class Timing:
    def __init__(self):
        self.start = None

    def change(self, eligible, converted=False):
        now = now_ms()
        gap = None
        if self.start is not None:
            gap = now - self.start
            totals.finish(gap, converted, eligible)
        self.start = now if eligible else None
        return gap
