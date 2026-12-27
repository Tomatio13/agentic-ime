import os
import tempfile
import unittest
import json
import asyncio
from pathlib import Path

tmp = tempfile.TemporaryDirectory(dir=".build")
os.environ.update(
    HOME=str(Path(tmp.name).resolve()),
    XDG_CONFIG_HOME=str(Path(tmp.name).resolve() / ".config"),
    XDG_RUNTIME_DIR=str(Path(tmp.name).resolve()),
)
(Path(os.environ["XDG_CONFIG_HOME"]) / "mozc").mkdir(parents=True, exist_ok=True)
from agentic_ime import skills
from agentic_ime import engine as e
from agentic_ime import service as s
from agentic_ime.common import valid, detection
from unittest.mock import patch


class Test(unittest.TestCase):
    def test_shift_space(self):
        e.B.init()
        from gi.repository import Gio

        a = e.Engine(
            connection=Gio.bus_get_sync(Gio.BusType.SESSION), object_path="/toggle"
        )
        a.do_focus_in_id("/x", "test")
        with patch.object(a, "commit_text") as commit:
            a.process(ord("a"), 0)
            self.assertEqual(a.pre, "あ")
            self.assertTrue(a.process(32, 5))
            self.assertIsNotNone(a.menu)
            self.assertTrue(a.process(32, 1))
            self.assertEqual(commit.call_args.args[0].get_text(), "あ")
            self.assertIsNone(a.menu)
            a.do_reset()
            self.assertFalse(a.process(ord("a"), 0))
            self.assertFalse(a.process(32, 0))
            self.assertFalse(a.process(32, 5))
            self.assertFalse(
                a.do_process_key_event(32, 0, 1 | e.B.ModifierType.RELEASE_MASK)
            )
            self.assertTrue(a.direct)
            self.assertTrue(a.process(32, 1 | e.B.ModifierType.MOD2_MASK))
            self.assertFalse(a.direct)
            commit.assert_called_once()
            a.process(ord("a"), 0)
            self.assertEqual(a.pre, "あ")
            a.process(32, 0)
            a.process(32, 1)
            self.assertFalse(a.direct)
            self.assertEqual(a.pos, len(a.rows) - 1)
            a.do_reset()

        a.session.call(s.I.SHUTDOWN)
        if hasattr(a.session, "process"):
            a.session.process.wait(timeout=3)

    def test_engine(self):
        e.B.init()
        from gi.repository import Gio

        conn = Gio.bus_get_sync(Gio.BusType.SESSION)
        a = e.Engine(connection=conn, object_path="/test")
        a.do_focus_in_id("/x", "test")
        a.cfg["clients"] = ""
        with patch.object(e, "settings", return_value=a.cfg), patch.object(e, "send"):
            a.do_set_content_type(8, 0)
            a.process(97, 12)
            self.assertFalse(a.active)
            self.assertEqual(detection()[0], "")
            self.assertIn("対象外", detection()[1])
            a.do_set_content_type(0, 0)
            a.do_focus_out_id()
            a.do_focus_in_id("/next", "test")
            # No set-content-type signal on a second ordinary input.
            self.assertTrue(a.do_process_key_event(97, 0, 12))
            self.assertFalse(a.active)
            self.assertEqual(detection(), ("test", "検出 · test"))
            a.do_set_content_type(0, e.B.InputHints.PRIVATE)
            a.process(97, 12)
            self.assertEqual(detection()[0], "")
            a.do_set_content_type(0, 0)
            a.cfg["clients"] = "other, test"
            a.process(97, 12)
            self.assertTrue(a.active)
            for c in "kaku":
                self.assertTrue(a.process(ord(c), 0))
            self.assertEqual(a.pre, "かく")
            self.assertFalse(a.timer)
            a.process(32, 0)
            self.assertEqual(a.pre, a.rows[0].value)
            chosen = a.pre
            a.process(e.B.KEY_Return, 0)
            self.assertEqual(a.context, chosen)
            a.tail = "予定です"
            a.process(e.B.KEY_Tab, 0)
            self.assertEqual(a.context, chosen + "予定です")
            a.cfg["delay"] = 1
            a.schedule("completion")
            loop = e.GLib.MainLoop()
            e.GLib.timeout_add(30, loop.quit)
            loop.run()
            callback = e.send.call_args.args[1]
            a.do_focus_out_id()
            callback({"value": "破棄", "ms": 100})
            self.assertFalse(a.tail)
            self.assertFalse(a.active)
            self.assertFalse(a.context)
        a.session.call(s.I.SHUTDOWN)
        if hasattr(a.session, "process"):
            a.session.process.wait(timeout=3)

    def test_anonymous(self):
        e.B.init()
        from gi.repository import Gio

        a = e.Engine(
            connection=Gio.bus_get_sync(Gio.BusType.SESSION), object_path="/anonymous"
        )
        with patch.object(e, "send") as send:
            a.do_focus_in()
            a.process(97, 12)
            self.assertIn("単発", detection()[1])
            send.assert_not_called()
            for c in "kaku":
                a.process(ord(c), 0)
            a.context = "過去の文章"
            a.process(32, 5)
            self.assertEqual(a.menu, 0)
            send.assert_not_called()
            a.process(e.B.KEY_Down, 0)
            a.process(e.B.KEY_Return, 0)
            q, receive = send.call_args.args
            self.assertEqual(q, dict(task="generate", mode="polite", input="かく"))
            receive(dict(value="書きます。"))
            self.assertEqual(a.preview_text, "書きます。")
            a.process(e.B.KEY_Escape, 0)
            self.assertEqual(a.pre, "かく")
            a.process(32, 4)
            q, receive = send.call_args.args
            self.assertEqual(q["mode"], "smart")
            a.process(e.B.KEY_Escape, 0)
            receive(dict(value="古い結果"))
            self.assertFalse(a.preview_text)
            a.process(32, 5)
            a.process(ord("3"), 0)
            q, receive = send.call_args.args
            self.assertEqual(q["mode"], "english")
            receive(dict(value="Write"))
            with patch.object(a, "commit_text") as commit:
                a.process(e.B.KEY_Tab, 0)
                commit.assert_called_once()
                self.assertEqual(commit.call_args.args[0].get_text(), "Write")
            self.assertFalse(a.pre)
            self.assertFalse(a.timer)
            for c in "kaku":
                a.process(ord(c), 0)
            self.assertEqual(a.pre, "かく")
            a.process(32, 4)
            receive = send.call_args.args[1]
            a.do_focus_out_id()
            receive(dict(value="古い結果"))
            self.assertFalse(a.preview_text)
            a.do_focus_in_id("/one", "unknown")
            a.do_focus_out_id("/one")
            a.do_focus_in_id("/two", "unknown")
            a.process(97, 12)
            self.assertTrue(a.active)
            self.assertEqual(detection()[0], "")
            a.do_focus_out_id("/two")
            self.assertFalse(a.active)
            a.do_focus_in_id("/two", "unknown")
            a.process(97, 12)
            self.assertFalse(a.active)
            a.do_set_content_type(8, 0)
            send.reset_mock()
            a.process(97, 12)
            self.assertIn("対象外", detection()[1])
            a.process(ord("a"), 0)
            a.process(32, 4)
            send.assert_not_called()
        a.session.call(s.I.SHUTDOWN)
        if hasattr(a.session, "process"):
            a.session.process.wait(timeout=3)

    def test_skills(self):
        e.B.init()
        from gi.repository import Gio

        doc = Path(tmp.name).resolve() / "SKILL.md"
        doc.write_text("---\nname: test\n---\n編集基準")
        with (
            patch.object(skills, "sns", doc),
            patch.object(skills, "registry", doc.parent / "skills.json"),
            patch.object(e, "send") as send,
        ):
            a = e.Engine(
                connection=Gio.bus_get_sync(Gio.BusType.SESSION), object_path="/skill"
            )
            a.do_focus_in()
            for c in "kaku":
                a.process(ord(c), 0)
            a.process(32, 5)
            a.process(ord("7"), 0)
            request, receive = send.call_args.args
            self.assertEqual(request, dict(task="skill", mode="skill/x", input="かく"))

            async def run():
                def mock(req):
                    messages = json.loads(req.content)["messages"]
                    self.assertNotIn("name: test", messages[0]["content"])
                    self.assertIn("編集基準", messages[0]["content"])
                    self.assertEqual(
                        json.loads(messages[1]["content"]), {"input": "かく"}
                    )
                    return s.httpx.Response(
                        200,
                        json={
                            "choices": [
                                {
                                    "message": {
                                        "content": json.dumps({"text": "投稿案\n本文"})
                                    }
                                }
                            ]
                        },
                    )

                async with s.httpx.AsyncClient(
                    transport=s.httpx.MockTransport(mock)
                ) as client:
                    with patch.dict(os.environ, AGENTIC_IME_API_KEY="mock"):
                        return await s.predict(client, request)

            receive(asyncio.run(run()))
            self.assertEqual(a.preview_text, "投稿案\n本文")
            a.process(e.B.KEY_Escape, 0)
            self.assertEqual(a.pre, "かく")
            a.process(32, 5)
            a.process(ord("9"), 0)
            a.process(ord("3"), 0)
            req, callback = send.call_args.args
            self.assertEqual(req["mode"], "skill/report")
            with (
                patch.object(a, "open_report") as show,
                patch.object(a, "commit_text") as commit,
            ):
                callback(dict(report=True, value="評価"))
                show.assert_called_once_with("評価")
                commit.assert_not_called()
            a.process(ord("x"), 12)
            self.assertEqual(send.call_args.args[0]["mode"], "skill/x")
            a.do_focus_out_id()
            doc.write_text("新しい基準")
            self.assertIn("新しい基準", skills.prompt(skills.enabled()["skill/x"]))
            skills.save([])
            self.assertFalse(skills.enabled())
            a.session.call(s.I.SHUTDOWN)
            if hasattr(a.session, "process"):
                a.session.process.wait(timeout=3)

    def test_status_is_local(self):
        with patch.dict(os.environ, AGENTIC_IME_API_KEY="mock"):
            reply = asyncio.run(s.predict(None, {"status": True}))
            self.assertTrue(reply["key"])
            self.assertEqual(reply["pending"], 0)
            self.assertNotIn("mock", json.dumps(reply))

    def test_selection(self):
        e.B.init()
        from gi.repository import Gio

        a = e.Engine(
            connection=Gio.bus_get_sync(Gio.BusType.SESSION), object_path="/selected"
        )
        with patch.object(a, "get_surrounding_text") as request:
            a.do_focus_in()
            request.assert_called_once()
            a.do_focus_out()
            a.do_focus_in_id("/second", "gtk4")
            self.assertEqual(request.call_count, 2)
            a.do_set_content_type(8, 0)
            self.assertEqual(request.call_count, 2)
            a.do_set_content_type(0, 0)
            self.assertEqual(request.call_count, 3)

        def select(value, cursor, anchor):
            a.emit("set-surrounding-text", e.text(value), cursor, anchor)

        with (
            patch.object(e, "send") as send,
            patch.object(a, "commit_text") as commit,
            patch.object(a, "update_preedit_text") as preedit,
        ):
            self.assertFalse(a.process(32, 4))
            send.assert_not_called()
            buf = "前😀東京\n駅後"
            select(buf, 1, 6)
            self.assertTrue(a.process(32, 5))
            self.assertEqual(a.choices["smart"], "AI再変換")
            a.process(ord("3"), 0)
            q, receive = send.call_args.args
            self.assertEqual(
                q,
                dict(
                    mode="english", task="generate", input="😀東京\n駅", selection=True
                ),
            )
            receive(dict(value="x" * 90))
            a.process(e.B.KEY_Down, 0)
            self.assertEqual(a.page, 1)
            preedit.assert_not_called()
            a.process(e.B.KEY_Escape, 0)
            commit.assert_not_called()
            self.assertTrue(a.process(32, 4))
            old = send.call_args.args[1]
            select(buf, 5, 2)
            old(dict(value="遅延"))
            self.assertFalse(a.preview_text)
            a.process(32, 4)
            send.call_args.args[1](dict(value="新しい提案"))
            select("別" + buf[1:], 5, 2)
            self.assertFalse(a.preview_text)
            commit.assert_not_called()
            select(buf, 6, 1)
            a.process(32, 4)
            send.call_args.args[1](dict(value="変換済み"))
            select(buf, 6, 1)
            a.process(e.B.KEY_Return, 0)
            commit.assert_called_once()
            self.assertEqual(commit.call_args.args[0].get_text(), "変換済み")
            self.assertIsNone(a.selection)
            send.reset_mock()
            select("文" * 2001, 0, 2001)
            a.process(32, 4)
            send.assert_not_called()
            select("文" * 2000, 0, 2000)
            with patch.object(
                skills,
                "enabled",
                return_value={"skill/x": dict(label="X", shortcut="<Control><Alt>x")},
            ):
                self.assertTrue(a.process(ord("x"), 12))
                req, callback = send.call_args.args
                self.assertEqual(req["task"], "skill")
                self.assertEqual(len(req["input"]), 2000)
            a.do_set_content_type(8, 0)
            callback(dict(value="late"))
            self.assertFalse(a.preview_text)
            select(buf, 1, 6)
            send.reset_mock()
            a.process(32, 4)
            send.assert_not_called()
        a.session.call(s.I.SHUTDOWN)
        if hasattr(a.session, "process"):
            a.session.process.wait(timeout=3)

    def test_selection_service(self):
        async def run():
            def mock(req):
                payload = json.loads(req.content)
                self.assertEqual(
                    json.loads(payload["messages"][1]["content"]),
                    dict(task="generate", input="文" * 2000),
                )
                return s.httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps({"text": "題\n" + "文" * 500})
                                }
                            }
                        ]
                    },
                )

            async with s.httpx.AsyncClient(
                transport=s.httpx.MockTransport(mock)
            ) as client:
                with patch.dict(os.environ, AGENTIC_IME_API_KEY="mock"):
                    req = dict(
                        task="generate",
                        mode="smart",
                        input="文" * 2000,
                        selection=True,
                        context="非選択",
                    )
                    self.assertEqual(len((await s.predict(client, req))["value"]), 502)
                    for invalid in (dict(selection=False), dict(input="文" * 2001)):
                        with self.assertRaises(ValueError):
                            await s.predict(client, req | invalid)

        asyncio.run(run())

    def test_generation(self):
        async def run():
            def mock(req):
                messages = json.loads(req.content)["messages"]
                self.assertIn("英語", messages[0]["content"])
                self.assertEqual(
                    json.loads(messages[1]["content"]),
                    {"task": "generate", "input": "おはよう"},
                )
                return s.httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps({"text": "Good morning."})
                                }
                            }
                        ]
                    },
                )

            async with s.httpx.AsyncClient(
                transport=s.httpx.MockTransport(mock)
            ) as client:
                with patch.dict(os.environ, AGENTIC_IME_API_KEY="mock"):
                    result = await s.predict(
                        client,
                        dict(
                            task="generate",
                            input="おはよう",
                            mode="english",
                            context="送らない",
                        ),
                    )
                    self.assertEqual(result["value"], "Good morning.")

        asyncio.run(run())
        for v in ["", "x\ny", "a" * 301]:
            with self.assertRaises(ValueError):
                valid({"task": "generate"}, {"text": v})

    def test_invalid(self):
        for v in [[0, 0], [0], [-1, 1], [0, True]]:
            with self.assertRaises(ValueError):
                valid(dict(task="rerank", candidates=["a", "b"]), dict(ranking=v))
        with self.assertRaises(ValueError):
            valid(dict(task="completion"), dict(completion="x\ny"))

    def test_api(self):
        async def run():
            def mock(req):
                self.assertEqual(req.headers["x-opencode-session"], "a" * 32)
                self.assertEqual(req.headers["user-agent"], "Agentic-IME/0.1")
                self.assertNotIn(b"session_id", req.content)
                return s.httpx.Response(
                    200,
                    json=dict(
                        choices=[
                            dict(
                                message=dict(
                                    content=json.dumps(dict(completion="お願いします"))
                                )
                            )
                        ]
                    ),
                )

            async with s.httpx.AsyncClient(
                transport=s.httpx.MockTransport(mock)
            ) as client:
                with (
                    patch.dict(os.environ, AGENTIC_IME_API_KEY="mock"),
                    patch.object(
                        s,
                        "settings",
                        return_value=s.settings() | {"base_url": s.GO_URL},
                    ),
                ):
                    result = await s.predict(
                        client,
                        dict(task="completion", context="確認を", session_id="a" * 32),
                    )
                    self.assertEqual(result["value"], "お願いします")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
