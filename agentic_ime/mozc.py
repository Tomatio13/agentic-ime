__all__ = ["C", "I", "K", "Session"]
import os
import socket
import struct
import subprocess
import time
from pathlib import Path

from ipc.ipc_pb2 import IPCPathInfo
from protocol.commands_pb2 import HIRAGANA, Output
from protocol.commands_pb2 import Input as I
from protocol.commands_pb2 import KeyEvent as K
from protocol.commands_pb2 import SessionCommand as C


class Session:
    def __init__(self):
        self.id = 0
        try:
            self.open()
        except OSError:
            self.process = subprocess.Popen(
                ["/usr/lib/mozc/mozc_server"], stderr=subprocess.DEVNULL
            )
            for _ in range(40):
                time.sleep(0.05)
                try:
                    self.open()
                    break
                except OSError:
                    pass
            else:
                raise RuntimeError("Mozc unavailable")

    def open(self):
        self.id = self.call(I.CREATE_SESSION).id
        self.command(C.TURN_ON_IME, composition_mode=HIRAGANA)

    def call(self, t, **kw):
        base = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "mozc"
        info = IPCPathInfo.FromString((base / ".session.ipc").read_bytes())
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(0.4)
            s.connect("\0tmp/.mozc." + info.key + ".session")
            if (
                struct.unpack(
                    "3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                )[1]
                != os.getuid()
            ):
                raise PermissionError
            s.sendall(I(type=t, id=self.id, **kw).SerializeToString())
            s.shutdown(socket.SHUT_WR)
            return Output.FromString(s.makefile("rb").read())

    def command(self, t, **kw):
        return self.call(I.SEND_COMMAND, command=C(type=t, **kw))

    def key(self, k):
        return self.call(I.SEND_KEY, key=k)
