"""Run synthetic pairs on local Mitsume or llama.cpp."""

import argparse
import asyncio
import math
import statistics
import time
import httpx
from agentic_ime.local_rank import pick
from agentic_ime.mitsume import Worker
from tools.benchmark import cases, preview


async def run(port, model):
    worker = Worker()
    times = []
    hits = base = 0
    timely = {d: 0 for d in (35, 100, 120, 300, 500)}
    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
        for line in cases.splitlines():
            word, target, *contexts = line.split()
            rows = preview([dict(key_code=ord(c)) for c in word])
            for ctx in contexts:
                start = time.perf_counter()
                index = (
                    await worker.pick(model, ctx, rows)
                    if model
                    else await pick(client, port, ctx, rows)
                )
                result = rows[index]
                ms = (time.perf_counter() - start) * 1000
                times.append(ms)
                hits += result == target
                base += rows[0] == target
                for d in timely:
                    timely[d] += (result if ms <= d else rows[0]) == target
    await worker.close()
    print(
        model or "llama.cpp",
        "first ms",
        round(times[0], 2),
        "within 100ms",
        sum(t <= 100 for t in times),
        "n",
        len(times),
        "Mozc",
        base,
        "local",
        hits,
        "deadline top1",
        timely,
        "median ms",
        round(statistics.median(times), 2),
        "p95 ms",
        round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 2),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18843)
    parser.add_argument("--mitsume", choices=["nano", "medium"])
    args = parser.parse_args()
    asyncio.run(run(args.port, args.mitsume))
