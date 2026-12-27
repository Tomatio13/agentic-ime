"""Aggregate counters only. No prompts, credentials or completions."""

import math
from collections import Counter
from datetime import datetime
from pathlib import Path
import json

from agentic_ime.common import GO_URL, root

WINDOWS = {"rolling": "5時間", "weekly": "週間", "monthly": "月間"}
USAGE_URL = "https://opencode.ai/inference/go/v1/usage"


def amount(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def measure(usage, url, model):
    result = Counter(responses=1)
    if not isinstance(usage, dict):
        return result
    inp = usage.get("prompt_tokens", usage.get("input_tokens"))
    out = usage.get("completion_tokens", usage.get("output_tokens"))
    split = all(type(n) is int and n >= 0 for n in (inp, out))
    total = usage.get("total_tokens")
    if split:
        result.update(input_tokens=inp, output_tokens=out, split=1)
        if total is None:
            total = inp + out
    if type(total) is int and total >= 0:
        result.update(tokens=total, measured=1)
    if url != GO_URL:
        return result
    meta = usage.get("opencode")
    if not isinstance(meta, dict):
        meta = {}
    price = meta.get("list_cost")
    if not amount(price) and split and model == "claude-haiku-5-5" and inp <= 100000:
        price = (inp * 0.1 + out * 0.5) / 1000000
        result["estimated"] = 1
    if amount(price):
        result.update(usd=price, priced=1)
    cost = usage.get("cost")
    if amount(cost) and not meta.get("estimated"):
        result.update(charge=cost, billed=1)
    return result


class Monthly:
    def __init__(self, path=root / "monthly-usage.json"):
        self.path = Path(path)
        self.month = ""
        self.totals = Counter()
        self.saved = True

    def snapshot(self):
        month = datetime.now().strftime("%Y-%m")
        if self.month != month:
            self.month = month
            self.totals.clear()
            try:
                data = json.loads(self.path.read_text())
                if data["month"] == month:
                    self.totals.update(
                        {k: v for k, v in data["totals"].items() if amount(v)}
                    )
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
        return dict(month=month, totals=dict(self.totals), saved=self.saved)

    def add(self, delta):
        self.snapshot()
        self.totals.update(delta)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(month=self.month, totals=self.totals)))
            tmp.replace(self.path)
            self.saved = True
        except OSError:
            self.saved = False


def meters(data):
    result = {}
    for key in WINDOWS:
        entry = data["usage"][key]
        n = entry["percent"]
        if not amount(n) or n > 100:
            raise ValueError
        reset = datetime.fromisoformat(entry["resetsAt"]).astimezone()
        result[key] = dict(percent=n, reset=reset.strftime("%m/%d %H:%M"))
    return result


def lines(snapshot):
    t = Counter(snapshot["totals"])
    n = t["responses"]
    tokens = (
        f"{snapshot['month']}  ·  {t['tokens']:,} トークン"
        if t["measured"]
        else "トークン数 未取得"
    )
    details = (
        f"入力 {t['input_tokens']:,}  ·  出力 {t['output_tokens']:,}"
        if t["split"]
        else "内訳なし"
    )
    details += f"  ·  応答 {n:,} 回"
    if n > t["split"]:
        details += f"（内訳取得 {t['split']} 回）"
    if not snapshot["saved"]:
        details += " · 保存失敗"
    price = (
        f"約 ¥{t['usd'] * 150:,.3f}  /  ${t['usd']:.6f}" if t["priced"] else "未取得"
    )
    charge = f"${t['charge']:.6f}" if t["billed"] else "未取得"
    note = f"残高課金 {charge}  ·  1ドル＝150円換算"
    if t["estimated"]:
        note += " · 単価による推定を含む"
    if n > min(t["priced"], t["billed"]):
        note += f" · 定価 {t['priced']}件 / 課金額 {t['billed']}件取得"
    return tokens, details, "定価相当  " + price, note
