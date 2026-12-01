#!/usr/bin/env python3
"""The Creativity team's variety rules.

  python3 pipeline/creativity.py suggest 6
      formats from data/formats.json, least recently used first (according to data/log.jsonl)
  python3 pipeline/creativity.py check spec1.json spec2.json ...
      one spec per video, in posting order. Each spec needs "format": an id from data/formats.json,
      at least 3 scenes with movement, no format twice in a row, and no format twice in one batch
      unless the batch is larger than the catalogue. Exit 0 = pass.
"""
import json, math, os, sys
from collections import Counter

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
MOVES = {"count", "timer", "stamp"}


def formats():
    d = json.load(open(os.path.join(DATA, "formats.json"), encoding="utf-8"))
    return {f["id"]: f for f in d["formats"] if f.get("status") == "listo"}


def history():
    path = os.path.join(DATA, "log.jsonl")
    return [e["format"] for e in (json.loads(x) for x in open(path, encoding="utf-8") if x.strip()) if e.get("format")]


def suggest(n):
    all_f, used = formats(), history()
    last = {f: i for i, f in enumerate(used)}
    order = sorted(all_f, key=lambda f: last.get(f, -1))
    return [all_f[order[i % len(order)]] for i in range(n)]


def moves(scene):
    return bool(scene.get("enter") or scene.get("push") or any(e.get("fx") or e["t"] in MOVES for e in scene.get("draw", [])))


def check(specs, known, used):
    bad, picked = [], []
    for name, spec in specs:
        f = spec.get("format")
        if f not in known:
            bad.append(f"{name}: 'format' must be one of {', '.join(known)}")
            continue
        picked.append(f)
        n = sum(moves(s) for s in spec.get("scenes", []))
        if n < 3:
            bad.append(f"{name}: only {n} scenes have movement (enter, push, fx, count, timer or stamp), needs 3")
    chain = used[-1:] + picked
    for a, b in zip(chain, chain[1:]):
        if a == b:
            bad.append(f"format '{b}' is used twice in a row")
    limit = max(1, math.ceil(len(picked) / max(len(known), 1)))
    bad += [f"format '{f}' appears {n} times in this batch, maximum {limit}" for f, n in Counter(picked).items() if n > limit]
    return bad


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "check":
        problems = check([(p, json.load(open(p))) for p in sys.argv[2:]], formats(), history())
        print("CREATIVITY PASS" if not problems else "CREATIVITY FAIL\n- " + "\n- ".join(problems))
        sys.exit(1 if problems else 0)
    if len(sys.argv) >= 2 and sys.argv[1] == "suggest":
        for f in suggest(int(sys.argv[2]) if len(sys.argv) > 2 else 6):
            print(f"{f['id']}: {f['name']} - {f['how']} (para {f['for']})")
        sys.exit(0)
    sys.exit(__doc__)
