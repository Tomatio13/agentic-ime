#!/usr/bin/env python3
import os
import sys
from pathlib import Path

# Bootstrap before importing GTK or the generated Mozc bindings.
if __name__ == "__main__":
    venv = Path(__file__).resolve().parent / ".venv"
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
