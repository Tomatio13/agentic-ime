"""Score only existing Mozc candidates with a loopback llama.cpp server."""


async def pick(client, port, context, rows):
    prompt = (
        "文脈に続く最も自然な変換候補を選び、番号1桁だけ答えてください。\n文脈："
        + context
        + "\n"
        + " ".join(f"{i}:{v}" for i, v in enumerate(rows))
    )
    res = await client.post(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        json=dict(
            model="lfm3",
            messages=[dict(role="user", content=prompt)],
            temperature=0,
            max_tokens=1,
            grammar="root ::= [0-" + str(len(rows) - 1) + "]",
        ),
    )
    res.raise_for_status()
    value = res.json()["choices"][0]["message"]["content"]
    if not isinstance(value, str) or value not in tuple(map(str, range(len(rows)))):
        raise ValueError("Invalid index")
    return int(value)
