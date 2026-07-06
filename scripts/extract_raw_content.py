#!/usr/bin/env python3
"""wire-captureのraw HTTPリクエストから、各harnessの初回ターンの
system prompt全文とtool定義全文(name/description/schema)を無加工で書き出す。
extract_final.py(文字数サマリのみ)を補完し、記事に生テキストを引用するための素材を作る。
"""
import glob, json, os, sys

DIR = sys.argv[1]
OUTDIR = sys.argv[2]
os.makedirs(OUTDIR, exist_ok=True)


def split_http_messages(raw):
    msgs = []
    pos = 0
    n = len(raw)
    while pos < n:
        sep = raw.find(b"\r\n\r\n", pos)
        if sep == -1:
            break
        head = raw[pos:sep].decode("utf-8", "replace")
        lines = head.split("\r\n")
        reqline = lines[0]
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        body_start = sep + 4
        te = headers.get("transfer-encoding", "")
        if "chunked" in te.lower():
            body = bytearray()
            p = body_start
            while True:
                csep = raw.find(b"\r\n", p)
                if csep == -1:
                    break
                size_line = raw[p:csep].split(b";")[0].strip()
                try:
                    size = int(size_line, 16)
                except ValueError:
                    break
                p = csep + 2
                if size == 0:
                    p += 2
                    break
                body += raw[p:p + size]
                p += size + 2
            msgs.append((reqline, headers, bytes(body)))
            pos = p
        else:
            cl = int(headers.get("content-length", "0") or "0")
            body = raw[body_start:body_start + cl]
            msgs.append((reqline, headers, body))
            pos = body_start + cl
    return msgs


def all_text_and_tools(j):
    texts = []
    if "system" in j:
        s = j["system"]
        if isinstance(s, str):
            texts.append(s)
        elif isinstance(s, list):
            texts.extend(b.get("text", "") for b in s if isinstance(b, dict))
    if "instructions" in j and j["instructions"]:
        instr = j["instructions"]
        texts.append(instr if isinstance(instr, str) else json.dumps(instr))
    if "messages" in j:
        for m in j["messages"]:
            if m.get("role") == "system":
                c = m.get("content")
                if isinstance(c, str):
                    texts.append(c)
                elif isinstance(c, list):
                    texts.extend(p.get("text", "") for p in c if isinstance(p, dict))
    if "input" in j:
        for item in j["input"]:
            if isinstance(item, dict) and item.get("role") in ("developer", "system"):
                for c in item.get("content", []):
                    if isinstance(c, dict) and "text" in c:
                        texts.append(c["text"])
    tools = j.get("tools", [])
    return "\n\n---\n\n".join(texts), tools


def normalize_tool(t):
    """OpenAI({"function":{...}}) / Anthropic({"name":...,"input_schema":...})の
    どちらでも {name, description, parameters} の共通形に正規化する(値は無加工)。
    OpenAI Responses APIの`type:"namespace"`(サブtoolをネストして持つ、例: codexの
    multi_agent_v1)や`type:"web_search"`のような組み込みtool(name/parameters自体を
    持たない)は、取りこぼさず素の値を残すため、raw object全体をparametersに入れる。"""
    if "function" in t:
        f = t["function"]
        return {
            "name": f.get("name"),
            "description": f.get("description", ""),
            "parameters": f.get("parameters", {}),
        }
    if "name" in t and ("input_schema" in t or "parameters" in t):
        return {
            "name": t.get("name"),
            "description": t.get("description", ""),
            "parameters": t.get("input_schema", t.get("parameters", {})),
        }
    # namespace型(ネストしたtools)・web_search等の組み込みtool: raw構造をそのまま保持
    return {
        "name": t.get("name") or t.get("type"),
        "description": t.get("description", ""),
        "parameters": t,
    }


files_by_harness = {}
for f in sorted(glob.glob(os.path.join(DIR, "*.req.raw"))):
    harness = os.path.basename(f).split(".")[0]
    if harness == "smoketest":
        continue
    with open(f, "rb") as fh:
        raw = fh.read()
    msgs = split_http_messages(raw)
    for reqline, headers, body in msgs:
        if not body or reqline.startswith(("GET", "HEAD")):
            continue
        try:
            j = json.loads(body)
        except Exception:
            continue
        if "/v1/" not in reqline:
            continue
        text, tools = all_text_and_tools(j)
        if not tools:
            continue
        n_msgs = len(j.get("messages", j.get("input", [])))
        files_by_harness.setdefault(harness, []).append({
            "n_msgs": n_msgs, "text": text, "tools": tools, "body_len": len(body),
        })

for h, entries in files_by_harness.items():
    # 初回ターン(n_msgs最小)の中に、本体エージェントとは別に軽量サブエージェント/補助callが
    # 混じることがある(opencodeのfile-search subagent等)。同点なら tool数が多い方を本体とみなす。
    min_n = min(e["n_msgs"] for e in entries)
    candidates = [e for e in entries if e["n_msgs"] == min_n]
    first = max(candidates, key=lambda e: len(e["tools"]))
    hdir = os.path.join(OUTDIR, h)
    os.makedirs(hdir, exist_ok=True)

    with open(os.path.join(hdir, "system-prompt.txt"), "w") as out:
        out.write(first["text"])

    tools_full = [normalize_tool(t) for t in first["tools"]]
    with open(os.path.join(hdir, "tools.full.json"), "w") as out:
        json.dump(tools_full, out, indent=2, ensure_ascii=False)

    # 記事に貼りやすい、tool毎に区切ったプレーンテキスト版も生成
    lines = []
    for t in tools_full:
        lines.append(f"## {t['name']}\n")
        lines.append("### description\n")
        lines.append(t["description"] or "(empty)")
        lines.append("\n### parameters (JSON schema)\n")
        lines.append(json.dumps(t["parameters"], indent=2, ensure_ascii=False))
        lines.append("\n")
    with open(os.path.join(hdir, "tools.full.txt"), "w") as out:
        out.write("\n".join(lines))

    print(f"{h}: system-prompt {len(first['text'])} chars, {len(tools_full)} tools -> {hdir}")
