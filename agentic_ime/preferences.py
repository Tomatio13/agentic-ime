import sys
from agentic_ime import skills
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, GLib

from agentic_ime.usage import WINDOWS, lines
from agentic_ime.common import (
    GO_URL,
    detection,
    allowed_clients,
    defaults,
    save,
    settings,
)
from agentic_ime.engine import send
from agentic_ime.skill_settings import SkillSettings


def activate(app):
    existing = app.get_active_window()
    if existing is not None:
        existing.unminimize()
        existing.present()
        return
    win = Adw.ApplicationWindow(
        application=app, title="Agentic IME", default_width=570, default_height=690
    )
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.append(Adw.HeaderBar())
    page = Adw.PreferencesPage()
    box.append(page)
    page.set_vexpand(True)
    group = Adw.PreferencesGroup(
        title="AI 予測変換",
        description="Ctrl+Space で未確定文字、または選択した確定文（最大2,000文字）を送信。Ctrl+Shift+Space で変換メニューを開きます。自動補完を別途有効にすると直近の確定文も最大150文字送信します。",
    )
    monitor = Adw.PreferencesGroup(title="AI の動作状況")
    page.add(monitor)
    live = Adw.ActionRow(title="サービス確認中…")
    monitor.add(live)
    counts = Adw.ActionRow(title="この起動中の予測")
    monitor.add(counts)
    add = Gtk.Button(label="許可リストに追加", valign=Gtk.Align.CENTER)
    detection_row = Adw.ActionRow(
        title="入力欄で自動補完キーを押して検出",
        subtitle="識別子の許可は同名の全アプリが対象です。入力元不明時は登録不要です。手動AI変換には登録不要です。",
    )
    detection_row.add_suffix(add)
    monitor.add(detection_row)
    billing = Adw.PreferencesGroup(
        title="IME の今月の利用量",
        description="この端末の集計開始後に受信した応答のみ。接続テストを含みます。",
    )
    page.add(billing)
    tokens = Adw.ActionRow(title="利用量を確認中…")
    price = Adw.ActionRow(title="定価相当額")
    billing.add(tokens)
    billing.add(price)
    quota = Adw.PreferencesGroup(title="OpenCode Go  ·  契約全体の消費率")
    page.add(quota)
    reload_button = Gtk.Button(label="更新")
    quota.set_header_suffix(reload_button)
    gauges = {}
    for key, label in WINDOWS.items():
        meter = Adw.ActionRow(title=label)
        bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER, width_request=150)
        meter.add_suffix(bar)
        quota.add(meter)
        gauges[key] = (meter, bar)
    version = 0

    def load_limits(*args):
        nonlocal version
        if not win.get_visible():
            return False
        version += 1
        current = version
        enabled = settings()["base_url"].rstrip("/") == GO_URL
        quota.set_visible(enabled)
        if not enabled:
            return True
        reload_button.set_sensitive(False)
        quota.set_description("取得中…")

        def done(response):
            if current != version:
                return
            reload_button.set_sensitive(True)
            for key, (meter, bar) in gauges.items():
                data = response.get("meters", {}).get(key)
                meter.set_title(
                    WINDOWS[key] + (f"   {data['percent']}%" if data else "   —")
                )
                meter.set_subtitle("リセット " + data["reset"] if data else "")
                bar.set_fraction(data["percent"] / 100 if data else 0)
            quota.set_description(
                response.get("error")
                or "他のアプリを含む公式値。0% は端数の場合があります。"
            )

        send({"quota": True}, done)
        return True

    reload_button.connect("clicked", load_limits)
    editor = SkillSettings(page, win)
    page.add(group)
    fields = {}
    cfg = settings()
    for k, label in zip(
        defaults.keys(),
        [
            "API Base URL (HTTPS)",
            "モデル",
            "自動補完キー",
            "検証済み IBus client（カンマ区切り）",
            "手動AI変換",
            "確定後の自動補完",
            "待機時間 (ms)",
            "リクエスト上限 / 分",
            "AI変換の待ち時間を計測（文字列は保存しません）",
            "AI変換・精密変換に直前の確定文を最大80文字送信",
        ],
    ):
        if type(cfg[k]) is bool:
            row = Adw.SwitchRow(title=label, active=cfg[k])
        else:
            row = Adw.EntryRow(title=label, text=str(cfg[k]))
        fields[k] = row
        group.add(row)
    status = Gtk.Label(wrap=True)

    def apply(btn):
        d = {
            k: r.get_active() if isinstance(r, Adw.SwitchRow) else r.get_text().strip()
            for k, r in fields.items()
        }
        try:
            for k in ("delay", "rpm"):
                d[k] = max(1, int(d[k]))
            if (
                not d["base_url"].startswith("https://")
                or not Gtk.accelerator_parse(d["shortcut"])[0]
            ):
                raise ValueError
            items = editor.values(d["shortcut"])
            save(d)
            skills.save(items)
            load_limits()
            status.set_text("保存しました。次の入力欄で反映されます。")
        except ValueError as exc:
            status.set_text(str(exc) or "URL・キー・数値を確認してください")
        except OSError:
            status.set_text("設定を保存できませんでした")

    def test(btn):
        status.set_text("保存済みの送信先にテスト文を送信中")
        btn.set_sensitive(False)

        def finish(data):
            btn.set_sensitive(True)
            status.set_text(data.get("error", "接続成功"))

        send(dict(task="completion", context="こんにちは", test=True), finish)

    for title, fn in [("保存", apply), ("接続テスト（「こんにちは」を送信）", test)]:
        b = Gtk.Button(label=title)
        b.connect("clicked", fn)
        box.append(b)
    box.append(status)
    last = ""

    def include(btn):
        if not last:
            return
        values = allowed_clients(fields["clients"].get_text())
        if last not in values:
            values.append(last)
        fields["clients"].set_text(",".join(values))
        status.set_text("保存後、元の入力欄でもう一度自動補完キーを押してください")

    add.connect("clicked", include)

    def display(data):
        if "monthly" in data:
            total, details, cost, note = lines(data["monthly"])
            tokens.set_title(total)
            tokens.set_subtitle(details)
            price.set_title(cost)
            price.set_subtitle(note)
        else:
            tokens.set_title("利用量を取得できません")
            tokens.set_subtitle("予測サービスを再起動してください")
            price.set_title("定価相当額 未取得")
            price.set_subtitle("")
        if "error" in data:
            live.set_title("停止中")
            live.set_subtitle(data["error"])
            counts.set_subtitle("集計なし")
            return
        live.set_title(
            "通信中"
            if data["pending"]
            else "待機中"
            if data["key"]
            else "APIキー未設定"
        )
        s = data["stats"]
        live.set_subtitle(
            f"API {s.get('requests', 0)} 回 · 直近 {data.get('ms') or '—'} ms · エラー {s.get('errors', 0)} · 時間切れ {s.get('timeouts', 0)}"
        )
        counts.set_subtitle(
            f"AI変換採用 {s.get('inserted', 0)} / 提案 {s.get('generated', 0)} · 補完採用 {s.get('accepted', 0)} / 表示 {s.get('shown', 0)}"
        )

    def refresh():
        nonlocal last
        if not win.get_visible():
            return False
        last, message = detection()
        detection_row.set_title(GLib.markup_escape_text(message))
        add.set_sensitive(
            bool(last and last not in allowed_clients(fields["clients"].get_text()))
        )
        send({"status": True}, display)
        return True

    win.set_content(box)
    win.present()
    load_limits()
    GLib.timeout_add_seconds(300, load_limits)
    refresh()
    GLib.timeout_add(1200, refresh)


def main():
    app = Adw.Application(application_id="org.agentic.IME.Settings")
    app.connect("activate", activate)
    app.run(sys.argv)
