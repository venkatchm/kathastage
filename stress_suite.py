"""Reusable stress-test runner for Sarvam's latest TTS model.

  SARVAM_TTS_MODEL=... python stress_suite.py            # runs only what is missing, then analyses
  SARVAM_TTS_MODEL=... python stress_suite.py --suite 2  # one suite (0 = untagged controls)
  python stress_suite.py --analyze-only                  # no API calls, recompute metrics from saved WAVs

Reads SARVAM (or SARVAM_API_KEY) and SARVAM_TTS_MODEL from the environment. Neither is
written to disk. Every clip is saved in lab_audio/, every result in lab_results.json.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import statistics as st
import threading
import time
import unicodedata
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import app as studio
from stress_prompts import CONTROLS, MONOLOGUE, STABILITY, TAG_TESTS, CODEMIX, VOICES

BASE = Path(__file__).resolve().parent
AUDIO = BASE / "lab_audio"
AUDIO.mkdir(exist_ok=True)
OUT = BASE / "lab_results.json"
ALIGN = BASE / "lab_alignment.json"   # written by align_tags.py
LABEL = studio.MODEL_LABEL
MAX_TTS, MAX_STT = 75, 25          # hard stop, counts every attempt including retries
SILENCE_DB = -40.0
# Flag thresholds. They are judgement calls, listed on the /lab page.
WHISPER_VOICED, LEVEL_JUMP_DB, LONG_SLOT_SEC, MIN_SOUND_SEC = 0.70, 6.0, 3.0, 0.25
STT_MODEL = "saaras:v4"
TAG_RE = re.compile(r"</?[a-zA-Z]+>|\[[A-Za-z]+\]")
SOUND_RE = studio.SOUND_RE
LITERAL = re.compile(r"\b(laugh\w*|sigh\w*|whisper\w*|cry|crying|cough\w*|shout\w*|confused|lust)\b"
                     r"|लाफ|साई\b|व्हिस्पर|विस्पर|कफ़?\b|शाउट|कन्फ्यूज्ड|லாஃப்|விஸ்பர்", re.I)

lock = threading.Lock()


def scrub(value) -> str:
    """The private model id must never reach a file, even inside an API message."""
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    m = os.environ.get("SARVAM_TTS_MODEL")
    return s.replace(m, LABEL) if m else s


def load() -> dict:
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"clips": {}, "stt": {}, "calls": {"tts_attempts": 0, "tts_ok": 0, "tts_errors": 0,
            "stt_attempts": 0, "stt_ok": 0, "stt_errors": 0}, "errors": []}


def save(db: dict) -> None:
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)


# ------------------------------------------------------------------ acoustics
def read_pcm(src) -> tuple[np.ndarray, int]:
    with wave.open(src if hasattr(src, "read") else str(src), "rb") as w:
        assert w.getsampwidth() == 2, "expected 16-bit PCM"
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
        return x, w.getframerate()


def write_pcm(path_or_buf, x: np.ndarray, sr: int) -> None:
    with wave.open(path_or_buf if hasattr(path_or_buf, "write") else str(path_or_buf), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def db_(v: float) -> float:
    return float(20 * np.log10(max(v, 1e-6)))


def frames_of(x, sr, win=0.04, hop=0.01):
    n, h = int(sr * win), int(sr * hop)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    idx = np.arange(n)[None, :] + h * np.arange(1 + (len(x) - n) // h)[:, None]
    return x[idx]


def analyze(x: np.ndarray, sr: int) -> dict:
    f = frames_of(x, sr)
    lev = 20 * np.log10(np.maximum(np.sqrt((f ** 2).mean(axis=1)), 1e-6))
    loud = lev >= SILENCE_DB
    # normalised autocorrelation, 40 ms Hann frames, 75-500 Hz
    n = f.shape[1]
    win = np.hanning(n)
    g = (f - f.mean(axis=1, keepdims=True)) * win
    nfft = 2 ** int(np.ceil(np.log2(2 * n)))
    ac = np.fft.irfft(np.abs(np.fft.rfft(g, nfft)) ** 2)[:, :n]
    wac = np.fft.irfft(np.abs(np.fft.rfft(win, nfft)) ** 2)[:n]
    r = ac / np.maximum(ac[:, :1], 1e-12) / np.maximum(wac / wac[0], 1e-3)
    lo, hi = int(sr / 500), int(sr / 75)
    seg = r[:, lo:hi + 1]
    best = seg.max(axis=1)
    # take the shortest lag within 90% of the maximum, to avoid octave-down errors
    ismax = np.zeros_like(seg, bool)
    ismax[:, 1:-1] = (seg[:, 1:-1] >= seg[:, :-2]) & (seg[:, 1:-1] >= seg[:, 2:])
    cand = ismax & (seg >= 0.9 * best[:, None])
    lag = np.where(cand.any(axis=1), cand.argmax(axis=1), seg.argmax(axis=1)) + lo
    voiced = loud & (best > 0.55)
    f0 = sr / lag[voiced]
    return {
        "duration_sec": round(len(x) / sr, 3),
        "rms_dbfs": round(db_(np.sqrt((x ** 2).mean())), 2),
        "speech_rms_dbfs": round(db_(np.sqrt((f[loud] ** 2).mean())), 2) if loud.any() else None,
        "peak_dbfs": round(db_(np.abs(x).max()), 2),
        "mean_f0_hz": round(float(f0.mean()), 1) if len(f0) else None,
        "median_f0_hz": round(float(np.median(f0)), 1) if len(f0) else None,
        "std_f0_hz": round(float(f0.std()), 1) if len(f0) else None,
        "voiced_ratio": round(float(voiced.sum() / max(loud.sum(), 1)), 3),
        "silence_ratio": round(float((~loud).mean()), 3),
    }


# ------------------------------------------------------------------ API calls
_client = None


def client():
    global _client
    with lock:
        if _client is None:
            from sarvamai import SarvamAI
            _client = SarvamAI(api_subscription_key=studio.api_key(), timeout=90)
        return _client


def attempt(db, kind, cap, fn, ref):
    """Run one API call with at most one retry on busy statuses; every attempt is counted."""
    for n in range(2):
        with lock:
            if db["calls"][kind + "_attempts"] >= cap:
                raise RuntimeError(f"{kind} budget of {cap} attempts reached")
            db["calls"][kind + "_attempts"] += 1
        t0 = time.perf_counter()
        try:
            r = fn()
            ms = int((time.perf_counter() - t0) * 1000)
            with lock:
                db["calls"][kind + "_ok"] += 1
            return r, ms, None
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            code = getattr(e, "status_code", None)
            body = getattr(e, "body", None)
            err = {"kind": kind, "ref": ref, "status_code": code, "latency_ms": ms,
                   "detail": scrub(body if body is not None else f"{type(e).__name__}: {e}")[:600]}
            with lock:
                db["calls"][kind + "_errors"] += 1
                db["errors"].append(err)
            if code in (429, 503, 504) and n == 0:
                time.sleep(4)
                continue
            return None, ms, err


NO_RETRY = {"max_retries": 0}


def tts(db, job) -> None:
    old = db["clips"].get(job["id"])
    if old and old["text"] == job["text"] and old["speaker"] == job["speaker"] and old.get("file"):
        old.update({k: v for k, v in job.items()})
        return
    r, ms, err = attempt(db, "tts", MAX_TTS, lambda: client().text_to_speech.convert(
        text=job["text"], language_code=job["language_code"], model=os.environ["SARVAM_TTS_MODEL"],
        speaker=job["speaker"], speech_sample_rate=studio.TARGET_RATE, output_audio_codec="wav",
        request_options=NO_RETRY), job["id"])
    rec = {**job, "chars": len(job["text"]), "latency_ms": ms, "request_id": None, "warnings": [],
           "file": None, "error": err, "ts": datetime.now(timezone.utc).isoformat()}
    if r is not None:
        rec["request_id"] = getattr(r, "request_id", None)
        rec["warnings"] = [scrub(w) for w in (getattr(r, "warnings", None) or [])]
        rec["file"] = job["id"] + ".wav"
        (AUDIO / rec["file"]).write_bytes(base64.b64decode(r.audios[0]))
    with lock:
        db["clips"][job["id"]] = rec
        save(db)
    print(job["id"], ms, "ms", rec["warnings"] or "", "ERROR " + str(err) if err else "", flush=True)


def stt(db, sid, clip_ids, lang, mode="transcribe") -> None:
    """Transcribe one clip, or several same-language clips joined with 1 s of silence."""
    if sid in db["stt"] and db["stt"][sid].get("transcript") is not None and db["stt"][sid]["clips"] == clip_ids:
        return
    parts, offs, pos, sr = [], [], 0.0, studio.TARGET_RATE
    for cid in clip_ids:
        x, sr = read_pcm(AUDIO / db["clips"][cid]["file"])
        offs.append([round(pos, 3), round(pos + len(x) / sr, 3)])
        parts += [x, np.zeros(sr)]
        pos += len(x) / sr + 1.0
    buf = io.BytesIO()
    write_pcm(buf, np.concatenate(parts[:-1]), sr)
    r, ms, err = attempt(db, "stt", MAX_STT, lambda: client().speech_to_text.transcribe(
        file=(sid + ".wav", buf.getvalue(), "audio/wav"), model=STT_MODEL, mode=mode, language_code=lang,
        request_options=NO_RETRY), sid)
    rec = {"clips": clip_ids, "offsets": offs, "language_code": lang, "mode": mode, "latency_ms": ms, "error": err,
           "transcript": None, "request_id": None}
    if r is not None:
        rec["transcript"] = r.transcript
        rec["request_id"] = getattr(r, "request_id", None)
    with lock:
        db["stt"][sid] = rec
        save(db)
    print("STT", sid, ms, "ms", (rec["transcript"] or str(err))[:160], flush=True)


# ------------------------------------------------------------------ text metrics
def norm_words(t: str) -> list[str]:
    t = unicodedata.normalize("NFC", TAG_RE.sub(" ", t)).lower().replace("़", "").replace("\u200d", "").replace("\u200c", "")
    t = "".join(c if unicodedata.category(c)[0] in "LMN" else ("" if c in "'’" else " ") for c in t)
    return t.split()


def edit(a, b) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


def best_scores(refs, hyp):
    h = norm_words(hyp)
    out = []
    for ref in refs:
        r = norm_words(ref)
        rc, hc = "".join(r), "".join(h)
        out.append((round(edit(r, h) / max(len(r), 1), 3), round(edit(rc, hc) / max(len(rc), 1), 3), ref))
    return min(out, key=lambda o: (o[1], o[0]))


def split_transcript(transcript, scripts):
    """Cut the transcript of a joined recording into one piece per clip (minimum total edit distance)."""
    raw = transcript.split()
    refs = ["".join(norm_words(s)) for s in scripts]
    cum = np.cumsum([len(r) for r in refs]) / sum(len(r) for r in refs)
    n = len(raw)
    best = {0: (0, [])}
    for i, r in enumerate(refs):
        ends = [n] if i == len(refs) - 1 else range(max(0, int(cum[i] * n) - 6), min(n, int(cum[i] * n) + 6) + 1)
        nxt = {}
        for e in ends:
            for s, (cost, cuts) in best.items():
                if s <= e:
                    c = cost + edit(r, "".join(norm_words(" ".join(raw[s:e]))))
                    if e not in nxt or c < nxt[e][0]:
                        nxt[e] = (c, cuts + [(s, e)])
        best = nxt
    return [" ".join(raw[s:e]) for s, e in best[n][1]]


def tag_slot(a, x, sr) -> dict:
    """What is in the audio between the last word before the sound tag and the first word after it."""
    t0, t1 = a["pre_end"] + (0.06 if a["pre_end"] else 0), a["post_start"]
    out = {"slot_sec": round(t1 - a["pre_end"], 2), "span": [round(t0, 2), round(t1, 2)], "sound_sec": 0.0}
    s = x[int(t0 * sr):int(t1 * sr)]
    if len(s) >= sr * 0.04:
        f = frames_of(s, sr)
        lev = 20 * np.log10(np.maximum(np.sqrt((f ** 2).mean(axis=1)), 1e-6))
        out["sound_sec"] = round(float((lev >= SILENCE_DB).sum() * 0.01), 2)
        out["slot_voiced_ratio"] = analyze(s, sr)["voiced_ratio"]
    out["verdict"] = "sound_present" if out["sound_sec"] >= MIN_SOUND_SEC else "near_silent"
    return out


def before_after(a, x, sr) -> dict | None:
    """Voicing and level of the words before the sound tag vs after it (the opening 'shh' is skipped)."""
    w, n = a["words"], a["tag_index"]
    if not n:
        return None
    first = 1 if n > 1 and re.fullmatch(r"s[a-z']*h?", w[0][0]) and len(w[0][0]) <= 5 else 0
    seg = lambda p, q: analyze(x[int(p * sr):int(q * sr)], sr)
    b, c = seg(w[first][1], a["pre_end"]), seg(a["post_start"], w[-1][2] + 0.1)
    return {"voiced_before": b["voiced_ratio"], "voiced_after": c["voiced_ratio"], "level_before_db": b["speech_rms_dbfs"], "level_after_db": c["speech_rms_dbfs"],
            "level_jump_db": round(c["speech_rms_dbfs"] - b["speech_rms_dbfs"], 1), "f0_before_hz": b["median_f0_hz"], "f0_after_hz": c["median_f0_hz"]}


# ------------------------------------------------------------------ job lists
def jobs() -> list[dict]:
    out = []
    for i, (lang, tag, text) in enumerate(TAG_TESTS):
        slug = re.sub(r"[^a-z]+", "_", tag.lower()).strip("_")
        out.append({"id": f"s1_{lang[:2]}_{slug}", "suite": 1, "language_code": lang, "speaker": VOICES[lang], "tag": tag, "text": text})
    for cid, lang, of, text in CONTROLS:
        out.append({"id": cid, "suite": 0, "language_code": lang, "speaker": VOICES[lang], "tag": "untagged control", "control_for": of, "text": text})
    for pid, lang, spk, tag, text in STABILITY:
        for t in (1, 2, 3):
            out.append({"id": f"s2_{pid}_take{t}", "suite": 2, "prompt": pid, "take": t, "language_code": lang, "speaker": spk, "tag": tag, "text": text})
    for i, c in enumerate(studio.chunk_text(MONOLOGUE["text"]), 1):
        out.append({"id": f"s3_chunk{i}", "suite": 3, "chunk": i, "language_code": MONOLOGUE["language_code"], "speaker": MONOLOGUE["speaker"],
                    "tag": " ".join(dict.fromkeys(m.group(0) for m in TAG_RE.finditer(c))), "text": c})
    for p in CODEMIX:
        for v in p["variants"]:
            out.append({"id": f"s4_{p['pair']}_{v['key']}", "suite": 4, "pair": p["pair"], "pair_title": p["title"], "variant": v["label"], "variant_key": v["key"],
                        "language_code": p["language_code"], "speaker": p["speaker"], "tag": p["tag"], "text": v["text"], "refs": v["refs"], "stt_mode": v.get("mode", "transcribe")})
    assert len({j["id"] for j in out}) == len(out)
    assert all(len(j["text"]) <= 500 for j in out)
    return out


def plan_stt(db):
    """One joined call per language for Suite 1, one call per clip for Suite 4."""
    plan = []
    c = db["clips"]
    for lang in VOICES:
        pool = [k for k, v in c.items() if v["suite"] in (0, 1) and v["language_code"] == lang and v.get("file")]
        pool.sort(key=lambda k: (0 if SOUND_RE.search(c[k]["text"]) else 1 if c[k]["suite"] == 0 else 2, k))
        pick, tot = [], 0.0
        for k in pool:
            d = analyze_cached(db, k)["duration_sec"] + 1
            if tot + d <= 29:
                pick.append(k); tot += d
        if pick:
            plan.append((f"stt_s1_{lang[:2]}", pick, lang, "transcribe"))
    for k, v in c.items():
        if v["suite"] == 4 and v.get("file"):
            plan.append((f"stt_{k}", [k], v["language_code"], v["stt_mode"]))
    return plan


_pcm: dict = {}


def analyze_cached(db, k):
    if k not in _pcm:
        x, sr = read_pcm(AUDIO / db["clips"][k]["file"])
        _pcm[k] = (x, sr, analyze(x, sr))
    return _pcm[k][2]


# ------------------------------------------------------------------ analysis
def spread(v):
    v = [a for a in v if a is not None]
    return round(max(v) - min(v), 3) if v else None


def summarize(db) -> None:
    c = db["clips"]
    aligned = json.loads(ALIGN.read_text(encoding="utf-8")) if ALIGN.exists() else {}
    for k, v in c.items():
        for f in ("transcript", "tag_slot", "literal_tag_words", "wer", "cer", "ref_used", "stt_request_id", "delivery", "flags", "full_scale_run"):
            v.pop(f, None)
        if not v.get("file"):
            v["status"], v["flags"] = "error", ["API error"]
            continue
        v.update(analyze_cached(db, k))
        x, sr, _ = _pcm[k]
        if k in aligned:
            v["tag_slot"] = tag_slot(aligned[k], x, sr)
            v["delivery"] = before_after(aligned[k], x, sr)
        full = np.flatnonzero(np.diff(np.r_[0, (np.abs(x) >= 0.9997).astype(int), 0]))
        v["full_scale_run"] = int((full[1::2] - full[::2]).max()) if len(full) else 0
    for sid, s in db["stt"].items():
        s.pop("words", None)
        if s.get("transcript") is None:
            continue
        parts = [s["transcript"]] if len(s["clips"]) == 1 else split_transcript(s["transcript"], [c[i]["text"] for i in s["clips"]])
        for cid, part in zip(s["clips"], parts):
            v = c[cid]
            v["transcript"], v["stt_request_id"], v["stt_joined"] = part, s["request_id"], len(s["clips"]) > 1
            v["wer"], v["cer"], v["ref_used"] = best_scores(v.get("refs") or [v["text"]], part)
            v["ref_used"] = " ".join(TAG_RE.sub(" ", v["ref_used"]).split())
            v["literal_tag_words"] = [m.group(0) for m in LITERAL.finditer(part) if m.group(0).lower() not in norm_words(v["text"])]
    for v in c.values():
        if not v.get("file"):
            continue
        fl, dl, slot = [], v.get("delivery"), v.get("tag_slot")
        tagged = v["suite"] != 0
        if v["duration_sec"] < 0.8: fl.append("clip shorter than 0.8 s")
        if v["silence_ratio"] > 0.6: fl.append(f"{v['silence_ratio']:.0%} of frames below -40 dBFS")
        if v.get("literal_tag_words"): fl.append("tag word heard by speech-to-text: " + ", ".join(v["literal_tag_words"]))
        if tagged and slot and slot["verdict"] == "near_silent": fl.append("no sound found where the sound tag was placed")
        if tagged and slot and slot["slot_sec"] > LONG_SLOT_SEC: fl.append(f"sound tag adds a {slot['slot_sec']:.1f} s break between the sentences")
        if tagged and dl and "<whisper>" in v["text"] and dl["voiced_before"] >= WHISPER_VOICED: fl.append(f"whispered line is still {dl['voiced_before']:.0%} voiced")
        if tagged and dl and dl["level_jump_db"] >= LEVEL_JUMP_DB: fl.append(f"voice is {dl['level_jump_db']:.1f} dB louder after the sound tag")
        if v["full_scale_run"] >= 3: fl.append("clipped samples")
        v["flags"] = fl
        v["status"] = "anomaly" if fl else "warning" if v["warnings"] else "ok"

    # Suite 2
    s2 = []
    for pid, lang, spk, tag, text in STABILITY:
        t = [c[f"s2_{pid}_take{n}"] for n in (1, 2, 3) if c.get(f"s2_{pid}_take{n}", {}).get("file")]
        if not t: continue
        dur = [a["duration_sec"] for a in t]
        s2.append({"prompt": pid, "language_code": lang, "speaker": spk, "tag": tag, "text": text, "takes": [a["id"] for a in t],
                   "duration_spread_sec": spread(dur), "duration_spread_pct": round(100 * (max(dur) - min(dur)) / st.mean(dur), 1),
                   "rms_spread_db": spread([a["rms_dbfs"] for a in t]), "f0_spread_hz": spread([a["mean_f0_hz"] for a in t]),
                   "takes_with_warnings": sum(bool(a["warnings"]) for a in t)})
    # Suite 3: 2 s edge windows at each seam, compared with the same jump inside chunks
    ch = [v for v in c.values() if v["suite"] == 3 and v.get("file")]
    ch.sort(key=lambda v: v["chunk"])
    s3 = {}
    if ch:
        def act(k):   # drop frames below -40 dBFS so pauses do not count as level changes
            x, sr, _ = _pcm[k]; f = frames_of(x, sr)[::4]
            f = f[np.sqrt((f ** 2).mean(axis=1)) >= 10 ** (SILENCE_DB / 20)]
            return f.reshape(-1), sr
        A = [act(v["id"]) for v in ch]
        lv = lambda y: db_(np.sqrt((y ** 2).mean()))
        inner = []
        for y, sr in A:
            n = 2 * sr
            inner += [abs(lv(y[p + n:p + 2 * n]) - lv(y[p:p + n])) for p in range(0, len(y) - 2 * n + 1, n)]
        seams = []
        for i in range(1, len(ch)):
            (p, sr), (q, _) = A[i - 1], A[i]
            m, n = analyze(p[-2 * sr:], sr), analyze(q[:2 * sr], sr)
            seams.append({"from": i, "to": i + 1, "chunk_rms_jump_db": round(abs(ch[i]["rms_dbfs"] - ch[i - 1]["rms_dbfs"]), 2),
                          "edge_level_jump_db": round(lv(q[:2 * sr]) - lv(p[-2 * sr:]), 2),
                          "edge_median_f0_before_hz": m["median_f0_hz"], "edge_median_f0_after_hz": n["median_f0_hz"]})
        for v in ch:
            v["spoken_chars"] = len(" ".join(TAG_RE.sub(" ", v["text"]).split()))
            v["chars_per_sec"] = round(v["spoken_chars"] / v["duration_sec"], 2)
        curve, whole = [], None
        gap, xs, seam_t, pos = np.zeros(int(0.18 * studio.TARGET_RATE)), [], [], 0
        for i, v in enumerate(ch):
            x, sr, _ = _pcm[v["id"]]
            if i:
                xs.append(gap); pos += len(gap); seam_t.append(round(pos / sr, 2))
            xs.append(x); pos += len(x)
        whole = np.concatenate(xs)
        write_pcm(AUDIO / "s3_stitched.wav", whole, sr)
        h = sr // 2
        curve = [round(max(db_(np.sqrt((whole[p:p + h] ** 2).mean())), -60), 1) for p in range(0, len(whole) - h + 1, h)]
        s3 = {"text": MONOLOGUE["text"], "total_chars": len(MONOLOGUE["text"]), "speaker": MONOLOGUE["speaker"], "language_code": MONOLOGUE["language_code"],
              "chunks": [v["id"] for v in ch], "seams": seams, "stitched_file": "s3_stitched.wav", "stitched_sec": round(pos / sr, 2), "level_curve_step_sec": 0.5, "level_curve_db": curve, "seam_times_sec": seam_t,
              "within_chunk_jump_median_db": round(float(np.median(inner)), 2), "within_chunk_jump_max_db": round(float(max(inner)), 2),
              "within_chunk_windows": len(inner)}
    # Suite 4
    s4 = [{"pair": p["pair"], "title": p["title"], "note": p["note"], "clips": [f"s4_{p['pair']}_{v['key']}" for v in p["variants"]]} for p in CODEMIX]
    # Tag scorecard, over every tagged clip in every suite
    by_tag = {}
    for v in c.values():
        s = v.get("tag_slot")
        if v["suite"] and s:
            d = by_tag.setdefault(SOUND_RE.search(v["text"]).group(0).upper(), {"tested": 0, "sound_present": 0, "near_silent": 0, "slots": []})
            d["tested"] += 1; d[s["verdict"]] += 1; d["slots"].append(s["slot_sec"])
    for d in by_tag.values():
        sl = d.pop("slots")
        d["slot_min_sec"], d["slot_median_sec"], d["slot_max_sec"] = min(sl), round(st.median(sl), 2), max(sl)
    db["suite2"], db["suite3"], db["suite4"], db["tag_scorecard"] = s2, s3, s4, by_tag
    clips = [v for v in c.values() if v.get("file")]
    db["thresholds"] = {"silence_dbfs": SILENCE_DB, "whisper_voiced_ratio": WHISPER_VOICED, "level_jump_db": LEVEL_JUMP_DB, "long_slot_sec": LONG_SLOT_SEC, "min_sound_sec": MIN_SOUND_SEC}
    db["findings"] = findings(db)
    db["meta"] = {"model_label": LABEL, "stt_model": STT_MODEL, "analyzed_at": datetime.now(timezone.utc).isoformat(),
                  "clips": len(clips), "clips_with_warnings": sum(bool(v["warnings"]) for v in clips),
                  "clips_flagged": sum(v["status"] == "anomaly" for v in clips), "languages": len({v["language_code"] for v in clips}),
                  "audio_sec": round(sum(v["duration_sec"] for v in clips), 1), "chars": sum(v["chars"] for v in clips),
                  "latency_median_ms": int(st.median(v["latency_ms"] for v in clips)), "latency_max_ms": max(v["latency_ms"] for v in clips)}


def findings(db) -> list[dict]:
    """Headline findings, worded from the numbers in this file. Nothing here is typed in by hand."""
    c, out = db["clips"], []
    name = {l["code"]: l["name"].replace(" (India)", "") for l in studio.LANGUAGES}
    lang = lambda v: name[v["language_code"]]
    add = lambda kind, stat, title, detail, ids: out.append({"kind": kind, "stat": stat, "title": title, "detail": detail,
        "clips": ids, "request_ids": [c[i]["request_id"] for i in ids]})
    ok = [v for v in c.values() if v.get("file")]
    s1 = [v for v in ok if v["suite"] == 1]

    wh = sorted((v for v in s1 if "<whisper>" in v["text"] and v.get("delivery")), key=lambda v: v["delivery"]["voiced_before"])
    if wh:
        weak = [v for v in wh if v["delivery"]["voiced_before"] >= WHISPER_VOICED]
        ctl = {v["control_for"]: v["delivery"]["voiced_before"] for v in ok if v["suite"] == 0 and v.get("delivery")}
        cmp = "; ".join(f"{lang(c[k])} {c[k]['delivery']['voiced_before']:.0%} with the tag, {x:.0%} without" for k, x in ctl.items() if k in c)
        add("ugly", f"{len(weak)} of {len(wh)}", "whispered lines stayed almost fully voiced",
            f"A true whisper has almost no vocal-cord pitch. {lang(wh[0])} got there ({wh[0]['delivery']['voiced_before']:.0%} voiced); {', '.join(lang(v) for v in weak) or 'none'} stayed at {WHISPER_VOICED:.0%} or more. "
            f"Same line without the tag: {cmp}. Voices differ by language, so this is a result for each voice and language pair.", [v["id"] for v in (weak[::-1] + wh[:1])])
        j = sorted(wh, key=lambda v: -v["delivery"]["level_jump_db"])
        up = [v for v in j if v["delivery"]["level_jump_db"] > 0]
        cj = [v["delivery"]["level_jump_db"] for v in ok if v["suite"] == 0 and v.get("delivery")]
        add("ugly", f"+{j[0]['delivery']['level_jump_db']:.1f} dB", f"jump when the voice returns after <whisper> … [LAUGH] in {lang(j[0])}",
            f"The line after the laugh was louder in {len(up)} of {len(j)} languages (median +{st.median(v['delivery']['level_jump_db'] for v in j):.1f} dB); "
            f"{', '.join(f'''{lang(v)} +{v['delivery']['level_jump_db']:.1f}''' for v in j[:3])}. Untagged controls moved {min(cj):+.1f} to {max(cj):+.1f} dB. The <whisper> tag was never closed, so the whisper did not hold past the laugh.", [v["id"] for v in j[:3]])
    la = sorted((v for v in s1 if "[LAUGH]" in v["text"] and v.get("tag_slot")), key=lambda v: v["tag_slot"]["slot_sec"])
    if la:
        a, b = la[0], la[-1]
        add("ugly", f"{a['tag_slot']['slot_sec']:.1f}–{b['tag_slot']['slot_sec']:.1f} s", "for the same [LAUGH], depending on voice and language",
            f"Time from the last word before the laugh to the first word after it. {lang(b)} spent {b['tag_slot']['slot_sec']:.1f} s of a {b['duration_sec']:.1f} s clip there; {lang(a)} spent {a['tag_slot']['slot_sec']:.1f} s. Scene timing has to be checked clip by clip.", [b["id"], a["id"]])
    s2 = sorted(db["suite2"], key=lambda s: -s["duration_spread_pct"])
    if s2:
        t = s2[0]; d = [c[i]["duration_sec"] for i in t["takes"]]
        add("ugly", f"{t['duration_spread_pct']:.1f}%", f"length change across 3 identical {name[t['language_code']]} takes of {t['tag']}",
            f"The same request gave {min(d):.2f} s to {max(d):.2f} s. Across all {len(s2)} prompts the spread was {s2[-1]['duration_spread_pct']:.1f}% to {t['duration_spread_pct']:.1f}% in length and up to {max(s['rms_spread_db'] for s in s2):.1f} dB in loudness.", t["takes"])
    wn = [v for v in ok if v["warnings"]]
    if wn:
        add("ugly", f"{len(wn)} of {len(ok)}", "clips came back with an API warning", "; ".join(f"{lang(v)}, {v['tag']}: “{w}”" for v in wn for w in v["warnings"]) + ". One of two stacked emotions is thrown away; the audio is still returned as a success, so check the warnings field.", [v["id"] for v in wn])
    else:
        add("good", f"0 of {len(ok)}", "clips came back with an API warning", "", [])
    sc = db["tag_scorecard"]
    if sc:
        n, p = sum(d["tested"] for d in sc.values()), sum(d["sound_present"] for d in sc.values())
        heard = [v for v in ok if v["suite"] and v.get("transcript")]
        lit = [v for v in heard if v["literal_tag_words"]]
        cs = [v["tag_slot"]["sound_sec"] for v in ok if v["suite"] == 0 and v.get("tag_slot")]
        add("good" if p == n and not lit else "ugly", f"{p} of {n}", "sound tags produced a sound in the right place",
            "; ".join(f"{t} {d['sound_present']}/{d['tested']}" for t, d in sc.items()) + f". Untagged controls had at most {max(cs):.2f} s of sound there. Speech-to-text heard a tag word read aloud in {len(lit)} of {len(heard)} tagged clips it checked. Whether each sound is a convincing laugh or cry still needs your ear.", [min((v for v in s1 if v.get("tag_slot")), key=lambda v: v["tag_slot"]["sound_sec"])["id"]])
    s4 = [v for v in ok if v["suite"] == 4 and v.get("wer") is not None]
    if s4:
        z = [v for v in s4 if v["wer"] == 0]
        rom = [v for v in s4 if v["variant_key"] in ("roman", "mixed")]
        add("good" if len(z) == len(s4) else "ugly", f"{len(z)} of {len(s4)}", "script and code-mix clips came back word for word",
            f"Romanised and code-mixed lines averaged {st.mean(v['wer'] for v in rom):.0%} round-trip word error, native and control lines {st.mean(v['wer'] for v in s4 if v not in rom):.0%}. "
            "Speech-to-text can repair a mispronounced word from context, so this shows the words are intelligible, not that the accent is right.", [v["id"] for v in s4 if v["variant_key"] in ("roman", "names")])
    s3 = db["suite3"]
    if s3:
        e = [abs(x["edge_level_jump_db"]) for x in s3["seams"]]; cps = [c[i]["chars_per_sec"] for i in s3["chunks"]]
        f0 = [c[i]["mean_f0_hz"] for i in s3["chunks"]]
        inside = max(e) <= s3["within_chunk_jump_max_db"]
        add("good" if inside else "ugly", f"{max(e):.1f} dB", f"largest level step at a 500-character seam",
            f"The {len(e)} seams measured {', '.join(f'{x:.1f}' for x in e)} dB. Inside a single chunk the voice moves {s3['within_chunk_jump_median_db']:.1f} dB in a typical 2 s step and up to {s3['within_chunk_jump_max_db']:.1f} dB. "
            f"Pace held at {min(cps):.1f}–{max(cps):.1f} characters per second and mean pitch at {min(f0):.0f}–{max(f0):.0f} Hz. One monologue, one voice.", s3["chunks"])
    sh = [(c[v["control_for"]], v) for v in ok if v["suite"] == 0 and "shout" in v["control_for"] and c.get(v["control_for"], {}).get("file")]
    if sh:
        add("good", " / ".join(f"+{100 * (a['median_f0_hz'] / b['median_f0_hz'] - 1):.0f}%" for a, b in sh), "pitch lift from <shout> over the same untagged line",
            "; ".join(f"{lang(a)}: {b['median_f0_hz']:.0f} to {a['median_f0_hz']:.0f} Hz and {a['speech_rms_dbfs'] - b['speech_rms_dbfs']:+.1f} dB" for a, b in sh) + ".", [a["id"] for a, _ in sh])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", type=int, choices=range(5))
    ap.add_argument("--analyze-only", action="store_true")
    ap.add_argument("--no-stt", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-tts", type=int, default=MAX_TTS, help="stop after this many TTS attempts in total, past runs included")
    ap.add_argument("--max-stt", type=int, default=MAX_STT)
    a = ap.parse_args()
    globals().update(MAX_TTS=a.max_tts, MAX_STT=a.max_stt)
    db = load()
    todo = [j for j in jobs() if a.suite is None or j["suite"] == a.suite]
    if a.dry_run:
        from collections import Counter
        print(Counter(j["suite"] for j in todo), len(todo), [len(j["text"]) for j in todo if j["suite"] == 3]); return
    if not a.analyze_only:
        if not studio.api_key() or not studio.tts_model():
            raise SystemExit("Set SARVAM (or SARVAM_API_KEY) and SARVAM_TTS_MODEL first.")
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(lambda j: tts(db, j), todo))
        if not a.no_stt:
            for args in plan_stt(db):
                stt(db, *args)
    summarize(db)
    save(db)
    print(json.dumps({"calls": db["calls"], "meta": db["meta"], "errors": db["errors"]}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
