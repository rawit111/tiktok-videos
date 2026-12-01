#!/usr/bin/env python3
"""Donna, the archivist: every TikTok made so far, ranked by results.

Usage: python3 pipeline/donna.py BUFFER.json [MORE.json ...]
BUFFER.json = saved output of Buffer list_posts with includeMetrics true (pass every page).
Reads data/log.jsonl and, if present, data/donna_notes.json {"date","notes":[...]}.
Writes data/archive.json and data/DONNA.md and prints the report.
A post is "judged" when it is 48+ hours old and has views; newer ones wait.
"""
import datetime as dt, json, os, sys
from statistics import median
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
NY = ZoneInfo("America/New_York")


def nodes(path):
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, list) and d and "text" in d[0]:
        d = json.loads(d[0]["text"])
    return [e["node"] for e in d["edges"]]


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def pct(a, b):
    return round(100 * a / b, 1) if b and a is not None else None


def med(rows, key):
    v = [r[key] for r in rows if r.get(key) is not None]
    return round(median(v), 1) if v else None


def build(posts, log, now):
    items = []
    for n in posts:
        if n.get("status") != "sent":
            continue
        m = {x["type"]: x["value"] for x in n.get("metrics") or []}
        video = ((n.get("assets") or [{}])[0] or {}).get("video") or {}
        secs = round(video["durationMs"] / 1000, 1) if video.get("durationMs") else None
        sent = when(n.get("sentAt") or n["dueAt"])
        entry = log.get(n["id"], {})
        text = n.get("text") or ""
        title = text.split("#")[0].strip()
        if len(title) > 30 or not title:
            title = (entry.get("topic") or title or "sin título")[:30]
        views, watch = m.get("views"), m.get("averageTimeWatched")
        judged = bool(views) and now - sent >= dt.timedelta(hours=48)
        items.append({
            "id": n["id"], "title": title.upper(), "date": sent.astimezone(NY).isoformat(timespec="minutes"),
            "seconds": secs, "views": views, "likes": m.get("reactions"), "comments": m.get("comments"),
            "shares": m.get("shares"), "like_pct": pct(m.get("reactions"), views),
            "watched_pct": pct(watch, secs) if watch else None,
            "tags": sorted({w.lower() for w in text.split() if w.startswith("#")}),
            "topic": entry.get("topic"), "hook": entry.get("hook"), "angle": entry.get("angle"), "format": entry.get("format"),
            "status": "judged" if judged else "waiting"})
    items.sort(key=lambda r: (r["status"] != "judged", -(r["views"] or 0), r["date"]))
    judged = [r for r in items if r["status"] == "judged"]
    for i, r in enumerate(judged):
        r["rank"] = i + 1
    mid = {k: med(judged, k) for k in ("views", "like_pct", "watched_pct")}
    models = [dict(r, why="de los que más vistas tienen") for r in judged[:3]]
    taken = {r["id"] for r in models}
    holders = [r for r in judged if r["id"] not in taken and r["watched_pct"] is not None and r["views"] >= (mid["views"] or 0)]
    models += [dict(r, why="de los que más retienen (con vistas sobre la mediana)")
               for r in sorted(holders, key=lambda r: -r["watched_pct"])[:2]]

    def group(name, pick):
        buckets = {}
        for r in judged:
            for k in pick(r):
                buckets.setdefault(k, []).append(r)
        rows = [{"label": k, "n": len(v), "views": med(v, "views"), "like_pct": med(v, "like_pct"),
                 "watched_pct": med(v, "watched_pct")} for k, v in buckets.items() if len(v) >= 3]
        return {"name": name, "rows": sorted(rows, key=lambda x: -x["views"])}

    def length(r):
        s = r["seconds"]
        return [] if s is None else ["hasta 25 s" if s <= 25 else "26 a 35 s" if s <= 35 else "más de 35 s"]

    def slot(r):
        h = when(r["date"]).hour
        return ["mañana (5-11)" if 5 <= h < 11 else "mediodía (11-15)" if h < 15 and h >= 11
                else "tarde (15-20)" if 15 <= h < 20 else "noche (20-5)"]

    return {"judged": len(judged), "waiting": len(items) - len(judged), "median": mid, "models": models,
            "groups": [g for g in (group("Duración", length), group("Hora (NY)", slot), group("Formato", lambda r: [r["format"]] if r["format"] else []),
                                    group("Hashtag", lambda r: r["tags"])) if g["rows"]],
            "items": items[:100]}


def report(a):
    f = lambda v, s="": "—" if v is None else f"{v:g}{s}"
    out = ["# Donna - archivo de TikToks", "",
           f"Actualizado {a['updated']}. Datos de Buffer leídos de TikTok: {a['metrics_at']}.",
           f"{a['judged']} videos juzgados (48 h o más), {a['waiting']} esperando.",
           f"Medianas: {f(a['median']['views'])} vistas, {f(a['median']['like_pct'], '%')} likes por vista, "
           f"{f(a['median']['watched_pct'], '%')} del video visto en promedio.", "", "## Modelos para los próximos"]
    out += [f"- {r['title']}: {f(r['views'])} vistas, {f(r['like_pct'], '%')} likes, {f(r['watched_pct'], '%')} visto, "
            f"{f(r['seconds'], ' s')} - {r['why']}" for r in a["models"]]
    if a["notes"]:
        out += ["", f"## Notas de Donna ({a['notes_date']})"] + [f"- {n}" for n in a["notes"]]
    for g in a["groups"]:
        out += ["", f"## {g['name']} (medianas, grupos de 3 o más)"]
        out += [f"- {r['label']}: n={r['n']}, {f(r['views'])} vistas, {f(r['like_pct'], '%')} likes, "
                f"{f(r['watched_pct'], '%')} visto" for r in g["rows"]]
    out += ["", "## Todos, por vistas"]
    out += [f"- {r.get('rank', 'espera')} | {r['date'][:10]} | {r['title']} | {f(r['views'])} vistas | "
            f"{f(r['likes'])} likes | {f(r['watched_pct'], '%')} visto" for r in a["items"]]
    return "\n".join(out) + "\n"


def main(paths):
    posts = {n["id"]: n for p in paths for n in nodes(p)}
    log = {}
    for line in open(os.path.join(DATA, "log.jsonl"), encoding="utf-8"):
        if line.strip():
            e = json.loads(line)
            if e.get("buffer_id"):
                log[e["buffer_id"]] = e
    now = dt.datetime.now(dt.timezone.utc)
    a = build(posts.values(), log, now)
    stamps = [when(n["metricsUpdatedAt"]) for n in posts.values()
              if n.get("metricsUpdatedAt") and any(x["type"] == "views" and x["value"] for x in n.get("metrics") or [])]
    notes_path = os.path.join(DATA, "donna_notes.json")
    notes = json.load(open(notes_path, encoding="utf-8")) if os.path.exists(notes_path) else {}
    a.update(updated=now.astimezone(NY).isoformat(timespec="seconds"),
             metrics_at=max(stamps).astimezone(NY).isoformat(timespec="minutes") if stamps else None,
             notes=notes.get("notes", []), notes_date=notes.get("date"))
    json.dump(a, open(os.path.join(DATA, "archive.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    text = report(a)
    open(os.path.join(DATA, "DONNA.md"), "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
