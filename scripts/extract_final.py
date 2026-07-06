#!/usr/bin/env python3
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
    """Return (concatenated non-conversational instruction text, tool list) covering
    Anthropic /v1/messages, OpenAI /v1/chat/completions, and OpenAI /v1/responses shapes."""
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

def tool_summary(tools):
    out = []
    for t in tools:
        if "function" in t:  # OpenAI-style {"type":"function","function":{...}}
            f = t["function"]
            name = f.get("name")
            desc = f.get("description", "")
            params = f.get("parameters", {})
        else:  # Anthropic-style {"name":...,"description":...,"input_schema":...}
            name = t.get("name")
            desc = t.get("description", "")
            params = t.get("input_schema", t.get("parameters", {}))
        props = list((params or {}).get("properties", {}).keys()) if isinstance(params, dict) else []
        out.append({"name": name, "desc_chars": len(desc or ""), "params": props, "schema_chars": len(json.dumps(params))})
    return out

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
            continue  # skip non-tool-bearing calls (e.g. opencode's title-generator mini-call)
        n_msgs = len(j.get("messages", j.get("input", [])))
        files_by_harness.setdefault(harness, []).append({
            "n_msgs": n_msgs, "text": text, "tools": tools, "body_len": len(body),
        })

print(f"{'harness':10} {'api_first_turn_n_msgs':>22} {'instr_chars':>12} {'n_tools':>8} {'tools_schema_chars':>19} {'total_body':>12}")
summary = {}
for h, entries in files_by_harness.items():
    first = min(entries, key=lambda e: e["n_msgs"])
    ts = tool_summary(first["tools"])
    tool_schema_chars = sum(t["schema_chars"] + t["desc_chars"] + len(t["name"] or "") for t in ts)
    print(f"{h:10} {first['n_msgs']:>22} {len(first['text']):>12} {len(ts):>8} {tool_schema_chars:>19} {first['body_len']:>12}")
    summary[h] = {"n_msgs": first["n_msgs"], "instr_chars": len(first["text"]), "tools": ts, "body_len": first["body_len"]}
    with open(os.path.join(OUTDIR, f"{h}.instructions.txt"), "w") as out:
        out.write(first["text"])
    with open(os.path.join(OUTDIR, f"{h}.tools.json"), "w") as out:
        json.dump(ts, out, indent=2, ensure_ascii=False)

with open(os.path.join(OUTDIR, "summary.json"), "w") as out:
    json.dump(summary, out, indent=2, ensure_ascii=False)

print("\nTool names per harness:")
for h, entries in files_by_harness.items():
    first = min(entries, key=lambda e: e["n_msgs"])
    names = [t.get("name") or (t.get("function") or {}).get("name") for t in first["tools"]]
    print(f"  {h}: {names}")
