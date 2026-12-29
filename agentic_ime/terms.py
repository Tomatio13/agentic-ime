"""Exact readings only. Never modify the user's Mozc dictionary."""

from protocol.candidates_pb2 import USER_DICTIONARY

TECH = {
    "くーばねてす": "Kubernetes",
    "くばねてす": "Kubernetes",
    "くーばねてぃす": "Kubernetes",
    "ぽすぐれ": "PostgreSQL",
    "ぽすとぐれす": "PostgreSQL",
    "ぽすとぐれすきゅーえる": "PostgreSQL",
    "ぎっとはぶ": "GitHub",
    "ぎっとらぶ": "GitLab",
    "たいぷすくりぷと": "TypeScript",
    "じゃばすくりぷと": "JavaScript",
    "ぱいそん": "Python",
    "どっかー": "Docker",
    "りなっくす": "Linux",
    "うぶんつ": "Ubuntu",
    "まいえすきゅーえる": "MySQL",
    "れでぃす": "Redis",
    "のーどじぇいえす": "Node.js",
    "ねくすとじぇいえす": "Next.js",
    "びじゅあるすたじおこーど": "Visual Studio Code",
    "ぶいえすこーど": "VS Code",
    "ちゃっとじーぴーてぃー": "ChatGPT",
    "おーぷんえーあい": "OpenAI",
    "あんそろぴっく": "Anthropic",
    "ふぁすとえーぴーあい": "FastAPI",
    "まーくだうん": "Markdown",
    "ぷるりくえすと": "Pull Request",
    "ぎっとはぶあくしょんず": "GitHub Actions",
}


def registered(rows):
    return next(
        (i for i, row in enumerate(rows) if USER_DICTIONARY in row.attributes), None
    )
