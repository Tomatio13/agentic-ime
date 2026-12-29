"""Local checks for outgoing text and literal values in conversion previews."""

import re
from collections import Counter

_SECRET = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|https?://[^/\s@]+:[^/\s@]+@"
    r"|Bearer\s+\S+|(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[a-z0-9_-]{12,}"
    r"|AKIA[A-Z0-9]{16}|(?:api[_-]?key|password|access[_-]?token|secret)\b[\"']?\s*[:=]\s*\S+",
    re.I,
)
_LITERAL = re.compile(
    r"https?://[a-zA-Z0-9./?%_=&+#:@~-]+|[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)+"
    r"|[A-Za-z][A-Za-z0-9_-]*|\d+(?:[.,]\d+)*|[\U0001F000-\U0001FAFF\u2600-\u27bf\ufe0f\u200d]"
)


def sensitive(text):
    return bool(_SECRET.search(text))


def preserves(source, result):
    def literals(text):
        return Counter(
            token
            for token in _LITERAL.findall(text)
            if not token.isascii()
            or not token.isalpha()
            or (len(token) > 1 and not token.islower())
        )

    before, after = literals(source), literals(result)
    return before <= after and all(
        after[t] == before[t] for t in after if any(c.isdecimal() for c in t)
    )
