from agentic_ime import adoption, guards, skills, timing, terms
import hashlib
import subprocess
import sys
import time
from pathlib import Path
import uuid
import json
import socket
import threading

import gi
from protocol.candidates_pb2 import CandidateWord, USER_DICTIONARY

gi.require_version("IBus", "1.0")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
from gi.repository import IBus as B

from agentic_ime.common import (
    MODES,
    settings,
    sock,
    candidate_file,
    allowed_clients,
    token_available,
)
from agentic_ime.mozc import C, K, Session

text = B.Text.new_from_string
special = {
    getattr(B, "KEY_" + name): getattr(K, key)
    for name, key in zip(
        "space Return KP_Enter BackSpace Delete Escape Left Right Up Down Home End".split(),
        "SPACE ENTER ENTER BACKSPACE DEL ESCAPE LEFT RIGHT UP DOWN HOME END".split(),
    )
}


def connect_service(s):
    try:
        s.connect(sock)
        return
    except (FileNotFoundError, ConnectionRefusedError):
        if not token_available() and not settings()["local_rank"]:
            raise
    child = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve().parents[1] / "service.py")],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    threading.Thread(target=child.wait, daemon=True).start()
    for _ in range(40):
        time.sleep(0.05)
        try:
            s.connect(sock)
            return
        except (FileNotFoundError, ConnectionRefusedError):
            pass
    raise ConnectionRefusedError


def send(q, callback=None):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(
        32
        if q.get("task") == "skill" or q.get("selection")
        else 10
        if q.get("quota") or q.get("test") or q.get("task") == "generate"
        else 4
    )

    def work():
        try:
            with s:
                connect_service(s)
                s.sendall(json.dumps(q).encode() + b"\n")
                data = json.loads(s.makefile("rb").read())
                if callback:
                    GLib.idle_add(callback, data)
        except (OSError, ValueError) as exc:
            if callback:
                msg = (
                    "サービス停止中 · APIキーのある端末から設定を開いてください"
                    if isinstance(exc, (FileNotFoundError, ConnectionRefusedError))
                    else "予測サービスとの通信に失敗しました"
                )
                GLib.idle_add(callback, {"error": msg})

    threading.Thread(target=work, daemon=True).start()
    return s


def count(event):
    send(dict(event=event))


class Engine(B.Engine):
    __gtype_name__ = "AgenticIME"

    def __init__(self, **kw):
        super().__init__(has_focus_id=True, active_surrounding_text=True, **kw)
        self.session = Session()
        self.client = ""
        self.focus_path = ""
        self.previous_path = ""
        self.distinct_focus = False
        self.safe = False
        self.direct = False
        self.mode_timer = None
        self.metrics = timing.Timing()
        self.serial = 0
        self.pending = None
        self.timer = None
        self.cfg = settings()
        self.clear()

    def cancel(self):
        self.local_result = None
        self.serial += 1
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.pending:
            try:
                self.pending.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.pending.close()
            self.pending = None
        self.target = None
        self.page = 0
        self.preview_text = ""
        self.menu = None
        self.generating = False
        self.pending_mode = None
        self.tail = ""

    def clear(self):
        self.roman = ""
        self.last_preview = None
        if self.metrics.start is not None:
            self.metrics.change(False)
        self.cancel()
        self.active = False
        self.session_id = None
        self.context = ""
        self.rows = []
        self.tech_candidate = None
        self.local_index = None
        self.measured_model = None
        self.pos = 0
        self.pre = ""
        self.selection = None

    def do_enable(self):
        self.get_surrounding_text()

    def do_set_surrounding_text(self, value, cursor, anchor):
        # IBus positions count Unicode characters, not UTF-8 bytes.
        selected = None
        if self.safe and cursor != anchor:
            buf = value.get_text()
            start, end = sorted((cursor, anchor))
            if 0 <= start < end <= len(buf):
                if end - start > 2000:
                    selected = ("", cursor, anchor, None)
                else:
                    selected = (
                        buf[start:end],
                        cursor,
                        anchor,
                        hashlib.blake2s(buf.encode()).digest(),
                    )
        self.selection = selected
        if self.target and self.target != selected:
            self.cancel()
            self.hide_lookup_table()
            self.aux("選択が変わったため再変換を中止しました")
        elif (
            selected
            and not self.pre
            and not self.target
            and (self.timer or self.pending or self.tail)
        ):
            self.cancel()
            self.aux()

    def begin_target(self):
        if not self.safe or not self.cfg["generation"] or self.rows:
            return False
        if self.pre:
            return True
        if not self.selection:
            return False
        if not self.selection[0]:
            self.aux("選択範囲は2,000文字以内にしてください")
            return False
        self.target = self.selection
        return True

    def show_selection_preview(self, delta=0):
        # Never set preedit while the original selection is live: some
        # clients delete their selection as soon as composition begins.
        pages = [
            self.preview_text[i : i + 44] for i in range(0, len(self.preview_text), 44)
        ]
        self.page = max(0, min(self.page + delta, len(pages) - 1))
        table = B.LookupTable.new(1, 0, False, False)
        table.append_candidate(text(pages[self.page].replace("\n", "↵")))
        self.update_lookup_table(table, True)
        self.aux(f"✦ 再変換 {self.page + 1}/{len(pages)} · ↑↓ · Enter 置換 · Esc 取消")

    def do_reset(self):
        self.clear()
        self.hide_lookup_table()
        self.hide_preedit_text()
        self.hide_auxiliary_text()
        if self.session:
            self.session.command(C.RESET_CONTEXT)

    def do_focus_in(self):
        self.do_focus_in_id("", "")

    def do_focus_in_id(self, path, client):
        self.cfg = settings()
        self.do_reset()
        self.focus_path = path or ""
        # A generic FocusIn or a reused context cannot establish a field boundary.
        self.distinct_focus = bool(
            self.previous_path
            and self.focus_path
            and self.previous_path != self.focus_path
        )
        self.previous_path = ""
        self.client = client or ""
        # IBus suppresses ContentType signals for unchanged purpose/hints.
        self.do_set_content_type(*self.get_content_type())

    def do_focus_out_id(self, *args):
        self.previous_path = self.focus_path
        self.focus_path = ""
        self.distinct_focus = False
        self.client = ""
        self.safe = False
        self.do_reset()

    do_focus_out = do_focus_out_id
    do_disable = do_focus_out_id

    def do_set_content_type(self, purpose, hints):
        self.safe = purpose == 0 and not hints & B.InputHints.PRIVATE
        if not self.safe:
            self.do_reset()
        else:
            # GTK4 clients can attach after Enable. Request selection updates
            # for every focused context, including after leaving private fields.
            self.get_surrounding_text()

    def toggle_direct(self):
        # Only commit Mozc's composition, never an AI preview or selected text.
        original = self.pre
        self.do_reset()
        self.direct = not self.direct
        if original:
            self.commit_text(text(original))
        self.aux("A  直接入力" if self.direct else "あ  日本語入力")

        def hide():
            self.mode_timer = None
            self.hide_auxiliary_text()
            return False

        self.mode_timer = GLib.timeout_add(900, hide)

    def aux(self, msg=""):
        if self.mode_timer:
            GLib.source_remove(self.mode_timer)
            self.mode_timer = None
        self.update_auxiliary_text(
            text(
                msg
                or (
                    "✦ AI " + self.tail + "  [Tab]"
                    if self.tail
                    else "✦ AI ON"
                    if self.active
                    else ""
                )
            ),
            bool(msg or self.active),
        )

    def remember(self, value):
        combined = self.context + value
        # Check before truncation can remove a credential prefix.
        self.context = "" if guards.sensitive(combined) else combined[-150:]

    def local_enabled(self):
        # Only the local pipe backend can run without cloud consent.
        return (
            self.safe
            and self.cfg["local_rank"]
            and (self.active or self.cfg["local_model"] in ("nano", "medium"))
        )

    def prepare_local(self):
        if not (
            self.local_enabled()
            and self.context
            and not (self.cfg["tech_terms"] and self.pre in terms.TECH)
            and 2 <= len(self.roman) <= 32
            and self.pre
            and all("ぁ" <= c <= "ん" for c in self.pre)
        ):
            return
        serial = self.serial
        request = dict(local_rank=True, word=self.roman, context=self.context[-32:])
        if not self.active:
            request["pipe_only"] = True

        def receive(data):
            if serial == self.serial:
                self.pending = None
                if "rows" in data:
                    self.local_result = data

        def start():
            if serial == self.serial:
                self.timer = None
                self.pending = send(request, receive)

        self.timer = GLib.timeout_add(
            180 if self.cfg["local_model"] == "lfm3" else 45, start
        )

    def schedule(self, task):
        if not self.active or not self.cfg["completion"]:
            return
        serial = self.serial
        q = dict(task=task, context=self.context, session_id=self.session_id)

        def receive(data):
            if self.serial != serial:
                return
            self.pending = None
            if "error" in data:
                self.aux(data["error"])
                return
            if data.get("skipped"):
                self.aux()
                return
            self.tail = data["value"]
            self.aux()
            count("shown")

        def start():
            self.timer = None
            if self.serial == serial:
                self.aux("✦ AI 補完中…")
                self.pending = send(q, receive)

        self.timer = GLib.timeout_add(self.cfg["delay"], start)

    def show_menu(self, index, submenu=False):
        if self.menu is None:
            self.skill_items = skills.enabled()
            self.choices = {k: v[0] for k, v in MODES.items() if k != "precise"}
            if self.target:
                self.choices["smart"] = "AI再変換"
            for key in ("skill/x", "skill/edit"):
                if key in self.skill_items:
                    self.choices[key] = self.skill_items[key]["label"]
            if self.skill_items:
                self.choices["more"] = "Skills  ›"
            self.choices["precise"] = MODES["precise"][0]
        if submenu:
            self.choices = {k: v["label"] for k, v in self.skill_items.items()}
        self.menu = index % len(self.choices)
        table = B.LookupTable.new(min(len(self.choices), 9), self.menu, True, True)
        for label in self.choices.values():
            table.append_candidate(text(label))
        self.update_lookup_table(table, True)
        key = list(self.choices)[self.menu]
        self.aux(
            "Skill本文と入力を送信 · Esc 取消"
            if key.startswith("skill/")
            else "✦ AI · ↑↓ 選択 · Enter 決定 · Esc 取消"
        )

    def select_menu(self, index):
        if index >= len(self.choices):
            return
        mode = list(self.choices)[index]
        if mode == "more":
            self.show_menu(0, submenu=True)
        else:
            self.generate(mode)

    def open_report(self, value):
        def show():
            subprocess.run(
                [sys.executable, str(Path(__file__).with_name("report.py"))],
                input=value.encode(),
            )

        threading.Thread(target=show, daemon=True).start()

    def generate(self, mode, gap=None):
        target = self.target
        self.cancel()
        self.hide_lookup_table()
        if not self.safe or not self.cfg["generation"]:
            self.aux("AI変換はこの欄または設定で無効です")
            return
        if target:
            if target != self.selection or self.pre:
                return
            self.target = target
        elif self.rows or not 0 < len(self.pre) <= 150:
            self.aux("変換前の入力を150文字以内で指定してください")
            return
        serial = self.serial
        self.generating = True
        self.pending_mode = mode
        skill = mode.startswith("skill/")
        label = self.skill_items[mode]["label"] if skill else MODES[mode][0]
        self.aux("✦ " + label + "中… · Esc 取消")

        def receive(data):
            if serial != self.serial:
                return
            self.pending = None
            self.generating = False
            if target and (target != self.selection or not self.safe):
                return
            if "error" in data:
                self.target = None
                self.aux(data["error"])
                return
            if data.get("report"):
                self.target = None
                self.aux("評価レポートを別画面で表示")
                self.open_report(data["value"])
                return
            if gap is not None:
                timing.totals.success(gap, timing.now_ms() - sent)
            if key and not cached:
                self.last_preview = (key, time.monotonic() + 10, data["value"])
            self.preview_text = data["value"]
            if target:
                self.show_selection_preview()
                count("generated")
                return
            self.update_preedit_text(
                text(self.preview_text), len(self.preview_text), True
            )
            self.aux("✦ " + label + " · Enter / Tab 採用 · Esc 戻る")
            count("generated")

        request = dict(task="skill" if skill else "generate", mode=mode, input=self.pre)
        if target:
            request.update(selection=True, input=target[0])
        elif (
            self.active
            and self.cfg["use_context"]
            and mode in ("smart", "precise")
            and self.context
        ):
            request["context"] = self.context[-80:]
        key = (
            None
            if target or skill
            else (
                self.cfg["model"],
                self.cfg["base_url"],
                mode,
                self.pre,
                request.get("context"),
            )
        )
        cached = self.last_preview
        if key and cached and cached[0] == key and time.monotonic() < cached[1]:
            gap = None
            receive({"value": cached[2]})
            return
        cached = None
        if gap is not None:
            sent = timing.now_ms()
        self.pending = send(request, receive)

    def dismiss(self):
        self.cancel()
        self.hide_lookup_table()
        if self.pre:
            self.update_preedit_text(text(self.pre), self.original_cursor, True)
        self.aux()

    def accept(self):
        self.last_preview = None
        value = self.preview_text
        if self.target:
            if not self.safe or self.selection != self.target:
                self.dismiss()
                return
            self.cancel()
            self.selection = None
            self.context = ""
            self.hide_lookup_table()
            # A single IM commit replaces the selection in supporting clients.
            self.commit_text(text(value))
            self.aux()
            count("inserted")
            return
        self.session.command(C.RESET_CONTEXT)
        if self.metrics.start is not None:
            self.metrics.change(False)
        self.cancel()
        self.pre = ""
        self.hide_preedit_text()
        self.commit_text(text(value))
        if self.active or self.local_enabled():
            self.remember(value)
        self.aux()
        count("inserted")

    def render(self, o):
        pre = "".join(x.value for x in o.preedit.segment)
        if self.cfg["timing"] and (pre != self.pre or self.rows):
            self.metrics.change(
                self.safe
                and self.cfg["generation"]
                and not self.rows
                and 0 < len(pre) <= 150
            )
        self.pre = pre
        if o.result.value:
            self.commit_text(text(o.result.value))
            if self.active or self.local_enabled():
                self.remember(o.result.value)
        self.original_cursor = o.preedit.cursor
        p = text(self.pre)
        if self.pre:
            p.append_attribute(
                B.AttrType.UNDERLINE, B.AttrUnderline.SINGLE, 0, len(self.pre)
            )
        self.update_preedit_text(p, o.preedit.cursor, bool(self.pre))
        self.display_rows()
        self.aux()
        if not self.pre and o.result.value and self.context:
            self.schedule("completion")

    def display_rows(self):
        if self.rows:
            table = B.LookupTable.new(9, self.pos, True, True)
            for i, c in enumerate(self.rows):
                label = "  ✦ ローカル候補" if i == self.local_index else ""
                if USER_DICTIONARY in c.attributes:
                    label = "  ユーザー辞書"
                elif c is self.tech_candidate:
                    label = "  技術用語"
                table.append_candidate(text(c.value + label))
            self.update_lookup_table(table, True)
        else:
            self.hide_lookup_table()

    def synthetic_selected(self):
        return (
            self.tech_candidate is not None
            and self.rows[self.pos] is self.tech_candidate
            and not self.tech_candidate.HasField("id")
        )

    def commit_tech(self):
        value = self.tech_candidate.value
        self.session.command(C.RESET_CONTEXT)
        self.rows = []
        self.tech_candidate = None
        self.pre = ""
        self.hide_lookup_table()
        self.hide_preedit_text()
        self.commit_text(text(value))
        if self.active or self.local_enabled():
            self.remember(value)

    def choose(self, pos):
        self.pos = pos % len(self.rows)
        if self.synthetic_selected():
            # The synthetic surface covers the whole reading, even if Mozc split it.
            self.pre = self.tech_candidate.value
            self.update_preedit_text(text(self.pre), len(self.pre), True)
            self.display_rows()
            self.aux("技術用語 · Enter 確定 · Space 次候補")
            return
        self.render(
            self.session.command(C.HIGHLIGHT_CANDIDATE, id=self.rows[self.pos].id)
        )

    def do_cursor_up(self):
        if self.menu is not None:
            return self.show_menu(self.menu - 1)
        if self.rows:
            self.choose(self.pos - 1)

    def do_cursor_down(self):
        if self.menu is not None:
            return self.show_menu(self.menu + 1)
        if self.rows:
            self.choose(self.pos + 1)

    def do_page_up(self):
        if self.rows:
            self.choose(self.pos - 9)

    def do_page_down(self):
        if self.rows:
            self.choose(self.pos + 9)

    def do_candidate_clicked(self, index, *args):
        if self.menu is not None:
            return self.select_menu(self.menu // 9 * 9 + index)
        if self.rows:
            self.choose(self.pos // 9 * 9 + index)
            self.process(B.KEY_Return, 0)

    def do_process_key_event(self, key, code, state):
        if state & B.ModifierType.RELEASE_MASK:
            return False
        try:
            return self.process(key, state)
        except Exception:
            self.clear()
            self.hide_lookup_table()
            self.hide_preedit_text()
            self.aux("Mozc 接続エラー")
            self.session = None
            return False

    def process(self, key, state):
        # Keep Shift+Space for backwards navigation while candidates are open.
        if (
            key == B.KEY_space
            and int(state) & ~int(B.ModifierType.LOCK_MASK | B.ModifierType.MOD2_MASK)
            == B.ModifierType.SHIFT_MASK
            and not self.rows
        ):
            self.toggle_direct()
            return True
        if self.direct:
            return False
        if self.session is None:
            self.session = Session()
        mods = int(state) & 13
        if key in (
            B.KEY_Control_L,
            B.KEY_Control_R,
            B.KEY_Shift_L,
            B.KEY_Shift_R,
            B.KEY_Alt_L,
            B.KEY_Alt_R,
        ):
            return False
        if (
            self.target
            and self.preview_text
            and key in (B.KEY_Down, B.KEY_Up, B.KEY_Page_Down, B.KEY_Page_Up)
        ):
            self.show_selection_preview(
                1 if key in (B.KEY_Down, B.KEY_Page_Down) else -1
            )
            return True
        if (
            self.target
            and self.generating
            and key in (B.KEY_Tab, B.KEY_Return, B.KEY_KP_Enter)
        ):
            return True
        if self.menu is not None:
            if key in (B.KEY_Down, B.KEY_Up):
                self.show_menu(self.menu + (1 if key == B.KEY_Down else -1))
                return True
            if key in (B.KEY_Return, B.KEY_KP_Enter) or 49 <= key <= 57:
                self.select_menu(
                    self.menu // 9 * 9 + key - 49 if 49 <= key <= 57 else self.menu
                )
                return True
        if (
            self.preview_text
            and key in (B.KEY_Tab, B.KEY_Return, B.KEY_KP_Enter)
            and not mods
            and (not self.target or key != B.KEY_Tab)
        ):
            self.accept()
            return True
        if (
            key == B.KEY_space
            and mods == 4
            and self.generating
            and self.pending_mode == "smart"
        ):
            return True
        if self.menu is not None or self.generating or self.preview_text:
            self.dismiss()
            if key == B.KEY_Escape:
                return True
        if key == B.KEY_space and mods in (4, 5) and not self.rows:
            self.cfg = settings()
            self.cancel()
            if not self.begin_target():
                return False
            if mods == 5:
                self.show_menu(0)
            else:
                gap = None
                if self.cfg["timing"] and not self.target and len(self.pre) <= 150:
                    gap = self.metrics.change(False, converted=True)
                self.generate("smart", gap)
            return True
        if (self.pre or self.selection) and not self.rows and mods & 12:
            for mode, item in skills.enabled().items():
                if not item["shortcut"]:
                    continue
                valid, code, mask = Gtk.accelerator_parse(item["shortcut"])
                if valid and key == code and mods == int(mask):
                    self.cfg = settings()
                    self.cancel()
                    if not self.begin_target():
                        return False
                    self.skill_items = {mode: item}
                    self.generate(mode)
                    return True
        ok, k, m = Gtk.accelerator_parse(self.cfg["shortcut"])
        if ok and key == k and mods == int(m):
            self.cfg = settings()
            anonymous = (
                not self.client
                or self.client == "unknown"
                or "," in self.client
                or not self.client.isprintable()
            )
            once = anonymous and self.safe and not self.distinct_focus
            allowed = self.safe and (
                self.distinct_focus
                if anonymous
                else self.client in allowed_clients(self.cfg["clients"])
            )
            self.cancel()
            self.context = ""
            self.active = bool(allowed and not self.active)
            self.session_id = uuid.uuid4().hex if self.active else None
            if not self.safe:
                message = "キー受信 · 機密欄または通常テキスト以外のため対象外"
            elif once:
                message = "単発変換 · 未確定の文字に Ctrl+Space"
            elif anonymous:
                message = "一時利用 · 今回の入力欄のみ" if self.active else "AI OFF"
            else:
                message = "検出 · " + self.client
            try:
                candidate_file.write_text(
                    json.dumps(
                        dict(
                            client="" if anonymous or not self.safe else self.client,
                            message=message,
                        )
                    )
                )
            except OSError:
                self.active = False
                self.aux("検出結果を設定画面に渡せません")
                return True
            if self.active:
                self.aux("✦ AI 接続確認中…")
                serial = self.serial

                def connected(data):
                    if serial == self.serial:
                        self.aux(
                            data.get("error")
                            or ("✦ AI ON" if data.get("key") else "APIキー未設定")
                        )

                send({"status": True}, connected)
            elif anonymous or not self.safe:
                self.aux(message)
            elif not allowed:
                self.aux("AI OFF · 設定で許可してください · " + self.client)
            else:
                self.aux("AI OFF")
            return True
        self.last_preview = None
        local_result = self.local_result
        tail = self.tail
        self.selection = None
        self.cancel()
        self.aux()
        if mods & 12:
            self.context = ""
            return False
        if tail and key == B.KEY_Tab and not mods:
            self.commit_text(text(tail))
            self.remember(tail)
            count("accepted")
            return True
        if tail and key == B.KEY_Escape:
            return True
        sk = special.get(key)
        if self.rows and sk in (K.SPACE, K.DOWN, K.UP):
            self.choose(self.pos + (-1 if sk == K.UP or sk == K.SPACE and mods else 1))
            return True
        if self.synthetic_selected() and (
            key in (B.KEY_Return, B.KEY_KP_Enter) or 33 <= key <= 126
        ):
            self.commit_tech()
            if key in (B.KEY_Return, B.KEY_KP_Enter):
                return True
        model = self.measured_model
        self.measured_model = None
        previous = self.rows
        recommendation = self.local_index
        self.rows = []
        self.tech_candidate = None
        self.local_index = None
        if sk:
            event = dict(special_key=sk, modifier_keys=[K.SHIFT] if mods else [])
        elif 33 <= key <= 126:
            event = dict(key_code=key)
        else:
            self.context = ""
            return False
        if sk in (K.LEFT, K.RIGHT, K.BACKSPACE, K.DEL, K.HOME, K.END):
            self.context = ""
        if self.cfg["local_rank"] and not mods and 97 <= key <= 122:
            if not self.pre:
                self.roman = chr(key)
            elif self.roman and len(self.roman) < 32 and not self.rows:
                self.roman += chr(key)
            else:
                self.roman = ""
        else:
            self.roman = ""
        o = self.session.key(K(**event))
        if not o.consumed:
            self.context = ""
            return False
        if model and o.result.value:
            # Compare the committed surface, not the last highlighted position.
            event = (
                "accepted"
                if o.result.value == previous[recommendation].value
                else "mozc"
                if o.result.value == previous[0].value
                else "other"
            )
            adoption.totals.record(model, recommendation != 0, event)
        if sk == K.SPACE and o.all_candidate_words.candidates:
            self.rows = list(o.all_candidate_words.candidates)
            self.pos = 0
            user = terms.registered(self.rows)
            if user is not None and self.safe and not mods:
                if user:
                    self.choose(user)
                else:
                    self.render(o)
                return True
            term = (
                terms.TECH.get(
                    "".join(segment.key for segment in o.preedit.segment) or self.pre
                )
                if self.safe and not mods and self.cfg["tech_terms"]
                else None
            )
            if term:
                candidate = (
                    next((c for c in self.rows if c.value == term), None)
                    if len(o.preedit.segment) == 1
                    else None
                )
                if candidate is None:
                    candidate = CandidateWord(value=term)
                    self.rows.insert(0, candidate)
                self.tech_candidate = candidate
                self.choose(self.rows.index(candidate))
                return True
            if local_result and not mods and self.local_enabled():
                # Mozc history can reorder the live list relative to the preview.
                # Use the live candidate ID only for a unique surface match.
                ranked = local_result["rows"]
                index = local_result["index"]
                live = [c.value for c in self.rows[:10]]
                if (
                    type(index) is int
                    and 0 <= index < len(ranked)
                    and live.count(ranked[index]) == 1
                ):
                    index = live.index(ranked[index])
                    self.local_index = index
                    if index:
                        self.choose(index)
                    else:
                        self.render(o)
                    model = local_result.get("model", self.cfg["local_model"])
                    if (
                        self.cfg["measure_local"]
                        and adoption.totals
                        and model in adoption.MODELS
                    ):
                        self.measured_model = model
                        adoption.totals.record(model, index != 0, "shown")
                    self.aux("✦ ローカル候補 · ↑↓ 選択")
                    return True
        self.render(o)
        if self.roman and not o.result.value:
            self.prepare_local()
        return True


def main():
    B.init()
    send({"status": True})
    bus = B.Bus.new()
    factory = B.Factory.new(bus.get_connection())
    factory.add_engine("agentic-ime", Engine.__gtype__)
    bus.request_name("org.freedesktop.IBus.Agentic", 0)
    bus.connect("disconnected", lambda *_: B.quit())
    GLib.timeout_add_seconds(60, timing.totals.flush)
    try:
        adoption.totals = adoption.Totals()
    except (ValueError, AttributeError, OSError):
        pass  # A broken statistics file must not prevent typing.
    if adoption.totals:
        GLib.timeout_add_seconds(5, adoption.totals.flush)
    try:
        B.main()
    finally:
        if adoption.totals:
            adoption.totals.finish()
