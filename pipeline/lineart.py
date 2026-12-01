#!/usr/bin/env python3
"""White line-art vertical video renderer: JSON spec in, 1080x1920 mp4 out.

Usage:
  python3 lineart.py spec.json out.mp4
  python3 lineart.py spec.json sheet.png --preview   # one still per scene, tiled

Spec:
  {"scenes": [{"cap": "caption", "say": "spoken text", "min": 1.5, "draw": [element, ...]}]}

Edit formats (see data/formats.json):
  Scene: "enter": "punch" | "shake" | "flash" | "slide" | "glitch"  (short effect when the scene starts)
         "push": true   (slow camera push-in on the drawing for the whole scene)
  Element: "fx": "pop" | "slam" | "slide" | "shake" | "pulse" | "blink"; "fx": "type" on text (typewriter).
           "side": "left" | "right" for fx slide.
  {"t":"count","from":0,"to":50,"fmt":"${:,.0f}","x":540,"y":700,"size":220}   number that counts
  {"t":"stamp","s":"MYTH","x":540,"y":760,"size":150}          boxed word, slams in
  {"t":"cross","c":[x,y],"r":90}   {"t":"check","c":[x,y],"r":90}
  {"t":"timer","c":[x,y],"r":150,"secs":3}                     visible countdown

Canvas is 1080x1920. Keep drawings inside x 80-960, y 300-1300. Captions are placed at y 1390+.
Every element accepts "at" (start, seconds), "dur" (draw-on time) and "alpha".
  {"t":"text","s":"-50%","x":540,"y":520,"size":200}          x,y = centre, baseline
  {"t":"line","pts":[[x,y],...],"w":7,"dash":[18,18]}
  {"t":"arrow","pts":[[x,y],...],"w":6}                       head at the last point
  {"t":"rect","box":[x0,y0,x1,y1],"hatch":true}
  {"t":"circle","c":[x,y],"r":150,"w":7}
  {"t":"candles","box":[x0,y0,x1,y1],"data":[[o,h,l,c],...]}  hollow = up, solid = down
  {"t":"bar","x0":390,"x1":690,"base":1220,"top":560,"from":0,"to":500,"max":1000,"fmt":"${:,.0f}"}
"""
import json, os, subprocess, sys, tempfile, urllib.request
import cairo, numpy as np, soundfile as sf

W, H, FPS = 1080, 1920, 30
MODELS = os.environ.get("KOKORO_DIR", "/home/claude/models")
BASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
WARNINGS = set()
FX = {None, "pop", "slam", "slide", "shake", "pulse", "blink", "type"}
ENTERS = {None, "punch", "shake", "flash", "slide", "glitch"}

def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3

def set_font(c, size):
    c.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(size)

def text(c, s, x, y, size, alpha=1.0):
    set_font(c, size)
    e = c.text_extents(s)
    left = x - e.width / 2
    if left < 20 or left + e.width > W - 20 or y - size < 100 or y > H - 200:
        WARNINGS.add(f"text outside safe area: {s!r}")
    c.set_source_rgba(1, 1, 1, alpha)
    c.move_to(left - e.x_bearing, y)
    c.show_text(s)
    c.new_path()

def line(c, pts, p=1.0, width=7, dash=None, alpha=1.0):
    if p <= 0:
        return
    seg = [np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    left = sum(seg) * min(1.0, p)
    c.set_source_rgba(1, 1, 1, alpha)
    c.set_line_width(width)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_dash(dash or [])
    c.move_to(*pts[0])
    for a, b, s in zip(pts, pts[1:], seg):
        if left >= s:
            c.line_to(*b)
            left -= s
        else:
            f = left / s if s else 0
            c.line_to(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            break
    c.stroke()
    c.set_dash([])

def rect(c, box, p=1.0, hatch=False, width=7, alpha=1.0, dash=None):
    x0, y0, x1, y1 = box
    if hatch and p > 0:
        c.save()
        c.rectangle(x0, y0, x1 - x0, y1 - y0)
        c.clip()
        for k in range(int(x0 - (y1 - y0)), int(x1), 34):
            line(c, [(k, y1), (k + (y1 - y0), y0)], width=3, alpha=0.35 * alpha * p)
        c.restore()
    line(c, [(x0, y1), (x0, y0), (x1, y0), (x1, y1), (x0, y1)], p, width, dash, alpha)

def centre(e):
    if "x" in e:
        return e["x"], e["y"] - e.get("size", 70) * 0.35
    if "c" in e:
        return e["c"]
    if "box" in e:
        x0, y0, x1, y1 = e["box"]
        return (x0 + x1) / 2, (y0 + y1) / 2
    if "pts" in e:
        return tuple(np.mean(e["pts"], axis=0))
    return (e.get("x0", 540) + e.get("x1", 540)) / 2, e.get("base", 900)

def element(c, e, t):
    """Draws one element with its optional movement effect."""
    fx, at = e.get("fx") or ("slam" if e["t"] == "stamp" else None), e.get("at", 0)
    if fx not in FX:
        raise ValueError(f"unknown fx {fx!r}")
    if t < at:
        return
    since = t - at
    if fx == "type":
        n = int(since / max(e.get("dur", 0.8), 0.01) * len(e["s"])) + 1
        if n < len(e["s"]):
            set_font(c, e.get("size", 70))
            full, part = c.text_extents(e["s"]).width, c.text_extents(e["s"][:n])
            text(c, e["s"][:n], e["x"] - full / 2 + part.width / 2, e["y"], e.get("size", 70), e.get("alpha", 1.0))
            return
        draw(c, dict(e, dur=0.01), t)
        return
    c.save()
    x, y = centre(e)
    scale, dx, dy = 1.0, 0.0, 0.0
    if fx == "pop":
        k = min(1.0, since / 0.35)
        scale = 0.6 + 0.4 * ease(k) + 0.18 * np.sin(np.pi * k)
    elif fx == "slam":
        scale = 1 + 0.9 * (1 - ease(since / 0.22))
        if 0.18 < since < 0.45:
            dx = 12 * np.sin(since * 90)
    elif fx == "slide":
        dx = (-1 if e.get("side") == "left" else 1) * 900 * (1 - ease(since / 0.4))
    elif fx == "shake" and since < 0.6:
        dx, dy = 18 * np.sin(since * 70) * (1 - since / 0.6), 8 * np.cos(since * 55) * (1 - since / 0.6)
    elif fx == "pulse":
        scale = 1 + 0.05 * np.sin(since * 7)
    elif fx == "blink" and since % 0.8 > 0.6:
        c.restore()
        return
    c.translate(x + dx, y + dy)
    c.scale(scale, scale)
    c.translate(-x, -y)
    draw(c, e, t)
    c.restore()

def draw(c, e, t):
    at, dur = e.get("at", 0), e.get("dur", 0.8)
    if t < at:
        return
    p = ease((t - at) / max(dur, 0.01))
    a, w, kind = e.get("alpha", 1.0), e.get("w", 7), e["t"]
    if kind == "text":
        text(c, e["s"], e["x"], e["y"], e.get("size", 70), a * p)
    elif kind in ("line", "arrow"):
        pts = e["pts"]
        line(c, pts, p, w, e.get("dash"), a)
        if kind == "arrow" and p > 0.95:
            (x0, y0), (x1, y1) = pts[-2], pts[-1]
            ang = np.arctan2(y1 - y0, x1 - x0)
            head = [(x1 - 40 * np.cos(ang + d), y1 - 40 * np.sin(ang + d)) for d in (0.65, -0.65)]
            line(c, [head[0], (x1, y1), head[1]], 1, w, None, a)
    elif kind == "rect":
        rect(c, e["box"], p, e.get("hatch", False), w, a, e.get("dash"))
    elif kind == "circle":
        c.set_source_rgba(1, 1, 1, a)
        c.set_line_width(w)
        x, y = e["c"]
        c.new_path()
        c.arc(x, y, e["r"], -np.pi / 2, -np.pi / 2 + 2 * np.pi * p)
        c.stroke()
    elif kind == "candles":
        x0, y0, x1, y1 = e["box"]
        data = e["data"]
        lo, hi = min(d[2] for d in data), max(d[1] for d in data)
        Y = lambda v: y1 - (v - lo) / ((hi - lo) or 1) * (y1 - y0)
        step = (x1 - x0) / len(data)
        for i, (o, h, l, cl) in enumerate(data):
            if p * len(data) <= i:
                break
            x, half = x0 + step * (i + 0.5), step * 0.3
            top, bot = Y(max(o, cl)), max(Y(min(o, cl)), Y(max(o, cl)) + 4)
            line(c, [(x, Y(h)), (x, top)], 1, 5, None, a)
            line(c, [(x, bot), (x, Y(l))], 1, 5, None, a)
            if cl < o:
                c.set_source_rgba(1, 1, 1, a)
                c.rectangle(x - half, top, 2 * half, bot - top)
                c.fill()
            rect(c, [x - half, top, x + half, bot], 1, False, 5, a)
    elif kind == "bar":
        v = e.get("from", 0) + (e["to"] - e.get("from", 0)) * p
        y = e["base"] - (e["base"] - e["top"]) * v / e["max"]
        rect(c, [e["x0"], y, e["x1"], e["base"]], 1, True, w, a)
        text(c, e.get("fmt", "{:,.0f}").format(v), (e["x0"] + e["x1"]) / 2, y - 40, e.get("size", 90), a)
    elif kind == "count":
        v = e.get("from", 0) + (e["to"] - e.get("from", 0)) * p
        text(c, e.get("fmt", "{:,.0f}").format(v), e["x"], e["y"], e.get("size", 200), a)
    elif kind == "stamp":
        size = e.get("size", 140)
        set_font(c, size)
        half = c.text_extents(e["s"]).width / 2 + 40
        text(c, e["s"], e["x"], e["y"], size, a * p)
        rect(c, [e["x"] - half, e["y"] - size * 0.98, e["x"] + half, e["y"] + size * 0.28], 1, False, 10, a * p)
    elif kind in ("cross", "check"):
        (x, y), r = e["c"], e.get("r", 90)
        if kind == "check":
            line(c, [(x - r, y), (x - r * 0.3, y + r * 0.7), (x + r, y - r * 0.7)], p, e.get("w", 14), None, a)
        else:
            line(c, [(x - r, y - r), (x + r, y + r)], p * 2, e.get("w", 14), None, a)
            line(c, [(x + r, y - r), (x - r, y + r)], p * 2 - 1, e.get("w", 14), None, a)
    elif kind == "timer":
        (x, y), r, secs = e["c"], e.get("r", 150), e.get("secs", 3)
        left = max(0.0, secs - (t - at))
        c.set_source_rgba(1, 1, 1, a)
        c.set_line_width(12)
        c.new_path()
        if left > 0:
            c.arc(x, y, r, -np.pi / 2, -np.pi / 2 + 2 * np.pi * left / secs)
            c.stroke()
        text(c, str(max(1, int(np.ceil(left)))), x, y + r * 0.34, int(r), a)
    else:
        raise ValueError(f"unknown element type {kind!r}")

def wrap(c, s, size, maxw):
    set_font(c, size)
    out, cur = [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if c.text_extents(trial).width > maxw and cur:
            out.append(cur)
            cur = word
        else:
            cur = trial
    return out + [cur]

def frame(surface, scene, t, total=3.0):
    c = cairo.Context(surface)
    c.set_source_rgb(0, 0, 0)
    c.paint()
    enter = scene.get("enter")
    if enter not in ENTERS:
        raise ValueError(f"unknown enter effect {enter!r}")
    c.save()
    if enter == "shake" and t < 0.45:
        k = 1 - t / 0.45
        c.translate(26 * k * np.sin(t * 75), 14 * k * np.cos(t * 60))
    elif enter == "slide":
        c.translate(1080 * (1 - ease(t / 0.35)), 0)
    c.save()
    zoom = 1.0
    if enter == "punch":
        zoom += 0.16 * (1 - ease(t / 0.3))
    if scene.get("push"):
        zoom += 0.08 * min(1.0, t / max(total, 0.1))
    c.translate(540, 800)
    c.scale(zoom, zoom)
    c.translate(-540, -800)
    for e in scene.get("draw", []):
        element(c, e, t)
    c.restore()
    lines = wrap(c, scene["cap"], 66, 820)
    if len(lines) > 3:
        WARNINGS.add(f"caption longer than 3 lines: {scene['cap']!r}")
    for i, ln in enumerate(lines):
        text(c, ln, 540, 1390 + i * 84, 66, ease(t / 0.2))
    c.restore()
    if enter == "flash" and t < 0.2:  # one soft flash, never a strobe
        c.set_source_rgba(1, 1, 1, 0.55 * (1 - t / 0.2))
        c.paint()
    surface.flush()
    if enter == "glitch" and t < 0.3:
        surface.flush()
        px = np.ndarray((H, W, 4), dtype=np.uint8, buffer=surface.get_data())
        rng = np.random.default_rng(int(t * FPS))
        for _ in range(14):
            top, tall = int(rng.integers(0, H - 90)), int(rng.integers(12, 90))
            px[top:top + tall] = np.roll(px[top:top + tall], int(rng.integers(-90, 90)), axis=1)
        surface.mark_dirty()

def settle(scene):
    ends = [e.get("at", 0) + (e.get("secs", 3) if e["t"] == "timer" else max(e.get("dur", 0.8), 0.6 if e.get("fx") else 0))
            for e in scene.get("draw", [])]
    return max(ends + [0.5])

def moving(scene):
    return scene.get("push") or any(e.get("fx") in ("pulse", "blink") for e in scene.get("draw", []))

def preview(spec, out):
    tmp = tempfile.mkdtemp(prefix="prev_")
    for i, scene in enumerate(spec["scenes"]):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        shown = dict(scene, draw=[{k: v for k, v in e.items() if not (k == "fx" and v == "blink")} for e in scene.get("draw", [])])
        frame(s, shown, settle(scene) + 0.1)
        s.write_to_png(f"{tmp}/p_{i}.png")
    rows = (len(spec["scenes"]) + 4) // 5
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{tmp}/p_%d.png", "-vf",
                    f"scale=360:640,pad=366:646:3:3:gray,tile=5x{rows}", "-frames:v", "1", out], check=True)

def encode(path, scene, n):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    tmp = path + ".tmp.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    still_from, data = settle(scene) + 0.3, None
    for i in range(n):
        if data is None or moving(scene) or i / FPS <= still_from:
            frame(s, scene, i / FPS, n / FPS)
            data = bytes(s.get_data())
        ff.stdin.write(data)
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")
    os.rename(tmp, path)

def render(spec, out):
    os.makedirs(MODELS, exist_ok=True)
    for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        p = os.path.join(MODELS, name)
        if not os.path.exists(p) or os.path.getsize(p) < 1_000_000:
            urllib.request.urlretrieve(BASE_URL + name, p + ".part")
            os.rename(p + ".part", p)
    from kokoro_onnx import Kokoro
    from pedalboard import Pedalboard, Reverb, Compressor, HighpassFilter
    k = Kokoro(f"{MODELS}/kokoro-v1.0.onnx", f"{MODELS}/voices-v1.0.bin")
    tmp = tempfile.mkdtemp(prefix="vid_")
    audio, clips, sr = [], [], 24000
    scenes = spec["scenes"]
    for i, scene in enumerate(scenes):
        wav, sr = k.create(scene.get("say", scene["cap"]), voice="af_heart", speed=1.12, lang="en-us")
        gap = 1.0 if i == len(scenes) - 1 else 0.2
        seconds = max(len(wav) / sr + gap, settle(scene) + 0.4, scene.get("min", 1.5))
        n = int(np.ceil(seconds * FPS))
        audio.append(np.pad(wav, (0, int(n / FPS * sr) - len(wav))))
        clips.append(f"{tmp}/s{i}.mp4")
        encode(clips[-1], scene, n)
    voice = np.concatenate(audio).astype("float32")
    board = Pedalboard([HighpassFilter(90), Compressor(threshold_db=-18, ratio=3),
                        Reverb(room_size=0.6, damping=0.5, wet_level=0.30, dry_level=0.8, width=1.0)])
    fx = board(voice.reshape(1, -1), sr)[0]
    fx = fx / max(1e-6, np.abs(fx).max()) * 0.9
    sf.write(f"{tmp}/voice.wav", fx, sr)
    with open(f"{tmp}/list.txt", "w") as f:
        f.write("".join(f"file '{p}'\n" for p in clips))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt",
                    "-i", f"{tmp}/voice.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "128k", "-shortest", "-movflags", "+faststart", out + ".tmp.mp4"], check=True)
    os.rename(out + ".tmp.mp4", out)
    print(out, f"{len(fx) / sr:.1f}s")

if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        spec = json.load(f)
    (preview if "--preview" in sys.argv else render)(spec, sys.argv[2])
    for w in sorted(WARNINGS):
        print("WARNING:", w)
