#!/usr/bin/env python3
"""Fully automatic YouTube Shorts pipeline.

idea+script (Gemini) -> voice (edge-tts) -> stock footage (Pexels)
-> 9:16 video with burned-in captions (ffmpeg) -> upload (YouTube Data API)

Usage:
    python main.py              # make one video and upload it
    python main.py --dry-run    # make the video only, skip upload
"""
import argparse
import asyncio
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
import time

import requests

import config

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "output"
HISTORY = ROOT / "history.json"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Command failed: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r.stdout


def need_env(name):
    v = os.environ.get(name)
    if not v:
        sys.exit(f"Missing environment variable {name}. See README.md.")
    return v


def load_history():
    if HISTORY.exists():
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    return []


def save_history(items):
    HISTORY.write_text(json.dumps(items[-300:], indent=2, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------
# 1. idea + script
# --------------------------------------------------------------------------
def generate_script(history):
    key = need_env("GEMINI_API_KEY")
    recent = "\n".join(f"- {t}" for t in history[-60:]) or "(none yet)"
    words = int(config.TARGET_SECONDS * 2.5)
    prompt = f"""You write viral YouTube Shorts for a channel about: {config.NICHE}.
Language: {config.LANGUAGE}.

Write ONE new Short. Rules:
- Strong hook in the first sentence (a surprising claim or question).
- About {words} words of narration in total, short punchy sentences, factually accurate.
- Do not use emojis, stage directions, or scene labels in the narration.
- End with a short line that makes viewers want to follow or comment.
- Do NOT repeat any of these earlier topics:
{recent}

Return JSON with exactly these keys:
"title": catchy title under 70 characters, no hashtags,
"script": the full narration as one string,
"search_terms": list of 6 short English stock-footage search phrases (1-3 words each) that visually match the story, in order,
"hashtags": list of 4 short hashtags without the # sign."""
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0},
    }
    last_err = None
    # Try each model several times; 503/429 are usually temporary overloads.
    for round_ in range(4):
        for model in config.GEMINI_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=90)
                r.raise_for_status()
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(text)
                if isinstance(data, list):
                    data = data[0]
                assert isinstance(data["title"], str) and isinstance(data["script"], str)
                assert isinstance(data["search_terms"], list) and data["search_terms"]
                data.setdefault("hashtags", [])
                log(f"script written by {model}")
                return data
            except Exception as e:  # noqa: BLE001 - retry on any API/parse problem
                last_err = e
                log(f"{model} failed (round {round_ + 1}): {e}")
        time.sleep(20 * (round_ + 1))
    sys.exit(f"Could not generate a script: {last_err}")


# --------------------------------------------------------------------------
# 2. voice + word timings
# --------------------------------------------------------------------------
async def _tts(text, mp3_path):
    import edge_tts

    comm = edge_tts.Communicate(
        text, config.VOICE, rate=config.VOICE_RATE, boundary="WordBoundary"
    )
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7  # 100-ns ticks -> seconds
                end = (chunk["offset"] + chunk["duration"]) / 1e7
                words.append((start, end, chunk["text"]))
    return words


def make_voice(text, mp3_path):
    words = asyncio.run(_tts(text, mp3_path))
    if not words:
        sys.exit("TTS returned no word timings.")
    return words


def audio_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


# --------------------------------------------------------------------------
# 3. captions (.ass)
# --------------------------------------------------------------------------
def _ass_time(t):
    t = max(t, 0)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(words, total, path):
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,{config.CAPTION_FONT},88,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,60,60,620,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    n = config.CAPTION_WORDS_PER_LINE
    groups = [words[i:i + n] for i in range(0, len(words), n)]
    lines = []
    for i, g in enumerate(groups):
        start = g[0][0]
        end = groups[i + 1][0][0] if i + 1 < len(groups) else min(g[-1][1] + 0.4, total)
        text = " ".join(w[2] for w in g).upper()
        text = re.sub(r"[{}\\]", "", text)
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{text}")
    pathlib.Path(path).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# 4. stock footage (Pixabay and/or Pexels - whichever key you have)
# --------------------------------------------------------------------------
def _pixabay_candidates(term, page):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    r = requests.get("https://pixabay.com/api/videos/",
                     params={"key": key, "q": term, "per_page": 20, "page": page,
                             "safesearch": "true", "min_height": 720},
                     timeout=30)
    r.raise_for_status()
    out = []
    for v in r.json().get("hits", []):
        sizes = v.get("videos", {})
        # "medium" is usually 1920x1080; fall back to smaller renditions
        for name in ("medium", "small", "large", "tiny"):
            if sizes.get(name, {}).get("url"):
                out.append(("pb%s" % v["id"], sizes[name]["url"]))
                break
    return out


def _pexels_candidates(term, page):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    r = requests.get("https://api.pexels.com/videos/search",
                     headers={"Authorization": key},
                     params={"query": term, "orientation": "portrait", "size": "medium",
                             "per_page": 10, "page": page},
                     timeout=30)
    r.raise_for_status()
    out = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", [])
                 if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
        portrait = [f for f in files if f["height"] > f["width"]] or files
        if portrait:
            best = min(portrait, key=lambda f: abs(f["height"] - 1920))
            out.append(("px%s" % v["id"], best["link"]))
    return out


def fetch_clips(terms, count, workdir):
    providers = [p for p in (_pixabay_candidates, _pexels_candidates)]
    if not (os.environ.get("PIXABAY_API_KEY") or os.environ.get("PEXELS_API_KEY")):
        sys.exit("Set PIXABAY_API_KEY (or PEXELS_API_KEY). See README.md.")
    clips, seen = [], set()
    for page in (1, 2, 3):
        for term in terms:
            if len(clips) >= count:
                break
            cands = []
            for prov in providers:
                try:
                    cands += prov(term, page)
                except Exception as e:  # noqa: BLE001
                    log(f"{prov.__name__} '{term}' failed: {e}")
            random.shuffle(cands)
            for vid, link in cands:
                if vid in seen:
                    continue
                dest = workdir / f"src_{vid}.mp4"
                try:
                    with requests.get(link, stream=True, timeout=90) as d:
                        d.raise_for_status()
                        with open(dest, "wb") as fh:
                            for chunk in d.iter_content(1 << 20):
                                fh.write(chunk)
                except Exception as e:  # noqa: BLE001
                    log(f"download failed: {e}")
                    continue
                seen.add(vid)
                clips.append(dest)
                break  # one clip per search term per round
        if len(clips) >= count:
            break
    if not clips:
        sys.exit("No stock footage could be downloaded (check your footage API key).")
    return clips


# --------------------------------------------------------------------------
# 5. assemble video
# --------------------------------------------------------------------------
def build_video(clips, audio, ass, total, out_path, workdir):
    """clips: list of video paths, audio: mp3 path, ass: subtitles path.
    Paths are expected to live inside workdir (ffmpeg runs with cwd=workdir)."""
    seg = total / len(clips)
    parts = []
    for i, c in enumerate(clips):
        p = workdir / f"seg_{i}.mp4"
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(c), "-t", f"{seg:.3f}",
             "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    "fps=30,setsar=1,eq=brightness=-0.06",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", str(p)])
        parts.append(p)
    (workdir / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
         "-i", pathlib.Path(audio).name,
         "-vf", f"ass={pathlib.Path(ass).name}",
         "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart",
         str(out_path)], cwd=workdir)


# --------------------------------------------------------------------------
# 6. upload
# --------------------------------------------------------------------------
def upload(video_path, title, description, tags):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        None,
        refresh_token=need_env("YT_REFRESH_TOKEN"),
        client_id=need_env("YT_CLIENT_ID"),
        client_secret=need_env("YT_CLIENT_SECRET"),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": config.CATEGORY_ID,
        },
        "status": {"privacyStatus": config.PRIVACY, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def make_one(dry_run):
    history = load_history()
    log("writing script...")
    data = generate_script(history)
    title, script = data["title"].strip(), data["script"].strip()
    log(f"title: {title}")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    work = OUT / stamp
    work.mkdir(parents=True, exist_ok=True)

    log("recording voice...")
    mp3 = work / "voice.mp3"
    words = make_voice(script, mp3)
    total = audio_duration(mp3) + 0.5

    log("writing captions...")
    ass = work / "subs.ass"
    write_ass(words, total, ass)

    log("downloading footage...")
    count = max(5, math.ceil(total / config.SECONDS_PER_CLIP))
    clips = fetch_clips(data["search_terms"], count, work)

    log("rendering video...")
    final = work / "short.mp4"
    build_video(clips, mp3, ass, total, final, work)
    (work / "meta.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"video ready: {final}")

    if dry_run:
        log("dry run: skipping upload")
        return

    tags = [h.lstrip("#") for h in data.get("hashtags", [])] + ["Shorts"]
    hashtags = " ".join("#" + t.replace(" ", "") for t in tags)
    description = f"{script}\n\n{hashtags}"
    if "#shorts" not in description.lower():
        description += " #Shorts"
    log("uploading to YouTube...")
    vid = upload(final, f"{title} #Shorts" if len(title) < 90 else title, description, tags)
    log(f"uploaded: https://youtube.com/shorts/{vid}")
    history.append(title)
    save_history(history)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="build the video but do not upload")
    args = ap.parse_args()
    make_one(args.dry_run)
