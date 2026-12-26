#!/usr/bin/env python3
"""JARVIS AI Clipper: turn one authorized long-form video into one multi-highlight Short."""
import base64, json, os, pathlib, re, subprocess, sys, time, urllib.parse, urllib.request

URL = os.environ.get("CLIP_VIDEO_URL", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TG_FILE_ID = os.environ.get("TELEGRAM_FILE_ID", "").strip()
YT_ID = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
YT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
YT_REFRESH = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
YT_COOKIES = os.environ.get("YOUTUBE_COOKIES", "")
MAX_SECONDS = 120
WORK = pathlib.Path("clip_work")
OUT = pathlib.Path("out")
UA = {"User-Agent": "JARVIS-AI-Clipper/1.0"}

def log(*args): print(*args, flush=True)

def run(args, timeout=None):
    p = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "command failed")[-1800:])
    return p.stdout

def notify(message):
    log("[Telegram]", message)
    if not (TG_TOKEN and TG_CHAT): return
    data = urllib.parse.urlencode({"chat_id": TG_CHAT, "text": message}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", data=data)
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        log("Telegram notification warning: HTTP", e.code, detail)
    except Exception as e:
        log("Telegram notification warning:", str(e)[:300])

def gemini(prompt, temperature=0.2, extra_parts=None):
    parts = [{"text": prompt}]
    if extra_parts:
        parts.extend(extra_parts)
    body = {"contents":[{"parts":parts}],
            "generationConfig":{"temperature":temperature,"responseMimeType":"application/json"}}
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={GEMINI_KEY}",
        data=json.dumps(body).encode(), headers={"Content-Type":"application/json", **UA})
    with urllib.request.urlopen(req, timeout=120) as response:
        data = json.loads(response.read())
    return data["candidates"][0]["content"]["parts"][0]["text"]

def transcribe(video):
    from faster_whisper import WhisperModel
    # Tiny is the fast CPU default for long streams. Set WHISPER_MODEL=base
    # in the workflow environment when higher transcription accuracy is preferred.
    whisper_model = os.environ.get("WHISPER_MODEL", "base").strip() or "tiny"
    cpu_threads = max(1, min(4, os.cpu_count() or 2))
    log(f"[clipper] loading Whisper {whisper_model} on CPU (int8, {cpu_threads} threads)")
    started = time.monotonic()
    model = WhisperModel(whisper_model, device="cpu", compute_type="int8",
                        cpu_threads=cpu_threads, num_workers=1)
    log(f"[clipper] Whisper model ready after {time.monotonic()-started:.1f}s; starting transcription")
    segments, info = model.transcribe(
        str(video), vad_filter=True, word_timestamps=True,
        beam_size=3, condition_on_previous_text=False
    )
    rows = []
    for s in segments:
        text = re.sub(r"\s+", " ", s.text).strip()
        if text:
            rows.append({
                "start": round(float(s.start),2),
                "end": round(float(s.end),2),
                "text": text,
                "words": [
                    {"start": round(float(w.start), 3), "end": round(float(w.end), 3),
                     "word": str(w.word).strip()}
                    for w in (s.words or []) if str(w.word).strip()
                ]
            })
        if len(rows) and len(rows) % 50 == 0:
            log(f"[clipper] transcribed {len(rows)} speech segments; audio position {float(s.end):.0f}s")
    if not rows:
        log("[clipper] no clear speech detected; continuing with visual-only highlight discovery")
    log(f"[clipper] transcription complete: {len(rows)} speech segments in {time.monotonic()-started:.1f}s")
    return rows

def sample_visual_frames(video, total_duration, max_frames=64):
    """Sample the full source more densely for fast visual moments and varied video types."""
    frames = []
    count = min(max_frames, max(10, int(total_duration // 5)))
    for index in range(count):
        timestamp = min(total_duration - 0.25, (index + 0.5) * total_duration / count)
        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(timestamp),
                 "-i", str(video), "-frames:v", "1", "-vf", "scale=384:-2",
                 "-q:v", "7", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
                capture_output=True, timeout=25
            )
            if result.returncode == 0 and result.stdout:
                frames.append({"timestamp": timestamp, "data": base64.b64encode(result.stdout).decode("ascii")})
        except Exception as exc:
            log("[clipper] visual frame sample skipped:", str(exc)[:120])
    log(f"[clipper] sampled {len(frames)}/{count} visual frames across the source")
    return frames


def choose_highlights(rows, total_duration, source_video):
    # Keep the model input bounded while retaining original timestamps.
    transcript = "\n".join(
        f'[{r["start"]:.1f}-{r["end"]:.1f}] {r["text"]}' for r in rows
    )
    if len(transcript) > 85000:
        stride = max(1, len(transcript)//85000 + 1)
        transcript = "\n".join(
            f'[{r["start"]:.1f}-{r["end"]:.1f}] {r["text"]}' for r in rows[::stride]
        )

    visual_frames = sample_visual_frames(source_video, total_duration)
    visual_parts = []
    for frame in visual_frames:
        visual_parts.append({"text": f"VIDEO FRAME at source timestamp {frame['timestamp']:.1f} seconds:"})
        visual_parts.append({"inline_data": {"mime_type": "image/jpeg", "data": frame["data"]}})

    base_prompt = f"""You are JARVIS, a universal short-form video editor. First identify the actual subject and category from the frames and transcript. Never assume GTA or any particular game.
Recognize the actual content type, then select the strongest moments that fit it: funny, surprising, skillful, emotional, informative, or visually compelling. Do not force comedy onto serious or educational content. Never invent events.
The source duration is {total_duration:.1f} seconds.
Return JSON only as {{"subject":"short accurate content category","title":"...","description":"...","tags":["..."],"clips":[{{"start":12.0,"end":26.0,"interest_score":92,"hook":"short specific hook","reason":"specific explanation of the moment and why viewers would care","evidence":"exact transcript phrase or precise visible/audio event"}}]}}.

Metadata:
- Write an accurate, engaging Shorts title (max 90 characters) based only on this source.
- Description must describe the actual selected moments, 1-3 sentences.
- Add 10-15 specific tags relevant to the actual subject; no hashtags in the tags array.

UNIVERSAL MOMENT DISCOVERY:
- Search the ENTIRE source for the strongest distinct moments, not just the beginning.
- Look for moments that best fit the recognized subject: funny mishaps, surprising reveals, skillful plays, strong reactions, useful demonstrations, or compelling story beats. Do not force jokes when the source is not comedy-focused.
- Understand the context before judging a moment. A strong clip usually has a hook/setup, the key event,
  and enough aftermath or explanation for it to make sense.
- Use BOTH transcript and timestamped frames when available. Frames are sampled throughout the source;
  use them to identify visual action, expressions, scene changes, demonstrations and on-screen events.
- If speech is absent or unclear, you may select a moment based on clear visual/audio evidence alone.
  Never invent dialogue, sounds, people, actions, context or outcomes.
- Evidence must be either an exact short transcript phrase or a specific observable event from the supplied
  frames/audio. State what is actually visible/audible; do not make unsupported assumptions.
- Do not reward loudness, fast cuts, dramatic music or random movement by themselves. Judge whether the
  moment has genuine comedic value. Surprise or chaos only counts when it creates a clear funny payoff.
- Avoid repetitive moments, long dead air, introductions, greetings, filler, ads, calls to subscribe,
  and moments that need lots of missing context.
- Return up to 8 candidates ranked by overall clip potential. Do not pad the list with weak moments.
- Candidate duration must be 12-35 seconds; start and end must be within the source. Keep the shortest window that still includes the hook, complete key event, and payoff or useful conclusion.
- Score overall short-form viewer interest from 0-100, based on the actual content category: 90-100 exceptional and instantly compelling; 85-89 very strong; 80-84 solid and understandable; below 80 reject. Comedy is only one possible strength; do not require a joke or label ordinary content as comedy.
- A candidate must have a clear opening reason to keep watching, a meaningful event or insight, and a satisfying payoff, reveal, reaction, or conclusion. Reject clips that are merely loud, visually busy, routine, repetitive, confusing, or dependent on context outside the window.
- Prefer moments with a specific, easy-to-understand premise and a visible or audible change/event. For tutorials or educational videos, keep a complete useful tip or demonstration; for stories, keep a meaningful turning point; for gameplay/sports, keep the decisive play and reaction; for comedy, keep the setup and punchline.
- Choose distinct moments from different parts of the source where possible. Avoid near-duplicates and adjacent fragments of the same event.
- Preserve the complete key event, including enough lead-in and payoff. Rank selected moments by verified overall viewer-interest score, strongest first, so the opening clip has the best chance of stopping the scroll.
- Never invent events or exaggerate what happens.
- Hooks should be natural and specific, 2-4 words, not generic clickbait.
- Titles/descriptions must not claim affiliation or call content official.

TRANSCRIPT (may be empty for videos without speech):
{transcript}"""

    def parse_candidates(data, pass_name):
        candidates = data.get("clips", [])
        if not isinstance(candidates, list):
            candidates = []
        clean = []
        for c in candidates:
            try:
                a, b = float(c["start"]), float(c["end"])
                score = float(c.get("interest_score", 0))
                reason = str(c.get("reason") or "").strip()
                evidence = str(c.get("evidence") or "").strip()
                if not (0 <= a < b <= total_duration and 12 <= b-a <= 35
                        and score >= 80 and reason and evidence):
                    if score < 85: why = "viewer-interest score below 80"
                    elif not reason: why = "missing comedic reason"
                    elif not evidence: why = "missing transcript evidence"
                    elif not (0 <= a < b <= total_duration): why = "invalid timestamps"
                    else: why = "duration outside 12-35 seconds"
                    log(f"[clipper] {pass_name}: rejected candidate ({why}); score={score}")
                    continue
                clean.append({
                    "start":a, "end":b, "interest_score":score,
                    "hook":str(c.get("hook") or "HIGHLIGHT").strip()[:48],
                    "description":reason[:120],
                    "evidence":evidence[:180]
                })
            except Exception as exc:
                log(f"[clipper] {pass_name}: malformed candidate skipped: {str(exc)[:120]}")

        clean.sort(key=lambda x:x["interest_score"], reverse=True)
        selected = []
        for c in clean:
            if any(c["start"] < x["end"] + 1.0 and c["end"] > x["start"] - 1.0
                   for x in selected):
                log(f"[clipper] {pass_name}: skipped overlapping candidate at {c['start']:.1f}s")
                continue
            total = sum(x["end"]-x["start"] for x in selected) + c["end"]-c["start"]
            if total > MAX_SECONDS:
                log(f"[clipper] {pass_name}: skipped candidate; compilation would exceed {MAX_SECONDS}s")
                continue
            selected.append(c)
            if len(selected) == 5:
                break
        selected.sort(key=lambda x:x["start"])
        log(f"[clipper] {pass_name}: {len(clean)} valid candidates; {len(selected)}/5 candidate windows selected")
        return selected

    data = json.loads(gemini(base_prompt, extra_parts=visual_parts))
    selected = parse_candidates(data, "primary pass")

    # Search again instead of failing immediately when the first answer returns
    # too few candidates or clusters them in overlapping sections.
    if len(selected) < 5:
        log("[clipper] only", len(selected),
            "usable highlights found; asking Gemini to search for additional distinct moments")
        retry_prompt = base_prompt + """

SECOND SEARCH:
Search the entire source again for strong moments missed by the first pass. Match the recognized subject and tone. Prioritize clear payoffs, surprising events, useful demonstrations, memorable reactions, or standout action.
Look carefully at timestamps not represented by the first candidates. Do not repeat moments or invent events.
Keep the same 12-35 second duration and 80+ honest overall viewer-interest score.
Return moments from different timestamps. Evidence must be exact dialogue or a specific visible/audible event.
Return the same JSON structure."""
        retry_data = json.loads(gemini(retry_prompt, temperature=0.25, extra_parts=visual_parts))
        retry_selected = parse_candidates(retry_data, "second search")
        combined = sorted(selected + retry_selected,
                          key=lambda x:x["interest_score"], reverse=True)
        selected = []
        for c in combined:
            if any(c["start"] < x["end"] + 1.0 and c["end"] > x["start"] - 1.0
                   for x in selected):
                continue
            total = sum(x["end"]-x["start"] for x in selected) + c["end"]-c["start"]
            if total > MAX_SECONDS:
                continue
            selected.append(c)
            if len(selected) == 5:
                break
        selected.sort(key=lambda x:x["start"])
        if retry_data.get("title") or retry_data.get("description") or retry_data.get("tags"):
            data = retry_data
        log("[clipper] combined primary + retry results:", len(selected), "of 5 candidate windows selected")

    if not selected:
        raise RuntimeError(
            "No sufficiently strong, verifiable highlight candidates were found after two searches. "
            "Nothing will be published; try a longer or more eventful source."
        )
    # Second-stage quality gate: inspect the actual candidate windows densely.
    # The earlier 32-frame full-video sweep was too sparse for 10-20s moments.
    verified = []
    for number, clip in enumerate(selected, 1):
        duration = clip["end"] - clip["start"]
        frame_parts = []
        for frame_index in range(12):
            timestamp = clip["start"] + duration * ((frame_index + 0.5) / 12)
            try:
                shot = subprocess.run(
                    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(timestamp),
                     "-i", str(source_video), "-frames:v", "1", "-vf", "scale=512:-2",
                     "-q:v", "7", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
                    capture_output=True, timeout=20
                )
                if shot.returncode == 0 and shot.stdout:
                    frame_parts.append({"text": f"Candidate {number}, frame at {timestamp:.1f}s:"})
                    frame_parts.append({"inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(shot.stdout).decode("ascii")
                    }})
            except Exception as exc:
                log(f"[clipper] candidate {number} frame check failed: {str(exc)[:100]}")
        nearby = "\n".join(
            f'[{r["start"]:.1f}-{r["end"]:.1f}] {r["text"]}'
            for r in rows if r["end"] > clip["start"] and r["start"] < clip["end"]
        )
        if not frame_parts:
            log(f"[clipper] QUALITY GATE rejected clip {number}: no candidate frames could be inspected")
            continue
        check_prompt = f"""You are the final quality-control editor for a universal short-form video.
Judge ONLY this exact candidate window. Do not be generous.
Return JSON only: {{"keep":true,"score":0,"reason":"short specific explanation"}}.
Candidate timestamps: {clip["start"]:.1f}-{clip["end"]:.1f} seconds.
Initial viewer-interest score: {clip["interest_score"]}.
Initial explanation: {clip["description"]}.
Transcript from this exact window:
{nearby}

The attached images are twelve frames sampled evenly INSIDE this candidate window. Use all twelve to check continuity, context, the key event, and the payoff; do not judge from one isolated frame.
Judge this as a universal short-form highlight. Match the recognized subject and tone. Keep only a moment with a clear payoff or meaningful highlight appropriate to its category: comedy, surprise, skill, emotion, useful information, or story. Do not require comedy. Reject dead air, generic talking, repetitive action, and moments needing missing context. Score overall viewer interest from 0-100; keep only at 80 or higher. Preserve enough lead-in and aftermath for the moment to land."""
        try:
            verdict = json.loads(gemini(check_prompt, temperature=0.1, extra_parts=frame_parts))
            score = float(verdict.get("score", 0))
            reason = str(verdict.get("reason") or "").strip()
            keep = verdict.get("keep") is True and score >= 80 and reason
            log(f"[clipper] QUALITY GATE clip {number}: {'KEEP' if keep else 'REJECT'}; score={score}; {reason}")
            if keep:
                clip["interest_score"] = score
                clip["description"] = reason[:120]
                verified.append(clip)
        except Exception as exc:
            log(f"[clipper] QUALITY GATE rejected clip {number}: validation failed: {str(exc)[:180]}")
    # We deliberately inspect up to five candidates so a weak first choice
    # can be discarded without forcing it into the final Short.
    verified.sort(key=lambda x:x["interest_score"], reverse=True)
    selected = []
    for candidate in verified:
        if any(candidate["start"] < item["end"] + 1.0 and candidate["end"] > item["start"] - 1.0
               for item in selected):
            continue
        if sum(item["end"]-item["start"] for item in selected) + candidate["end"]-candidate["start"] > MAX_SECONDS:
            continue
        selected.append(candidate)
        if len(selected) == 5:
            break
    # Lead with the strongest verified joke, not the earliest source timestamp.
    selected.sort(key=lambda x:x["interest_score"], reverse=True)
    if not selected:
        raise RuntimeError(
            "No highlight passed final verification. Nothing was published; JARVIS will not pad the Short."
        )
    subject = str(data.get("subject") or "VIDEO HIGHLIGHTS").strip()[:34]
    for clip in selected:
        clip["subject"] = subject
    log(f"[clipper] recognized source category: {subject}")
    log(f"[clipper] {len(selected)} final highlights passed dense universal quality verification")
    return data, selected
def ass_time(seconds):
    cs = int(round(seconds*100))
    h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs,100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def ass_escape(s):
    return str(s).replace("\\","\\\\").replace("{","(").replace("}",")").replace("\n"," ")

def make_ass(rows, clip, path, clip_number, all_clips):
    """Create clean, accurately timed 3-word karaoke captions."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,64,&H00FFFFFF,&H0000FFFF,&H00101010,&H90000000,-1,0,1,4,3,2,70,70,300,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    # Reference-inspired ranking layout: bold fixed title, five ranks down the left,
    # and one small rotating filler-reaction sticker. No Pumpkin character or chicken gag.
    clip_duration = max(0.1, float(clip["end"]) - float(clip["start"]))
    events.append(
        f"Dialogue: 2,{ass_time(0)},{ass_time(clip_duration)},Default,,0,0,0,,"
        + r"{\an5\pos(540,82)\fs62\bold1\bord5\shad3\1c&H00FFFFFF&\3c&H00101010&}"
        + ass_escape(str(clip.get("subject") or "VIDEO HIGHLIGHTS").strip().upper()[:34])
    )
    rank_y = [430, 650, 870, 1090, 1310]
    for rank, y in enumerate(rank_y, 1):
        if rank > len(all_clips):
            continue
        active = rank == int(clip_number)
        color = r"&H0000D7FF&" if active else r"&H00FFFFFF&"
        # Use the model's short, specific hook for the rank rail. Build labels
        # word-by-word so the overlay never cuts a word in half at the right edge.
        item = all_clips[rank - 1]
        raw_label = str(item.get("hook") or item.get("description") or "Funny moment")
        label_words = re.findall(r"[A-Za-z0-9'!?💀😭]+", raw_label)
        label = ""
        for word in label_words:
            candidate = (label + " " + word).strip()
            if len(candidate) > 24:
                break
            label = candidate
        label = label or "Funny moment"
        events.append(
            f"Dialogue: 2,{ass_time(0)},{ass_time(clip_duration)},Default,,0,0,0,,"
            + rf"{{\an4\pos(52,{y})\fs38\bold1\bord5\shad2\1c{color}\3c&H00101010&}}"
            + f"{rank}. {ass_escape(label)}"
        )
    # Make the opening immediately specific to this moment instead of relying
    # on a generic intro. Keep the hook brief so it does not cover the gameplay.
    hook = str(clip.get("hook") or "WAIT FOR IT").strip().upper()
    hook = " ".join(hook.split())[:28]
    if hook:
        events.append(
            f"Dialogue: 3,{ass_time(0.15)},{ass_time(min(clip_duration, 2.2))},Default,,0,0,0,,"
            + r"{\an5\pos(540,285)\fs54\bold1\bord6\shad3\1c&H0000FFFF&\3c&H00101010&}"
            + ass_escape(hook)
        )
    stickers = ["BRO?!", "NAHH 💀", "THAT'S CRAZY", "WILD 😭", "NO WAY"]
    sticker = stickers[(int(clip_number) - 1) % len(stickers)]
    events.append(
        f"Dialogue: 2,{ass_time(0.35)},{ass_time(min(clip_duration, 2.8))},Default,,0,0,0,,"
        + r"{\an7\pos(820,390)\fs40\bold1\bord5\shad3\1c&H00FFFFFF&\3c&H000080FF&}"
        + ass_escape(sticker)
    )
    # Use Whisper's actual word timestamps for the captions.
    words = []
    for row in rows:
        for word in row.get("words", []):
            a = max(float(word["start"]), float(clip["start"]))
            b = min(float(word["end"]), float(clip["end"]))
            token = str(word.get("word") or "").strip()
            if token and b > a:
                words.append({"start": a, "end": b, "word": token})
    # Compatibility fallback if Whisper returned no word-level timestamps.
    if not words:
        for row in rows:
            a = max(float(row["start"]), float(clip["start"]))
            b = min(float(row["end"]), float(clip["end"]))
            tokens = re.findall(r"\S+", str(row["text"]))
            if b <= a or not tokens:
                continue
            span = (b-a)/len(tokens)
            for index, token in enumerate(tokens):
                words.append({"start":a+index*span, "end":a+(index+1)*span, "word":token})
    for offset in range(0, len(words), 3):
        group = words[offset:offset+3]
        if not group:
            continue
        t0 = max(0.0, group[0]["start"] - float(clip["start"]))
        t1 = max(t0 + 0.08, group[-1]["end"] - float(clip["start"]))
        safe = [ass_escape(w["word"]) for w in group]
        phrase = " ".join(safe[:-1])
        if phrase:
            phrase += r" {\c&H0000FFFF&}" + safe[-1] + r"{\c&H00FFFFFF&}"
        else:
            phrase = safe[-1]
        events.append(
            f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Default,,0,0,0,,"
            + r"{\an5\pos(540,1600)\fs68\bord5\shad3}"
            + phrase
        )
    pathlib.Path(path).write_text(header + "\n".join(events) + "\n", encoding="utf-8")

def build_youtube_metadata(ai, source_meta=None):
    source_meta = source_meta or {}
    title = str(ai.get("title") or "Best Moments From This Video").strip()[:90]
    raw_tags = ai.get("tags") or []
    if not isinstance(raw_tags, list): raw_tags = []
    tags, seen = [], set()
    def add_tag(value):
        tag = re.sub(r"\s+", " ", str(value or "")).strip().lstrip("#")[:100]
        key = tag.casefold()
        if not tag or key in seen: return
        if sum(len(x) for x in tags) + len(tag) + len(tags) > 450: return
        seen.add(key)
        tags.append(tag)
    for item in raw_tags:
        add_tag(item)
        if len(tags) >= 30: break
    streamer = str(source_meta.get("channel") or "").strip()
    if streamer and streamer.casefold() not in {"youtube", "twitch", "unknown", "none", "n/a"}:
        add_tag(streamer)
    else:
        streamer = ""
    if not tags:
        for fallback in ["highlights", "best moments", "shorts", "viral moments", "video clips", "YouTube Shorts"]:
            add_tag(fallback)
    description = re.sub(r"\s+", " ", str(ai.get("description") or "Highlights and memorable moments from the source video.")).strip()
    if streamer: description += "\n\nStreamer: " + streamer

    # Keep the actual YouTube metadata tags visible in the public description too.
    visible_tags = ", ".join(tags[:15])
    if visible_tags:
        description += "\n\nTags: " + visible_tags

    # Visible reach hashtags plus one subject-specific hashtag.
    hashtags = ["#Shorts", "#FYP", "#Viral", "#Trending"]
    for tag in tags:
        words = re.findall(r"[A-Za-z0-9]+", tag)
        if words:
            candidate = "#" + "".join(w.title() for w in words[:4])
            if candidate.casefold() not in {x.casefold() for x in hashtags}:
                hashtags.append(candidate)
                break
    hashtag_line = " ".join(hashtags)
    if hashtag_line.casefold() not in description.casefold():
        description = (description + "\n\n" + hashtag_line).strip()
    return title, description[:5000], tags


def read_source_metadata():
    """Read metadata saved by the successful media download; avoid a second YouTube request."""
    candidates = [WORK / "source.mp4.info.json", *WORK.glob("source*.info.json")]
    for info_path in candidates:
        if not info_path.is_file():
            continue
        try:
            data = json.loads(info_path.read_text(encoding="utf-8"))
            channel = data.get("channel") or data.get("uploader") or data.get("creator") or ""
            result = {"title": str(data.get("title") or "")[:200], "channel": str(channel).strip()[:100]}
            log("[clipper] source channel metadata:", result["channel"] or "not available")
            return result
        except Exception as exc:
            log("[clipper] saved source metadata could not be read:", str(exc)[:180])
    log("[clipper] source channel metadata unavailable; streamer tag will be skipped")
    return {}

def youtube_upload(video, title, description, tags):
    # Publishing is required for this workflow: never report a successful
    # clip run when the YouTube OAuth credentials are missing.
    missing = [name for name, value in (
        ("YOUTUBE_CLIENT_ID", YT_ID),
        ("YOUTUBE_CLIENT_SECRET", YT_SECRET),
        ("YOUTUBE_REFRESH_TOKEN", YT_REFRESH),
    ) if not value]
    if missing:
        raise RuntimeError("YouTube auto-post is not configured; missing GitHub Actions secret(s): " + ", ".join(missing))
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds=Credentials(None, refresh_token=YT_REFRESH, token_uri="https://oauth2.googleapis.com/token",
                      client_id=YT_ID, client_secret=YT_SECRET,
                      scopes=["https://www.googleapis.com/auth/youtube.upload"])
    creds.refresh(Request())
    yt=build("youtube","v3",credentials=creds,cache_discovery=False)
    body={"snippet":{"title":str(title)[:100],"description":str(description)[:5000],
                     "tags":[str(t)[:100] for t in tags[:30]],"categoryId":"20"},
          "status":{"privacyStatus":"public"}}
    req=yt.videos().insert(part="snippet,status",body=body,
                           media_body=MediaFileUpload(str(video),mimetype="video/mp4",chunksize=8*1024*1024,resumable=True),
                           notifySubscribers=True)
    response=None
    while response is None:
        status,response=req.next_chunk()
        if status: log("[youtube] upload",int(status.progress()*100),"%")
    return "https://www.youtube.com/watch?v="+response["id"]

def _youtube_from_intent_or_text(value):
    """Extract a supported web video URL from an Android intent or nested redirect."""
    text = str(value or "")
    # Snaptube wrappers can URL-encode the intent or destination more than once.
    variants = [text]
    for _ in range(3):
        decoded = urllib.parse.unquote(variants[-1])
        if decoded == variants[-1]:
            break
        variants.append(decoded)

    video_pattern = re.compile(
        r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[A-Za-z0-9_-]+|youtu\.be/[A-Za-z0-9_-]+|twitch\.tv/[^\s\"'<>]+)",
        re.IGNORECASE,
    )
    for candidate_text in reversed(variants):
        match = video_pattern.search(candidate_text)
        if match:
            return match.group(0).rstrip("),;]}")

        # Android intent URLs carry the real destination in url= or link=.
        for intent_match in re.finditer(r"intent://[^\s\"'<>]+", candidate_text):
            intent_url = intent_match.group(0).rstrip("),;")
            parsed_intent = urllib.parse.urlparse(intent_url)
            params = urllib.parse.parse_qs(parsed_intent.query)
            for candidate in params.get("url", []) + params.get("link", []):
                nested = _youtube_from_intent_or_text(candidate) if candidate != value else None
                if nested:
                    return nested
    return None

def normalize_source_url(raw_url):
    """Unwrap Snaptube share/deep links before passing a source to yt-dlp."""
    parsed = urllib.parse.urlparse(raw_url)
    host = (parsed.hostname or "").lower()

    # Snaptube may return an Android intent URI rather than a web URL.
    extracted = _youtube_from_intent_or_text(raw_url)
    if extracted:
        log("[clipper] extracted supported video URL from Snaptube intent/text")
        return extracted
    if parsed.scheme.lower() == "intent":
        raise RuntimeError("Snaptube returned an Android intent link, but JARVIS could not find a supported video URL inside it.")

    if host == "thedylink.com" or host.endswith(".thedylink.com"):
        params = urllib.parse.parse_qs(parsed.query)
        candidates = params.get("link", []) + params.get("afl", [])
        for candidate in candidates:
            nested = urllib.parse.urlparse(candidate)
            nested_host = (nested.hostname or "").lower()
            if nested.scheme == "https" and (nested_host == "getsnap.link" or nested_host.endswith(".getsnap.link")):
                raw_url = candidate
                parsed = nested
                host = nested_host
                log("[clipper] extracted Snaptube share URL from redirect wrapper")
                break
        else:
            raise RuntimeError("This Snaptube redirect did not contain a recognised getsnap.link share URL.")

    if host == "getsnap.link" or host.endswith(".getsnap.link"):
        # Read both successful pages and HTTP error pages: Snaptube sometimes
        # serves a 406 landing page containing the Android intent destination.
        req = urllib.request.Request(
            raw_url,
            headers={
                **UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                final_url = response.geturl()
                final = urllib.parse.urlparse(final_url)
                final_host = (final.hostname or "").lower()
                if final.scheme == "https" and any(
                    final_host == domain or final_host.endswith("." + domain)
                    for domain in ("youtube.com", "youtu.be", "twitch.tv")
                ):
                    log("[clipper] Snaptube link resolved to supported source:", final_host)
                    return final_url
                page = response.read(2_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            # urllib raises HTTPError when a redirect points to a non-HTTP
            # Android intent:// destination. The Location header still carries
            # the real video URL, so inspect it before reading the response body.
            location = exc.headers.get("Location", "") if exc.headers else ""
            extracted = _youtube_from_intent_or_text(location)
            if extracted:
                log("[clipper] extracted supported video URL from Snaptube redirect Location header")
                return extracted
            page = exc.read(2_000_000).decode("utf-8", "replace")
            log("[clipper] Snaptube returned HTTP", exc.code, "- inspecting redirect and landing page for video destination")
        except Exception as exc:
            page = ""
            log("[clipper] Snaptube web resolution unavailable:", str(exc)[:240])

        extracted = _youtube_from_intent_or_text(page)
        if extracted:
            log("[clipper] extracted supported video URL from Snaptube landing page")
            return extracted
        raise RuntimeError("Snaptube did not expose a usable web video URL. Its landing page could not be converted into a YouTube/Twitch link.")

    return raw_url

def download_telegram_video(destination):
    if not TG_FILE_ID:
        raise RuntimeError("Missing video link or Telegram video upload.")
    if not TG_TOKEN:
        raise RuntimeError("Telegram bot token is required to download the uploaded video.")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{TG_TOKEN}/getFile",
        data=urllib.parse.urlencode({"file_id": TG_FILE_ID}).encode(),
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read())
    if not result.get("ok"):
        raise RuntimeError("Telegram could not locate the uploaded video.")
    file_path = (result.get("result") or {}).get("file_path")
    if not file_path:
        raise RuntimeError("Telegram did not return a downloadable video path.")
    download_url = f"https://api.telegram.org/file/bot{TG_TOKEN}/{file_path}"
    with urllib.request.urlopen(download_url, timeout=180) as response:
        with open(destination, "wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
    log("[clipper] Telegram video upload downloaded successfully")


def main():
    if not URL and not TG_FILE_ID: raise RuntimeError("Missing video link or Telegram upload.")
    if not GEMINI_KEY: raise RuntimeError("GEMINI_API_KEY is required for highlight selection.")
    WORK.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
    try:
        notify("🎬 JARVIS Clipper received your link. Checking the source and finding highlights...")
        source=WORK/"source.mp4"
        # Download only into the temporary workspace. The source is deleted as
        # soon as all selected clips have been rendered.
        if TG_FILE_ID:
            download_telegram_video(source)
        else:
            source_url = normalize_source_url(URL)
            download_args = [
                "yt-dlp", "--no-playlist",
                "--retries", "5", "--extractor-retries", "5", "--fragment-retries", "10",
                "--retry-sleep", "http:exp=5:60", "--sleep-requests", "1.5",
                "--force-ipv4", "--remote-components", "ejs:github", "--write-info-json",
                "--format", "bv*[height<=1080]+ba/b[height<=1080]",
                "--merge-output-format", "mp4", "--output", str(source)
            ]
            cookie_file = None
            if YT_COOKIES.strip():
                cookie_file = WORK / "youtube_cookies.txt"
                cookie_file.write_text(YT_COOKIES.strip() + "\\n", encoding="utf-8")
                cookie_file.chmod(0o600)
                download_args.extend(["--cookies", str(cookie_file)])
                log("[clipper] YouTube cookie authentication enabled (cookie contents hidden)")
            try:
                run(download_args + [source_url], timeout=3600)
            finally:
                if cookie_file and cookie_file.exists():
                    cookie_file.unlink()
        source_meta = read_source_metadata()
        if not source.exists():
            candidates=list(WORK.glob("source.*"))
            if not candidates: raise RuntimeError("The source downloader did not produce a video file.")
            source=candidates[0]
        total=float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(source)]).strip())
        if total<30: raise RuntimeError("The source video is too short to build a meaningful Short (minimum 30 seconds).")
        rows=transcribe(source)
        ai,clips=choose_highlights(rows,total,source)
        total_selected=sum(c["end"]-c["start"] for c in clips)
        log("[clipper] selected",len(clips),"highlights; combined",round(total_selected,1),"seconds")
        for index, clip in enumerate(clips, 1):
            log(f"[clipper] PICK {index}: {clip['start']:.1f}-{clip['end']:.1f}s | score={clip['interest_score']} | {clip['description']} | proof={clip['evidence']}")
        pieces=[]
        for i,c in enumerate(clips,1):
            ass=WORK/f"clip_{i}.ass"; piece=WORK/f"piece_{i}.mp4"
            make_ass(rows,c,ass,i,clips)
            # Reference layout: black two-line header, centered source footage,
            # blurred ambient background, and large highlighted captions at the bottom.
            # The source itself remains the only footage; no stock or generated visuals.
            ass_filter = ass.as_posix().replace(":", "\\:")
            vf = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=32:16,eq=brightness=-0.24:saturation=0.80[blur];"
                "[fg]scale=1080:1100:force_original_aspect_ratio=decrease,"
                "setsar=1[sharp];"
                "[blur][sharp]overlay=x=(W-w)/2:y=220,"
                "drawbox=x=0:y=0:w=iw:h=220:color=black:t=fill,"
                f"subtitles='{ass_filter}',setsar=1,format=yuv420p[vout]"
            )
            run(["ffmpeg","-y","-ss",str(c["start"]),"-i",str(source),"-t",str(c["end"]-c["start"]),
                 "-filter_complex",vf,"-map","[vout]","-map","0:a?","-c:v","libx264","-preset","veryfast","-crf","23",
                 "-c:a","aac","-b:a","128k","-ar","48000","-ac","2","-r","30",
                 "-movflags","+faststart",str(piece)],timeout=1200)
            pieces.append(piece)
            # Caption files are no longer needed after their clip is rendered.
            ass.unlink(missing_ok=True)

        # The source and downloader sidecars are no longer needed. Removing
        # them before concatenation prevents the large input plus output clips
        # from occupying the runner disk at the same time.
        if source.exists(): source.unlink()
        for sidecar in WORK.glob("source*.info.json"): sidecar.unlink(missing_ok=True)
        for sidecar in WORK.glob("source*.part*"): sidecar.unlink(missing_ok=True)
        concat=WORK/"concat.txt"
        concat.write_text("".join("file '"+p.resolve().as_posix().replace("'","'\\\\''")+"'\n" for p in pieces))
        final=OUT/"jarvis_clipper_short.mp4"
        # Re-encode the concatenated result to guarantee Shorts-compatible
        # portrait geometry and standard square pixels, regardless of source stream metadata.
        run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),
             "-vf","scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,setdar=9/16,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-crf","22",
             "-c:a","aac","-b:a","128k","-ar","48000","-ac","2",
             "-movflags","+faststart",str(final)],timeout=900)
        # Individual rendered clips are redundant once the combined Short exists.
        for piece in pieces: piece.unlink(missing_ok=True)
        concat.unlink(missing_ok=True)
        final_duration=float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(final)]).strip())
        dimensions=run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height,sample_aspect_ratio,display_aspect_ratio","-of","default=nw=1",str(final)])
        log("[clipper] final Shorts video properties:", dimensions.strip().replace("\n"," | "))
        if final_duration>120.5: raise RuntimeError(f"Final Short exceeds 120 seconds ({final_duration:.1f}s).")
        if "width=1080" not in dimensions or "height=1920" not in dimensions:
            raise RuntimeError("Final upload is not 1080x1920 portrait; refusing to publish it as a Short.")
        title, desc, tags = build_youtube_metadata(ai, source_meta)
        desc += "\n\nClips are excerpts from the linked source. All rights remain with their respective owners."
        link=youtube_upload(final,title,desc,tags)
        if link: notify("✅ JARVIS Clipper finished one Short from %d highlights (%.0f seconds) and published it: %s"%(len(clips),final_duration,link))
        else: notify("✅ JARVIS Clipper finished one Short from %d funny highlights (%.0f seconds). YouTube upload was not completed; check the configured YouTube secrets."%(len(clips),final_duration))
        log("Published:",link or "not uploaded")
        return 0
    finally:
        # Retention is zero: no source, intermediate clips, or final local copy
        # remains on the ephemeral GitHub runner after success or failure.
        import shutil
        shutil.rmtree(WORK, ignore_errors=True)
        shutil.rmtree(OUT, ignore_errors=True)
        log("[clipper] temporary video files deleted; local retention = 0")

if __name__=="__main__":
    try: sys.exit(main())
    except Exception as e:
        log("[clipper] ERROR:",str(e))
        log("[clipper] failure details will be sent by the GitHub Actions failure-notification step.")
        sys.exit(1)