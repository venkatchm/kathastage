"""KathaStage - Expressive Audio Drama Studio for Indian Languages.

Backend for directing multi-character scenes with Sarvam's latest TTS model.
The API key is read from SARVAM (or SARVAM_API_KEY) and the model id from
SARVAM_TTS_MODEL. Neither is ever logged or returned by the API.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import threading
import time
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from lab_report import build_report

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

RENDERS_DIR = BASE_DIR / "renders"
RENDERS_DIR.mkdir(exist_ok=True)
STATIC_DIR = BASE_DIR / "static"
TELEMETRY_FILE = BASE_DIR / "telemetry.jsonl"
LAB_AUDIO_DIR = BASE_DIR / "lab_audio"
LAB_RESULTS = BASE_DIR / "lab_results.json"
TARGET_RATE = 22050
MAX_CHARS = 500
MODEL_LABEL = "Sarvam's latest TTS model"

app = FastAPI(title="KathaStage", version="0.1.0")


def api_key() -> Optional[str]:
    return os.environ.get("SARVAM") or os.environ.get("SARVAM_API_KEY") or None


def tts_model() -> Optional[str]:
    return os.environ.get("SARVAM_TTS_MODEL") or None


# ---------------------------------------------------------------- tags
EMOTION_TAGS = ["happy", "sad", "angry", "fear", "confused", "lust", "whisper", "shout"]
SOUND_TAGS = ["LAUGH", "CRY", "SIGH", "COUGH"]
EMOTION_RE = re.compile(r"</?(" + "|".join(EMOTION_TAGS) + r")>", re.IGNORECASE)
SOUND_RE = re.compile(r"\[(" + "|".join(SOUND_TAGS) + r")\]", re.IGNORECASE)
LEADING_EMOTION_RE = re.compile(r"^\s*<(" + "|".join(EMOTION_TAGS) + r")>", re.IGNORECASE)
# Sentence end: danda, period, !, ?, ellipsis, or newline. Keeps closing quotes.
SENTENCE_SPLIT_RE = re.compile(r"(?<=[।.!?…])\s+|(?<=[।.!?…][\"”'])\s+|\n+")


def detect_tags(text: str) -> dict[str, list[str]]:
    emotions = [m.group(0) for m in EMOTION_RE.finditer(text)]
    sounds = [m.group(0).upper() for m in SOUND_RE.finditer(text)]
    unknown = []
    for m in re.finditer(r"</?([a-zA-Z_]+)>", text):
        if m.group(1).lower() not in EMOTION_TAGS:
            unknown.append(m.group(0))
    for m in re.finditer(r"\[/?([A-Za-z_]+)\]", text):
        if m.group(1).upper() not in SOUND_TAGS:
            unknown.append(m.group(0))
    return {"emotions": emotions, "sounds": sounds, "unknown": unknown}


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text) if p and p.strip()]
    return parts or [text.strip()]


def chunk_text(text: str, limit: int = MAX_CHARS) -> list[str]:
    """Split text into <=limit pieces on sentence boundaries.

    The emotion tag in effect is repeated at the start of each new chunk so the
    performance carries across requests.
    """
    text = text.strip()
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    active_emotion: Optional[str] = None

    def flush():
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    for sent in split_sentences(text):
        # Track the emotion active at the end of this sentence.
        for m in EMOTION_RE.finditer(sent):
            active_emotion = None if m.group(0).startswith("</") else "<" + m.group(1).lower() + ">"
        pieces = [sent]
        if len(sent) > limit:
            # Very long sentence: fall back to clause / word boundaries.
            pieces, buf = [], ""
            for word in re.split(r"(?<=[,;:])\s+|\s+", sent):
                if buf and len(buf) + 1 + len(word) > limit - 12:
                    pieces.append(buf)
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
            if buf:
                pieces.append(buf)
        for piece in pieces:
            candidate = f"{current} {piece}".strip() if current else piece
            if len(candidate) <= limit:
                current = candidate
            else:
                flush()
                prefix = active_emotion + " " if active_emotion and not LEADING_EMOTION_RE.match(piece) else ""
                current = (prefix + piece)[:limit]
    flush()
    return chunks


# ---------------------------------------------------------------- presets
LANGUAGES = [
    {"code": "en-IN", "name": "English (India)"},
    {"code": "hi-IN", "name": "Hindi"},
    {"code": "ta-IN", "name": "Tamil"},
    {"code": "te-IN", "name": "Telugu"},
    {"code": "kn-IN", "name": "Kannada"},
    {"code": "ml-IN", "name": "Malayalam"},
    {"code": "bn-IN", "name": "Bengali"},
    {"code": "mr-IN", "name": "Marathi"},
    {"code": "gu-IN", "name": "Gujarati"},
    {"code": "pa-IN", "name": "Punjabi"},
    {"code": "od-IN", "name": "Odia"},
]

VOICE_GROUPS = [
    {"genre": "Horror / Suspense", "voices": ["mukul_hi_suspense", "rustom_en_suspense", "aravind_ta_suspense", "varun_en_suspense", "bimal_bn_suspense"]},
    {"genre": "Soft / Whisper", "voices": ["simran_hi_latenight", "ratan_hi_latenight_warm", "chandrika_en_stories", "neha_en_latenight"]},
    {"genre": "Kids' Stories", "voices": ["chhavi_hi_kids", "kunal_hi_kids", "nupur_en_kids"]},
    {"genre": "Mythology / Devotional", "voices": ["girish_hi_devotional"]},
    {"genre": "Documentary", "voices": ["anand_hi_documentary"]},
    {"genre": "Podcast / Casual", "voices": ["ritu_hi_conversation", "dev_en_conversational"]},
    {"genre": "Friendly Companion", "voices": ["aparna_en_companion", "roopa_hi_companion"]},
    {"genre": "Tamil Narration", "voices": ["gokul_ta_narration"]},
    {"genre": "Telugu Narration", "voices": ["kavitha_te_narration"]},
    {"genre": "Kannada Narration", "voices": ["suchitra_kn_narration"]},
    {"genre": "Marathi Narration", "voices": ["mrunal_mr_narration"]},
    {"genre": "Punjabi Narration", "voices": ["harpreet_pa_narration"]},
]

PRESETS = [
    {
        "id": "raat-ka-darwaza",
        "title": "Raat Ka Darwaza",
        "genre": "Hindi / Hinglish Suspense",
        "description": "A midnight knock, a whisper, and a door that should have been locked.",
        "beats": [
            {"character": "Narrator", "speaker": "mukul_hi_suspense", "language_code": "hi-IN",
             "text": "<whisper>रात के ठीक बारह बजे थे। पूरा घर सो चुका था... तभी दरवाज़े पर तीन बार दस्तक हुई। [SIGH] मैंने सोचा, शायद हवा होगी।"},
            {"character": "Meera", "speaker": "simran_hi_latenight", "language_code": "hi-IN",
             "text": "<fear>कौन... कौन है वहाँ? दरवाज़ा तो मैंने खुद अंदर से बंद किया था! प्लीज़... जवाब दो!"},
            {"character": "Narrator", "speaker": "mukul_hi_suspense", "language_code": "hi-IN",
             "text": "<shout>दरवाज़ा मत खोलना, मीरा! पीछे हटो! ... [LAUGH] अरे घबराओ मत, मैं हूँ, तुम्हारा भाई! Surprise!"},
        ],
    },
    {
        "id": "ammas-midnight-call",
        "title": "Amma's Midnight Call",
        "genre": "Tamil Family Drama",
        "description": "A son far from home, and the one call that always comes at midnight.",
        "beats": [
            {"character": "Narrator", "speaker": "gokul_ta_narration", "language_code": "ta-IN",
             "text": "நள்ளிரவு பன்னிரண்டு மணி. பெங்களூரு ஹாஸ்டலில் கண்ணன் தனியாக உட்கார்ந்திருந்தான். அப்போது போன் அடித்தது... அம்மா."},
            {"character": "Kannan", "speaker": "aparna_en_companion", "language_code": "en-IN",
             "text": "<happy>Amma! You're still awake? [LAUGH] Yes, yes, I ate dinner. Idli from the canteen... okay, it was not like yours."},
            {"character": "Narrator", "speaker": "gokul_ta_narration", "language_code": "ta-IN",
             "text": "<sad>அம்மாவின் குரல் மெதுவாக நடுங்கியது. \"வீட்டுக்கு எப்போ வருவே கண்ணா?\" [SIGH] கண்ணனின் கண்கள் கலங்கின."},
        ],
    },
    {
        "id": "the-locked-studio",
        "title": "The Locked Studio",
        "genre": "English-IN Thriller / Comedy",
        "description": "Two colleagues, one locked recording studio, and a very sleepy suspect.",
        "beats": [
            {"character": "Rustom", "speaker": "rustom_en_suspense", "language_code": "en-IN",
             "text": "<whisper>Don't move. The studio door... it's locked. From the inside. And someone just switched off the lights."},
            {"character": "Aparna", "speaker": "aparna_en_companion", "language_code": "en-IN",
             "text": "<confused>Locked from the inside? But we are the only ones here... right? [COUGH] Hello? Is anyone in the booth?"},
            {"character": "Rustom", "speaker": "rustom_en_suspense", "language_code": "en-IN",
             "text": "<happy>Wait... look under the desk. It's the intern, fast asleep with the headphones on! [LAUGH] Mystery solved."},
        ],
    },
]


# ---------------------------------------------------------------- audio utils
def read_wav_bytes(data: bytes) -> tuple[tuple[int, int, int], bytes]:
    with wave.open(io.BytesIO(data), "rb") as w:
        params = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        frames = w.readframes(w.getnframes())
    return params, frames


def normalize_wav(data: bytes) -> bytes:
    """Return 16-bit mono PCM WAV at TARGET_RATE (converts if the API differs)."""
    params, frames = read_wav_bytes(data)
    ch, sw, rate = params
    if ch == 1 and sw == 2 and rate == TARGET_RATE:
        return data
    try:
        from pydub import AudioSegment  # optional; ffmpeg-backed
        seg = AudioSegment.from_file(io.BytesIO(data))
        seg = seg.set_channels(1).set_sample_width(2).set_frame_rate(TARGET_RATE)
        out = io.BytesIO()
        seg.export(out, format="wav")
        return out.getvalue()
    except Exception:
        pass
    # Minimal stdlib fallback: downmix to mono and drop/duplicate samples.
    import array
    if sw != 2:
        return data
    samples = array.array("h")
    samples.frombytes(frames)
    if ch > 1:
        mono = array.array("h", [int(sum(samples[i:i + ch]) / ch) for i in range(0, len(samples), ch)])
    else:
        mono = samples
    if rate != TARGET_RATE and len(mono) > 1:
        n_out = int(len(mono) * TARGET_RATE / rate)
        res = array.array("h")
        for i in range(n_out):
            pos = i * rate / TARGET_RATE
            j = int(pos)
            frac = pos - j
            a = mono[min(j, len(mono) - 1)]
            b = mono[min(j + 1, len(mono) - 1)]
            res.append(int(a + (b - a) * frac))
        mono = res
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TARGET_RATE)
        w.writeframes(mono.tobytes())
    return out.getvalue()


def concat_wavs(paths: list[Path], pause_ms: int) -> bytes:
    pieces: list[bytes] = []
    fmt: Optional[tuple[int, int, int]] = None
    for p in paths:
        data = normalize_wav(p.read_bytes())
        params, frames = read_wav_bytes(data)
        if fmt is None:
            fmt = params
        pieces.append(frames)
    if fmt is None:
        raise HTTPException(400, "No audio to stitch")
    ch, sw, rate = fmt
    silence = b"\x00" * (int(rate * pause_ms / 1000) * ch * sw)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(sw)
        w.setframerate(rate)
        w.writeframes(silence.join(pieces))
    return out.getvalue()


def wav_duration(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            return round(w.getnframes() / float(w.getframerate()), 2)
    except Exception:
        return 0.0


def safe_render_path(name: str) -> Path:
    name = Path(name.split("?")[0]).name
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.wav", name):
        raise HTTPException(400, f"Invalid render filename: {name}")
    p = RENDERS_DIR / name
    if not p.exists():
        raise HTTPException(404, f"Render not found: {name}")
    return p


# ---------------------------------------------------------------- telemetry
_telemetry_lock = threading.Lock()


def log_event(event: dict[str, Any]) -> None:
    event = {"ts": datetime.now(timezone.utc).isoformat(), **event}
    with _telemetry_lock:
        with TELEMETRY_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")


def read_events() -> list[dict[str, Any]]:
    if not TELEMETRY_FILE.exists():
        return []
    out = []
    for line in TELEMETRY_FILE.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- TTS call
_client = None
_client_lock = threading.Lock()


def get_client():
    global _client
    with _client_lock:
        if _client is None:
            from sarvamai import SarvamAI
            _client = SarvamAI(api_subscription_key=api_key(), timeout=90)
        return _client


def call_tts(text: str, language_code: str, speaker: str, pace: float, pitch: float, loudness: float) -> dict[str, Any]:
    model = tts_model()
    if not api_key():
        raise HTTPException(503, "API key not configured. Set SARVAM (or SARVAM_API_KEY) in the server environment.")
    if not model:
        raise HTTPException(503, "SARVAM_TTS_MODEL is not configured in the server environment.")
    t0 = time.perf_counter()
    try:
        resp = get_client().text_to_speech.convert(
            text=text,
            language_code=language_code,
            model=model,
            speaker=speaker,
            pace=pace,
            pitch=pitch,
            loudness=loudness,
            speech_sample_rate=TARGET_RATE,
            output_audio_codec="wav",
        )
    except HTTPException:
        raise
    except Exception as e:  # SDK ApiError or network error
        status = getattr(e, "status_code", None) or 502
        body = getattr(e, "body", None)
        detail = body if body is not None else str(e)
        latency = int((time.perf_counter() - t0) * 1000)
        log_event({"type": "error", "status": status, "latency_ms": latency, "speaker": speaker,
                   "language_code": language_code, "char_count": len(text), "detail": str(detail)[:500]})
        hint = {403: "Missing or invalid API key.", 422: f"{MODEL_LABEL} is not enabled for this account.",
                400: "Bad request: check text length, voice and language.", 429: "Rate limited; retry shortly."}.get(status, "")
        raise HTTPException(status if 400 <= int(status) < 600 else 502,
                            {"error": f"TTS request failed ({status}). {hint}".strip(), "detail": detail})
    latency = int((time.perf_counter() - t0) * 1000)
    audios = list(getattr(resp, "audios", None) or [])
    if not audios:
        raise HTTPException(502, "TTS response contained no audio")
    warnings = getattr(resp, "warnings", None) or []
    return {
        "audio": normalize_wav(base64.b64decode(audios[0])),
        "request_id": getattr(resp, "request_id", None),
        "warnings": list(warnings),
        "latency_ms": latency,
    }


# ---------------------------------------------------------------- schemas
class RenderBeatRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language_code: str = "en-IN"
    speaker: str = "aparna_en_companion"
    pace: float = Field(1.0, ge=0.5, le=2.0)
    pitch: float = Field(0.0, ge=-0.5, le=0.5)
    loudness: float = Field(1.0, ge=0.1, le=2.5)
    takes: int = Field(1, ge=1, le=3)
    beat_index: Optional[int] = None
    split_sentences: bool = False


class StitchRequest(BaseModel):
    files: list[str] = Field(..., min_length=1)
    pause_ms: int = Field(350, ge=0, le=5000)


class RateRequest(BaseModel):
    take_id: Optional[str] = None
    request_id: Optional[str] = None
    file: Optional[str] = None
    stars: int = Field(..., ge=1, le=5)
    note: str = ""
    speaker: Optional[str] = None
    language_code: Optional[str] = None
    tags_detected: Optional[dict[str, list[str]]] = None


# ---------------------------------------------------------------- routes
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": "KathaStage",
        "model_label": MODEL_LABEL,
        "api_key_configured": bool(api_key()),
        "tts_model_configured": bool(tts_model()),
    }


@app.get("/api/presets")
def presets():
    return {"presets": PRESETS}


@app.get("/api/voices")
def voices():
    return {"groups": VOICE_GROUPS, "languages": LANGUAGES,
            "emotion_tags": [f"<{t}>" for t in EMOTION_TAGS], "sound_tags": [f"[{t}]" for t in SOUND_TAGS]}


@app.get("/renders/{name}")
def get_render(name: str):
    return FileResponse(safe_render_path(name), media_type="audio/wav")


def render_take(chunks: list[str], req: RenderBeatRequest, take_no: int) -> dict[str, Any]:
    parts, request_ids, warnings, latency = [], [], [], 0
    for chunk in chunks:
        r = call_tts(chunk, req.language_code, req.speaker, req.pace, req.pitch, req.loudness)
        parts.append(r["audio"])
        request_ids.append(r["request_id"])
        warnings.extend(r["warnings"])
        latency += r["latency_ms"]
    if len(parts) == 1:
        audio = parts[0]
    else:
        tmp = []
        for i, p in enumerate(parts):
            tp = RENDERS_DIR / f"chunk_{uuid.uuid4().hex[:10]}_{i}.wav"
            tp.write_bytes(p)
            tmp.append(tp)
        audio = concat_wavs(tmp, 180)
        for tp in tmp:
            tp.unlink(missing_ok=True)
    take_id = f"take_{uuid.uuid4().hex[:10]}"
    fname = f"{take_id}.wav"
    (RENDERS_DIR / fname).write_bytes(audio)
    tags = detect_tags(req.text)
    result = {
        "take_id": take_id,
        "take": take_no,
        "file": fname,
        "url": f"/renders/{fname}",
        "audio_base64": base64.b64encode(audio).decode("ascii"),
        "duration_s": wav_duration(audio),
        "bytes": len(audio),
        "request_id": request_ids[0] if len(request_ids) == 1 else request_ids,
        "warnings": warnings,
        "latency_ms": latency,
        "char_count": len(req.text),
        "chunks": len(chunks),
        "tags_detected": tags,
        "speaker": req.speaker,
        "language_code": req.language_code,
    }
    log_event({"type": "render", "take_id": take_id, "file": fname, "beat_index": req.beat_index,
               "request_id": result["request_id"], "warnings": warnings, "latency_ms": latency,
               "char_count": len(req.text), "chunks": len(chunks), "tags_detected": tags,
               "speaker": req.speaker, "language_code": req.language_code, "duration_s": result["duration_s"],
               "text": req.text})
    return result


@app.post("/api/render-beat")
def render_beat(req: RenderBeatRequest):
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "Text is empty")
    if not re.sub(r"<[^>]*>|\[[^\]]*\]", "", text).strip():
        raise HTTPException(400, "Text contains only tags; add some words to perform.")
    if req.language_code not in {l["code"] for l in LANGUAGES}:
        raise HTTPException(400, f"Unsupported language_code: {req.language_code}")
    chunks = chunk_text(text)
    if req.split_sentences and len(chunks) == 1:
        sents = split_sentences(text)
        if len(sents) > 1:
            chunks, active = [], None
            for s in sents:
                if active and not LEADING_EMOTION_RE.match(s):
                    s = f"{active} {s}"
                for m in EMOTION_RE.finditer(s):
                    active = None if m.group(0).startswith("</") else "<" + m.group(1).lower() + ">"
                chunks.append(s[:MAX_CHARS])
    req.text = text
    with ThreadPoolExecutor(max_workers=req.takes) as ex:
        futures = [ex.submit(render_take, chunks, req, i + 1) for i in range(req.takes)]
        takes, errors = [], []
        for f in futures:
            try:
                takes.append(f.result())
            except HTTPException as e:
                errors.append(e)
    if not takes:
        e = errors[0]
        raise e
    return {
        "ok": True,
        "takes": takes,
        "failed_takes": len(errors),
        "chunks": chunks,
        "split": len(chunks) > 1,
        "model_label": MODEL_LABEL,
    }


@app.post("/api/stitch")
def stitch(req: StitchRequest):
    paths = [safe_render_path(f) for f in req.files]
    data = concat_wavs(paths, req.pause_ms)
    fname = f"scene_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}.wav"
    (RENDERS_DIR / fname).write_bytes(data)
    log_event({"type": "stitch", "file": fname, "sources": [p.name for p in paths], "pause_ms": req.pause_ms,
               "duration_s": wav_duration(data)})
    return {"ok": True, "file": fname, "url": f"/renders/{fname}", "duration_s": wav_duration(data),
            "beats": len(paths), "pause_ms": req.pause_ms}


@app.post("/api/telemetry/rate")
def rate(req: RateRequest):
    log_event({"type": "rating", **req.model_dump()})
    return {"ok": True}


@app.get("/api/telemetry/log")
def telemetry_log(limit: int = 100):
    events = [e for e in read_events() if e.get("type") in ("render", "error", "stitch")]
    return {"events": events[-limit:][::-1]}


@app.get("/api/telemetry/report")
def telemetry_report(download: bool = False):
    events = read_events()
    renders = [e for e in events if e.get("type") == "render"]
    errors = [e for e in events if e.get("type") == "error"]
    ratings = [e for e in events if e.get("type") == "rating"]
    lat = sorted(e.get("latency_ms", 0) for e in renders)

    def pct(p: float) -> Optional[int]:
        if not lat:
            return None
        return lat[min(len(lat) - 1, int(round(p * (len(lat) - 1))))]

    by_voice: dict[str, dict[str, Any]] = {}
    for e in renders:
        v = by_voice.setdefault(e.get("speaker", "?"), {"renders": 0, "warnings": 0, "latency_ms": []})
        v["renders"] += 1
        v["warnings"] += len(e.get("warnings") or [])
        v["latency_ms"].append(e.get("latency_ms", 0))
    rating_by_take = {r.get("take_id"): r for r in ratings if r.get("take_id")}
    stars_by_voice: dict[str, list[int]] = {}
    for e in renders:
        r = rating_by_take.get(e.get("take_id"))
        if r:
            stars_by_voice.setdefault(e.get("speaker", "?"), []).append(r["stars"])
    for k, v in by_voice.items():
        ls = v.pop("latency_ms")
        v["avg_latency_ms"] = int(sum(ls) / len(ls)) if ls else None
        s = stars_by_voice.get(k, [])
        v["avg_stars"] = round(sum(s) / len(s), 2) if s else None
        v["ratings"] = len(s)
    tag_counts: dict[str, int] = {}
    for e in renders:
        td = e.get("tags_detected") or {}
        for t in (td.get("emotions") or []) + (td.get("sounds") or []):
            tag_counts[t] = tag_counts.get(t, 0) + 1
    warn_counts: dict[str, int] = {}
    for e in renders:
        for w in e.get("warnings") or []:
            warn_counts[str(w)] = warn_counts.get(str(w), 0) + 1
    report = {
        "project": "KathaStage",
        "track": "Beta Testers",
        "model": MODEL_LABEL,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "renders": len(renders),
            "errors": len(errors),
            "ratings": len(ratings),
            "avg_stars": round(sum(r["stars"] for r in ratings) / len(ratings), 2) if ratings else None,
            "latency_ms": {"avg": int(sum(lat) / len(lat)) if lat else None, "p50": pct(0.5), "p95": pct(0.95),
                           "min": lat[0] if lat else None, "max": lat[-1] if lat else None},
            "renders_with_warnings": sum(1 for e in renders if e.get("warnings")),
            "total_chars": sum(e.get("char_count", 0) for e in renders),
        },
        "by_voice": by_voice,
        "tag_usage": tag_counts,
        "warnings": warn_counts,
        "ratings": ratings,
        "errors": errors,
        "renders": renders,
    }
    if download:
        return JSONResponse(report, headers={"Content-Disposition": "attachment; filename=kathastage_beta_report.json"})
    return report


# ---------------------------------------------------------------- beta lab
def load_lab() -> dict[str, Any]:
    if not LAB_RESULTS.exists():
        raise HTTPException(404, "No lab results yet. Run stress_suite.py first.")
    return json.loads(LAB_RESULTS.read_text(encoding="utf-8"))


@app.get("/lab")
def lab():
    return FileResponse(STATIC_DIR / "lab.html")


@app.get("/api/lab/results")
def lab_results(download: bool = False):
    headers = {"Content-Disposition": 'attachment; filename="kathastage_beta_lab.json"'} if download else None
    return JSONResponse(load_lab(), headers=headers)


@app.get("/api/lab/report.md")
def lab_report():
    return Response(build_report(load_lab()), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="kathastage_beta_test_report.md"'})


@app.get("/lab-audio/{name}")
def lab_audio(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.wav", name):
        raise HTTPException(404, "Lab clip not found")
    path = LAB_AUDIO_DIR / name
    if path.exists():
        return FileResponse(path, media_type="audio/wav")
    mp3 = LAB_AUDIO_DIR / (name[:-4] + ".mp3")
    if mp3.exists():
        return FileResponse(mp3, media_type="audio/mpeg")
    raise HTTPException(404, "Lab clip not found")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
