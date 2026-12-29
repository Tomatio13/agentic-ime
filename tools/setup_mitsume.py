"""Build the pinned Mozkey CPU worker and verify Mitsume assets (Linux)."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / ".build"
MOZKEY = "a8b3c1b8f8da2aa7df9506ff98515e49453e33fe"


def checkout(path, repo, rev):
    def git(*args):
        subprocess.run(["git", *args], cwd=path, check=True)

    path.mkdir(parents=True, exist_ok=True)
    git("init", "-q")
    git("fetch", "--depth=1", f"https://github.com/{repo}.git", rev)
    git("checkout", "--detach", rev)


def download(name, rev, files):
    dest = ROOT / name
    dest.mkdir(exist_ok=True)
    for filename, digest in files.items():
        target = dest / filename
        if not target.exists():
            url = f"https://huggingface.co/sizumita/mitsume-v1-{name}/resolve/{rev}/{filename}"
            with (
                tempfile.NamedTemporaryFile(dir=dest, delete=False) as out,
                urllib.request.urlopen(url, timeout=120) as data,
            ):
                shutil.copyfileobj(data, out)
            Path(out.name).replace(target)
        with target.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected hash: {target}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--medium", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        checkout(work / "mozkey", "koyasi777/mozkey", MOZKEY)
        sys.path.insert(0, str(work / "mozkey/tools/mitsume"))
        import build_worker as b

        download("nano", b.NANO, b.NANO_FILES)
        if args.medium:
            download("medium", b.MEDIUM, b.MEDIUM_FILES)
        engine = work / "engine"
        checkout(engine, "sizumita/mitsume-engine", b.ENGINE)
        checkout(engine / "third_party/ggml", "ggml-org/ggml", b.GGML)
        b.prepare_source(engine, work, packed=False)
        env = dict(
            os.environ,
            CARGO_HOME=str(ROOT / "cargo"),
            CARGO_TARGET_DIR=str(work / "target"),
            MOZKEY_NANO_DIR=str(ROOT / "nano"),
        )
        if args.medium:
            env["MOZKEY_MEDIUM_DIR"] = str(ROOT / "medium")
        subprocess.run(
            [
                "cargo",
                "build",
                "--locked",
                "--release",
                "-p",
                "mitsume-ggml",
                "--bin",
                b.WORKER,
            ],
            cwd=work / "src",
            env=env,
            check=True,
        )
        (work / "target/release" / b.WORKER).replace(ROOT / b.WORKER)


if __name__ == "__main__":
    main()
