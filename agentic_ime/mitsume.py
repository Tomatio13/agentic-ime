"""Persistent local Mitsume worker using Mozkey's version 2 pipe protocol."""

import asyncio
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".build"
BINARY = ROOT / "mozkey_mitsume_worker"


class Worker:
    def __init__(self):
        self.proc = None
        self.lock = asyncio.Lock()
        self.seq = 0
        self.running = None

    async def close(self):
        p, self.proc = self.proc, None
        if p:
            if p.returncode is None:
                try:
                    p.kill()
                except ProcessLookupError:
                    pass
            await p.wait()

    async def rank(self, model, context, rows):
        # Finish an in-flight pipe exchange even if the client disconnects.
        # Never queue stale keystrokes behind it.
        if self.running and not self.running.done():
            return None
        self.running = asyncio.create_task(self._rank(model, context, rows))
        return await asyncio.shield(self.running)

    async def _rank(self, model, context, rows):
        try:
            await asyncio.wait_for(self.start(model), 5)
            return await asyncio.wait_for(self.pick(model, context, rows), 0.1)
        except (OSError, TimeoutError, ValueError, KeyError, TypeError, AttributeError):
            await self.close()
            return None

    async def start(self, model):
        if model not in ("nano", "medium"):
            raise ValueError("Unknown model")
        if self.proc and self.proc.returncode is None and self.model == model:
            return
        await self.close()
        self.model = model
        self.proc = await asyncio.create_subprocess_exec(
            str(BINARY),
            str(ROOT / model),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={},
            limit=8192,
        )
        ready = json.loads(await self.proc.stdout.readline())
        if (
            ready.get("event") != "ready"
            or ready.get("version") != 2
            or ready.get("model") != "mitsume-v1-" + model
        ):
            raise ValueError("Worker initialization failed")

    async def pick(self, model, context, rows):
        if (
            not 2 <= len(rows) <= 10
            or len(set(rows)) != len(rows)
            or any(not v or len(v) > 64 or not v.isprintable() for v in rows)
        ):
            raise ValueError("Invalid candidates")
        async with self.lock:
            try:
                await self.start(model)
                self.seq = self.seq % 4294967295 + 1
                ticket = dict(version=2, id=self.seq)
                for payload in (
                    dict(context=context[-24:], surfaces=rows),
                    dict(reverse=True),
                ):
                    self.proc.stdin.write(
                        json.dumps(ticket | payload, ensure_ascii=False).encode()
                        + b"\n"
                    )
                    await self.proc.stdin.drain()
                    reply = json.loads(await self.proc.stdout.readline())
                    if (
                        reply.get("id") != self.seq
                        or reply.get("version") != 2
                        or reply.get("surfaces") != rows
                    ):
                        raise ValueError("Mismatched response")
                    if not reply.get("more"):
                        scores = reply["scores"]
                        if len(scores) != len(rows) or not all(
                            math.isfinite(x) for x in scores
                        ):
                            raise ValueError("Invalid scores")
                        return max(range(len(rows)), key=scores.__getitem__)
                raise ValueError("Incomplete scores")
            except BaseException:
                await self.close()
                raise
