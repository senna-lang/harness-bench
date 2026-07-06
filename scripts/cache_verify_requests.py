#!/usr/bin/env python3
"""llama-server に同一プレフィックス(claude実測system prompt)で2ターン連続リクエストを送り、
turn2 の prompt 処理時間(timings.prompt_ms 等)を記録する。cache on/off 比較用。"""
import json
import sys
import time
import urllib.request


def call(url: str, messages: list) -> dict:
    body = json.dumps(
        {"model": "bench", "messages": messages, "max_tokens": 64, "temperature": 0}
    ).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read())
    wall = time.time() - t0
    return {
        "wall_s": wall,
        "timings": data.get("timings", {}),
        "usage": data.get("usage", {}),
        "content": data["choices"][0]["message"]["content"][:200],
    }


def main() -> None:
    prefix_file, mode, port, out_file = sys.argv[1:5]
    prefix = open(prefix_file, encoding="utf-8").read()
    url = f"http://127.0.0.1:{port}/v1/chat/completions"

    messages = [
        {"role": "system", "content": prefix},
        {
            "role": "user",
            "content": "List the files in the current directory using a shell command.",
        },
    ]
    r1 = call(url, messages)
    messages.append({"role": "assistant", "content": r1["content"]})
    messages.append(
        {"role": "user", "content": "Now show me the current git log in one-line format."}
    )
    r2 = call(url, messages)

    result = {"mode": mode, "prefix_chars": len(prefix), "turn1": r1, "turn2": r2}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
