#!/usr/bin/env python3
import os
import sys
from pathlib import Path

# Bootstrap before importing GTK or the generated Mozc bindings.
if __name__ == "__main__":
    venv = Path(__file__).resolve().parent / ".venv"
    if sys.argv[1:] == ["--desktop"]:
        # Use the graphical session without importing terminal credentials.
        import subprocess

        runtime = Path("/run/user") / str(os.getuid())
        if not (runtime / "bus").is_socket():
            sys.exit("デスクトップのユーザーバスに接続できません。")
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(runtime)
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
        command = [
            "systemd-run",
            "--user",
            "--collect",
            "--property=Type=exec",
            str(venv / "bin/python"),
            str(Path(__file__).resolve()),
        ]
        raise SystemExit(subprocess.run(command, env=env).returncode)

    if Path(sys.prefix) != venv:
        python = venv / "bin" / "python"
        if not python.is_file() or not (venv / "pyvenv.cfg").is_file():
            sys.exit(
                "専用の Python 環境がありません。プロジェクト内で bash setup.sh を実行してください。"
            )
        os.execv(python, [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])

from agentic_ime.preferences import main

if __name__ == "__main__":
    main()
