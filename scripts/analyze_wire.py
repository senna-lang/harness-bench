#!/usr/bin/env python3
"""Split each captured (keep-alive) connection's raw byte stream into individual
HTTP/1.1 requests, then summarize system-prompt size / tool-schema size per request."""
import glob, json, os, sys

DIR = sys.argv[1] if len(sys.argv) > 1 else "."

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
                    p += 2  # trailing CRLF after last chunk
                    break
                body += raw[p:p+size]
                p += size + 2  # skip chunk data + trailing CRLF
            msgs.append((reqline, headers, bytes(body)))
            pos = p
        else:
            cl = int(headers.get("content-length", "0") or "0")
            body = raw[body_start:body_start+cl]
            msgs.append((reqline, headers, body))
            pos = body_start + cl
    return msgs

def extract_system_tools(j):
    system_text = None
    if "system" in j:
        s = j["system"]
        if isinstance(s, str):
            system_text = s
        elif isinstance(s, list):
            system_text = "\n".join(b.get("text", "") for b in s if isinstance(b, dict))
    if system_text is None and "instructions" in j:
        instr = j["instructions"]
        system_text = instr if isinstance(instr, str) else json.dumps(instr)
    if system_text is None and "messages" in j:
        for m in j["messages"]:
            if m.get("role") == "system":
                c = m.get("content")
                if isinstance(c, str):
                    system_text = c
                elif isinstance(c, list):
                    system_text = "\n".join(p.get("text", "") for p in c if isinstance(p, dict))
                break
    tools = j.get("tools", [])
    tool_names = []
    for t in tools:
        name = t.get("name") or (t.get("function") or {}).get("name")
        tool_names.append(name)
    n_msgs = len(j.get("messages", [])) if "messages" in j else (len(j.get("input", [])) if "input" in j else None)
    return {
        "system_chars": len(system_text) if system_text else 0,
        "n_tools": len(tools),
        "tools_json_chars": len(json.dumps(tools)) if tools else 0,
        "tool_names": tool_names,
        "n_messages": n_msgs,
        "model": j.get("model"),
    }

files = sorted(glob.glob(os.path.join(DIR, "*.req.raw")))
by_harness = {}
for f in files:
    harness = os.path.basename(f).split(".")[0]
    with open(f, "rb") as fh:
        raw = fh.read()
    msgs = split_http_messages(raw)
    for reqline, headers, body in msgs:
        entry = {"file": os.path.basename(f), "reqline": reqline, "body_len": len(body)}
        if body:
            try:
                j = json.loads(body)
                entry.update(extract_system_tools(j))
                entry["json"] = True
            except Exception as e:
                entry["json"] = False
                entry["err"] = str(e)
        by_harness.setdefault(harness, []).append(entry)

for h, entries in by_harness.items():
    print(f"\n########## {h} ({len(entries)} HTTP messages across all connections) ##########")
    for e in entries:
        if e["reqline"].startswith(("GET", "HEAD")):
            continue
        line = f"  {e['file']:22s} {e['reqline']:32s} body={e['body_len']:>8}"
        if e.get("json"):
            line += f"  system_chars={e['system_chars']:>6}  n_tools={e['n_tools']:>3}  tools_json_chars={e['tools_json_chars']:>8}  n_msgs={e['n_messages']}"
        print(line)
