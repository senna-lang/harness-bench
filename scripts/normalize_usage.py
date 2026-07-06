#!/usr/bin/env python3
"""Normalize a harness's headless JSON output into the pack usage.json schema.

Usage: normalize_usage.py <harness> <raw_json_path> <out_usage_json> <model>

Handles known shapes (claude/codex/qwen) and best-effort scans opencode/pi.
Writes exact=false with a note when the usage object can't be found confidently.
"""
import json
import sys


def load_objs(path):
    """Return list of JSON objects: try whole-file JSON, else JSONL."""
    txt = open(path, encoding="utf-8", errors="replace").read().strip()
    if not txt:
        return []
    try:
        o = json.loads(txt)
        return o if isinstance(o, list) else [o]
    except json.JSONDecodeError:
        objs = []
        for line in txt.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                objs.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        return objs


def deep_find_usage(obj):
    """DFS for a dict that looks like a usage object; return (usage_dict, path)."""
    keys_in = {"input_tokens", "prompt_tokens", "inputTokens"}
    keys_out = {"output_tokens", "completion_tokens", "outputTokens"}
    found = []

    def walk(o, path):
        if isinstance(o, dict):
            has_in = keys_in & o.keys()
            has_out = keys_out & o.keys()
            if has_in and has_out:
                found.append((o, path))
            for k, v in o.items():
                walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")

    walk(obj, "$")
    return found


def pick_int(d, *names):
    for n in names:
        if n in d and isinstance(d[n], (int, float)):
            return int(d[n])
    return None


def extract(harness, objs):
    """Return (input, output, cached, reasoning, exact, note, raw_usage)."""
    if not objs:
        return None, None, None, None, False, "empty output", None

    if harness == "claude":
        # single result object with top-level 'usage'
        for o in objs:
            u = o.get("usage")
            if isinstance(u, dict) and "input_tokens" in u:
                return (u["input_tokens"], u.get("output_tokens"),
                        u.get("cache_read_input_tokens", 0), 0, True, "claude usage", u)

    if harness == "codex":
        # JSONL; last turn.completed.usage
        usage = None
        for o in objs:
            if o.get("type") == "turn.completed" and isinstance(o.get("usage"), dict):
                usage = o["usage"]
        if usage:
            return (usage.get("input_tokens"), usage.get("output_tokens"),
                    usage.get("cached_input_tokens", 0),
                    usage.get("reasoning_output_tokens", 0), True, "codex turn.completed.usage", usage)

    if harness == "qwen":
        # look for result.usage or a final 'usage'
        for o in reversed(objs):
            r = o.get("result") if isinstance(o.get("result"), dict) else None
            u = (r or {}).get("usage") or o.get("usage")
            if isinstance(u, dict):
                return (pick_int(u, "input_tokens", "prompt_tokens", "inputTokens"),
                        pick_int(u, "output_tokens", "completion_tokens", "outputTokens"),
                        pick_int(u, "cached_input_tokens", "cache_read_input_tokens") or 0,
                        pick_int(u, "reasoning_output_tokens") or 0, True, "qwen usage", u)

    if harness == "opencode":
        # JSONL step_finish events carry part.tokens{input,output,...}. input is the
        # cumulative context resent each call, output is that call's generation —
        # summing both across steps matches actual tokens billed across the run.
        ins, outs, reas = [], [], []
        for o in objs:
            tok = (o.get("part") or {}).get("tokens")
            if isinstance(tok, dict) and "input" in tok and "output" in tok:
                ins.append(tok["input"]); outs.append(tok["output"]); reas.append(tok.get("reasoning") or 0)
        if ins:
            return (sum(ins), sum(outs), 0, sum(reas), True,
                    f"opencode part.tokens summed across {len(ins)} steps", {"n_steps": len(ins)})

    if harness == "pi":
        # Final JSONL line is {"type":..., "messages":[...]}; each assistant message
        # carries usage{input,output,...} with the same cumulative-input/per-turn-output
        # shape as opencode, so sum both across turns.
        ins, outs = [], []
        for o in objs:
            msgs = o.get("messages")
            if isinstance(msgs, list):
                for m in msgs:
                    u = m.get("usage") if isinstance(m, dict) else None
                    if isinstance(u, dict) and "input" in u and "output" in u:
                        ins.append(u["input"]); outs.append(u["output"])
        if ins:
            return (sum(ins), sum(outs), 0, 0, True,
                    f"pi messages[].usage summed across {len(ins)} turns", {"n_turns": len(ins)})

    # fallback: deep scan, take the last usage-like dict and sum if multiple
    hits = []
    for o in objs:
        hits += deep_find_usage(o)
    if hits:
        # If many per-message usages, sum them; if one aggregate, use last.
        ins = [pick_int(u, "input_tokens", "prompt_tokens", "inputTokens") for u, _ in hits]
        outs = [pick_int(u, "output_tokens", "completion_tokens", "outputTokens") for u, _ in hits]
        ins = [x for x in ins if x is not None]
        outs = [x for x in outs if x is not None]
        last_u, last_path = hits[-1]
        note = f"{harness} deep-scan: {len(hits)} usage-like dicts at e.g. {last_path}; VERIFY sum-vs-last"
        # heuristic: if >1, sum (per-turn); else single
        i = sum(ins) if len(ins) > 1 else (ins[0] if ins else None)
        o = sum(outs) if len(outs) > 1 else (outs[0] if outs else None)
        return i, o, 0, 0, False, note, last_u

    return None, None, None, None, False, f"{harness}: no usage found", None


def main():
    harness, raw_path, out_path, model = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    objs = load_objs(raw_path)
    i, o, cached, reasoning, exact, note, raw_u = extract(harness, objs)
    rec = {
        "schema_version": 1,
        "harness": harness,
        "model": model,
        "source": "cli_json",
        "exact": bool(exact),
        "input_tokens": i,
        "output_tokens": o,
        "total_tokens": (i + o) if (i is not None and o is not None) else None,
        "cached_input_tokens": cached,
        "reasoning_output_tokens": reasoning,
        "raw_usage": raw_u,
        "notes": note,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2)
        f.write("\n")
    print(f"{harness}: input={i} output={o} exact={exact} :: {note}")


if __name__ == "__main__":
    main()
