"""Display a report from a private pipe without writing it to disk."""

import sys
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


def show(app):
    win = Gtk.ApplicationWindow(
        application=app,
        title="Agentic IME · Skill 評価",
        default_width=600,
        default_height=620,
    )
    view = Gtk.TextView(
        editable=False,
        wrap_mode=Gtk.WrapMode.WORD_CHAR,
        left_margin=24,
        right_margin=24,
        top_margin=24,
        bottom_margin=24,
        pixels_below_lines=5,
    )
    view.get_buffer().set_text(content)
    win.set_child(Gtk.ScrolledWindow(child=view))
    win.present()


if __name__ == "__main__":
    content = sys.stdin.buffer.read().decode()
    app = Gtk.Application()
    app.connect("activate", show)
    app.run()
