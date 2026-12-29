import json
import os
from pathlib import Path

import tomllib

root = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "agentic-ime"
sock = str(
    Path(os.getenv("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    / "agentic-ime-v2.sock"
)
defaults = dict(
    base_url="https://api.openai.com/v1",
    model="gpt-4.1-mini",
    shortcut="<Control><Alt>a",
    clients="",
    generation=True,
    completion=True,
    delay=180,
    rpm=30,
    timing=False,
    use_context=False,
    local_rank=False,
    local_model="nano",
    measure_local=True,
    tech_terms=True,
)


def settings():
    try:
        return defaults | tomllib.loads((root / "config.toml").read_text())
    except (OSError, ValueError):
        return defaults.copy()


def save(data):
    root.mkdir(parents=True, exist_ok=True)
    (root / "config.toml").write_text(
        "".join(f"{k} = {json.dumps(data[k], ensure_ascii=False)}\n" for k in defaults)
    )


MODES = {
    "smart": (
        "AI変換",
        "読みの意図を推測して自然な日本語の完成文にする。単語なら適切な正式表記だけ。挨拶の断片は自然に補う。",
    ),
    "precise": (
        "精密変換",
        "読みを忠実に漢字かな交じりに変換。語句や挨拶を補わず、文体を変えない。",
    ),
    "polite": ("丁寧な文章", "要点を保ち、簡潔で丁寧なビジネス文に整える。"),
    "english": ("英訳", "意味を保ち、自然な英語だけを返す。"),
    "tech": (
        "IT用語",
        "読みから製品名・技術用語の正確な大文字小文字の正式表記だけを返す。",
    ),
    "name": (
        "名前を推測",
        "説明に最も合う固有名詞ひとつだけを推測する。分からない場合は空文字。",
    ),
    "extend": (
        "続きを補う",
        "読みを自然な日本語に変換し、続きも短く補った一文を返す。",
    ),
}


def valid(q, a):
    if q["task"] == "generate":
        v = a["text"]
        if isinstance(v, str) and v.isprintable() and 0 < len(v.strip()) <= 300:
            return v.strip()
        raise ValueError
    if q["task"] == "rerank":
        r = a["ranking"]
        if (
            isinstance(r, list)
            and all(type(i) is int for i in r)
            and sorted(r) == list(range(len(q["candidates"])))
        ):
            return r
    else:
        v = a["completion"]
        if isinstance(v, str) and v.isprintable() and 0 < len(v.strip()) <= 30:
            return v.strip()
    raise ValueError


GO_URL = "https://opencode.ai/inference/go/openai/v1"
candidate_file = Path(sock + ".detection.json")


def token_available():
    return bool(
        os.getenv("AGENTIC_IME_API_KEY")
        or (
            settings()["base_url"].rstrip("/") == GO_URL
            and os.getenv("OPENCODE_API_KEY")
        )
    )


def allowed_clients(value):
    return [v.strip() for v in value.split(",") if v.strip() and v.strip() != "unknown"]


def detection():
    try:
        data = json.loads(candidate_file.read_text())
        return data["client"], data["message"]
    except (OSError, ValueError, KeyError, TypeError):
        return "", "入力欄で有効化キーを押して検出"
