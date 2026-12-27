import unittest
import tempfile
import asyncio
from pathlib import Path
from unittest.mock import patch
import httpx
from agentic_ime.usage import (
    GO_URL,
    Monthly,
    measure,
    meters,
    lines,
    WINDOWS,
    USAGE_URL,
)
from agentic_ime import service


class Billing(unittest.TestCase):
    def test_cost(self):
        usage = dict(
            prompt_tokens=200,
            completion_tokens=127,
            opencode={"list_cost": 0.0001},
            cost=0,
        )
        d = measure(usage, GO_URL, "claude-haiku-5-5")
        self.assertEqual(d["tokens"], 327)
        self.assertEqual(d["usd"], 0.0001)
        self.assertEqual(d["billed"], 1)
        self.assertEqual(d["charge"], 0)
        self.assertNotIn("usd", measure(usage, "https://example.org", "other"))
        del usage["opencode"]
        self.assertAlmostEqual(
            measure(usage, GO_URL, "claude-haiku-5-5")["usd"], 0.0000835
        )
        self.assertNotIn("usd", measure(usage, GO_URL, "other"))

    def test_storage(self):
        with tempfile.TemporaryDirectory(dir=".build") as tmp:
            path = Path(tmp) / "usage.json"
            m = Monthly(path)
            m.add(measure({"total_tokens": 123}, GO_URL, "unknown"))
            self.assertEqual(Monthly(path).snapshot(), m.snapshot())
            self.assertIn("未取得", lines(m.snapshot())[2])
            path.write_text('{"month":"2001-01","totals":{"tokens":123}}')
            self.assertFalse(Monthly(path).snapshot()["totals"])

    def test_quota(self):
        data = {
            "usage": {
                k: dict(percent=33, resetsAt="2026-12-21T00:00:00Z") for k in WINDOWS
            }
        }

        def mock(req):
            self.assertEqual(str(req.url), USAGE_URL)
            self.assertEqual(req.method, "GET")
            return httpx.Response(200, json=data)

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as c:
                with (
                    patch.object(
                        service, "settings", return_value={"base_url": GO_URL}
                    ),
                    patch.object(service, "api_token", return_value="dummy"),
                ):
                    result = await service.predict(c, dict(quota=True))
                    self.assertEqual(result["meters"]["monthly"]["percent"], 33)

        asyncio.run(run())
        data["usage"]["weekly"]["percent"] = 101
        with self.assertRaises(ValueError):
            meters(data)
