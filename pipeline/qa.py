#!/usr/bin/env python3
"""Automatic checks that run before Mariapaz reviews a video.

Usage: python3 qa.py spec.json video.mp4
Exit code 0 = all checks pass, 1 = something must be fixed.
These checks do not judge hooks, facts or drawings; the reviewer does that.
"""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SWEARS = r"\b(damn|hell|ass|shit\w*|fuck\w*|bullshit|crap)\b"
BANNED = r"guarantee|risk[- ]free|can't lose|buy now|sell now|price target|get rich|easy money"


def check_spec(spec):
    bad, scenes = [], spec.get("scenes", [])
    if not 7 <= len(scenes) <= 9:
        bad.append(f"needs 7-9 scenes, has {len(scenes)}")
    if not scenes:
        return bad
    said = " ".join(s.get("say", "") for s in scenes)
    shown = " ".join(s.get("cap", "") for s in scenes)
    if "not financial advice" not in scenes[-1].get("say", "").lower():
        bad.append("last scene must say 'Not financial advice'")
    if re.search(r"\d", said):
        bad.append("spell numbers out in 'say'")
    for label, words in (("voice", said), ("captions", shown)):
        n = len(re.findall(SWEARS, words, re.I))
        if n > 1:
            bad.append(f"{n} swear words in the {label}, maximum is 1")
    for hit in sorted(set(re.findall(BANNED, said + " " + shown, re.I))):
        bad.append(f"banned promise or call: '{hit}'")
    for i, s in enumerate(scenes, 1):
        if not s.get("draw"):
            bad.append(f"scene {i} has no drawing")
    return bad


def check_layout(spec_path):
    sheet = os.path.join(tempfile.mkdtemp(), "sheet.png")
    run = subprocess.run([sys.executable, os.path.join(HERE, "lineart.py"), spec_path, sheet, "--preview"],
                         capture_output=True, text=True)
    if run.returncode:
        return ["preview failed: " + run.stderr.strip()[-200:]]
    return [ln for ln in run.stdout.splitlines() if ln.startswith("WARNING")]


def check_video(path):
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout)
    streams = {s["codec_type"]: s for s in probe["streams"]}
    bad, v, a = [], streams.get("video", {}), streams.get("audio", {})
    if (v.get("width"), v.get("height"), v.get("codec_name")) != (1080, 1920, "h264"):
        bad.append("video must be 1080x1920 h264")
    if a.get("codec_name") != "aac":
        return bad + ["no aac audio"]
    seconds = float(probe["format"]["duration"])
    if not 18 <= seconds <= 40:
        bad.append(f"length {seconds:.1f}s is outside 18-40s")
    log = subprocess.run(["ffmpeg", "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean = re.search(r"mean_volume: (-?[\d.]+) dB", log)
    if not mean or float(mean.group(1)) < -35:
        bad.append("audio is silent or too quiet")
    return bad


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    spec_file, video_file = sys.argv[1], sys.argv[2]
    problems = check_spec(json.load(open(spec_file))) + check_layout(spec_file) + check_video(video_file)
    print("QA PASS" if not problems else "QA FAIL\n- " + "\n- ".join(problems))
    sys.exit(1 if problems else 0)
