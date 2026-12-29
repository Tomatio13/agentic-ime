"""Aggregate local candidate outcomes. No strings from the editor enter these counters."""

import json
import threading
from pathlib import Path
from tempfile import NamedTemporaryFile

from agentic_ime.common import root

FILE = root / "local-adoption.json"
MODELS = {"nano": "Mitsume Nano", "medium": "Mitsume Medium", "lfm3": "LFM3"}


def read():
    try:
        data = json.loads(FILE.read_text())
    except FileNotFoundError:
        data = {}
    result = {}
    for model in MODELS:
        result[model] = {}
        for group in ("same", "changed"):
            row = data.get(model, {}).get(group, {})
            counts = {}
            for event in ("shown", "accepted", "mozc", "other"):
                value = row.get(event, 0)
                if type(value) is not int or value < 0:
                    raise ValueError
                counts[event] = value
            result[model][group] = counts
    return result


def summary(rows):
    def rate(row):
        n = row["shown"]
        a = row["accepted"]
        return f"{a}/{n}（{a / n:.0%}）" if n else "表示なし"

    same, changed = rows["same"], rows["changed"]
    total = {k: same[k] + changed[k] for k in same}
    pending = total["shown"] - total["accepted"] - total["mozc"] - total["other"]
    return (
        f"採用 / 表示　{rate(total)}",
        f"Mozc と一致　{rate(same)}\n先頭を変更　{rate(changed)}"
        f"\nMozc 先頭に戻した {changed['mozc']} · その他を確定 {total['other']} · 未確定・取消 {pending}",
    )


class Totals:
    def __init__(self):
        self.rows = read()
        self.writer = None
        self.version = self.saved = 0

    def record(self, model, changed, event):
        self.rows[model]["changed" if changed else "same"][event] += 1
        self.version += 1

    def flush(self):
        if self.version != self.saved and not (self.writer and self.writer.is_alive()):
            snapshot = {
                m: {k: r.copy() for k, r in groups.items()}
                for m, groups in self.rows.items()
            }
            self.writer = threading.Thread(
                target=self.write, args=(self.version, snapshot), daemon=True
            )
            self.writer.start()
        return True

    def write(self, version, snapshot):
        tmp = None
        try:
            FILE.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", dir=FILE.parent, delete=False) as f:
                tmp = Path(f.name)
                json.dump(snapshot, f, indent=2)
            tmp.replace(FILE)
            self.saved = version
        except OSError:
            if tmp:
                tmp.unlink(missing_ok=True)

    def finish(self):
        if self.writer:
            self.writer.join()
        if self.version != self.saved:
            self.write(self.version, self.rows)


totals = None
