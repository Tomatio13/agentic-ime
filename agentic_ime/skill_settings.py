import uuid
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib
from agentic_ime import skills


class SkillSettings:
    def __init__(self, page, win):
        self.win = win
        self.rows = {}
        self.group = Adw.PreferencesGroup(
            title="Skills",
            description="実行時に選択した SKILL.md の本文と未確定文字を API に送信します。信頼できるファイルだけを登録してください。",
        )
        page.add(self.group)
        button = Gtk.Button(label="＋ Skill を追加")
        button.connect("clicked", self.pick)
        self.group.set_header_suffix(button)
        for item in skills.load():
            self.add(item)

    def pick(self, btn):
        chooser = Gtk.FileChooserNative.new(
            "SKILL.md を選択",
            self.win,
            Gtk.FileChooserAction.OPEN,
            "追加",
            "キャンセル",
        )
        f = Gtk.FileFilter()
        f.add_pattern("SKILL.md")
        chooser.add_filter(f)

        def chosen(dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                file = dialog.get_file()
                if file and file.get_path():
                    self.add(
                        dict(
                            id=uuid.uuid4().hex,
                            label=file.get_parent().get_basename(),
                            enabled=True,
                            path=file.get_path(),
                            format="draft",
                            shortcut="",
                        ),
                        True,
                    )
            dialog.destroy()
            self.chooser = None

        chooser.connect("response", chosen)
        self.chooser = chooser
        chooser.show()

    def add(self, item, expand=False):
        row = Adw.ExpanderRow(
            title=GLib.markup_escape_text(item["label"]),
            subtitle=GLib.markup_escape_text(item["path"]),
            show_enable_switch=True,
            enable_expansion=item["enabled"],
        )
        self.group.add(row)
        name = Adw.EntryRow(title="メニュー表示名", text=item["label"])
        name.connect(
            "changed", lambda w: row.set_title(GLib.markup_escape_text(w.get_text()))
        )
        path = Adw.EntryRow(title="SKILL.md のパス", text=item["path"])
        kind = Adw.ComboRow(
            title="出力形式",
            model=Gtk.StringList.new([v[0] for v in skills.formats.values()]),
            selected=list(skills.formats).index(item["format"]),
        )
        shortcut = Adw.EntryRow(title="ショートカット（任意）", text=item["shortcut"])
        remove = Gtk.Button(label="登録を解除")

        def drop(btn):
            self.group.remove(row)
            del self.rows[item["id"]]

        remove.connect("clicked", drop)
        for widget in (name, path, kind, shortcut, remove):
            row.add_row(widget)
        row.set_expanded(expand)
        self.rows[item["id"]] = (row, name, path, kind, shortcut)

    def values(self, activation):
        used = {
            Gtk.accelerator_parse(k)[1:]
            for k in (activation, "<Control>space", "<Control><Shift>space")
        }
        result = []
        for key, (row, name, path, kind, shortcut) in self.rows.items():
            item = dict(
                id=key,
                label=name.get_text().strip(),
                path=path.get_text().strip(),
                format=list(skills.formats)[kind.get_selected()],
                enabled=row.get_enable_expansion(),
                shortcut=shortcut.get_text().strip(),
            )
            if item["enabled"]:
                if not item["label"]:
                    raise ValueError("Skillの表示名を入力してください")
                try:
                    skills.body(item)
                except (ValueError, OSError):
                    raise ValueError("SKILL.md のパス・形式を確認してください")
                if item["shortcut"]:
                    ok, k, m = Gtk.accelerator_parse(item["shortcut"])
                    if not ok or not int(m) & 12 or int(m) & ~13 or (k, m) in used:
                        raise ValueError(
                            "Skillには重複しないCtrlまたはAlt付きキーを指定してください"
                        )
                    used.add((k, m))
            result.append(item)
        return result
