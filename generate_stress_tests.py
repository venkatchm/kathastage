"""Generate a small TTS stress-test set with Sarvam 105B.

    python generate_stress_tests.py
    python generate_stress_tests.py --render      # also synthesize one line per language

Saved results are reused. The API key is read from SARVAM; the TTS model id comes from SARVAM_TTS_MODEL.
"""
import argparse, base64, json, os, re, subprocess, time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "generated_tests"
DATA = OUT / "test_set.json"
MODEL = "sarvam-105b"
LANGUAGES = {
    "hi-IN": ("Hindi", "mukul_hi_suspense"),
    "bn-IN": ("Bengali", "bimal_bn_suspense"),
    "mr-IN": ("Marathi", "mrunal_mr_narration"),
}
CATEGORIES = ["punctuation", "numbers", "code_mixed", "pronunciation"]

PROMPT = """Write four original, natural, short spoken sentences in {language} to stress-test a text-to-speech system.
Use the language's native script. Write everyday dialogue, not narration.
Use each of these categories exactly once:
- punctuation: two clauses separated by a semicolon followed by a space, to check whether the voice pauses there.
- numbers: include a price, date or time written with digits, such as Rs. 2.50 or 10:45.
- code_mixed: mix the native language with two or three English words written in Latin letters.
- pronunciation: include an everyday word or place name that is easy to mispronounce.
Keep each sentence under 140 characters. Do not quote existing books or films.
Return only a JSON array of objects with "category", "text", and "check", where "check" is a short English note saying what a listener should check."""


def save(db):
    OUT.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scrub(s):
    s = str(s)
    for name in ("SARVAM", "SARVAM_TTS_MODEL"):
        v = os.environ.get(name)
        if v:
            s = s.replace(v, "[redacted]")
    return s


def parse(content):
    content = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S).strip()
    a, b = content.find("["), content.rfind("]")
    if a < 0 or b < a:
        raise ValueError("The model did not return a JSON array")
    items = json.loads(content[a:b + 1])
    if not isinstance(items, list) or len(items) != 4:
        raise ValueError("Expected four test lines")
    for it in items:
        if not isinstance(it, dict) or it.get("category") not in CATEGORIES:
            raise ValueError("Invalid test category")
        if not isinstance(it.get("text"), str) or not it["text"].strip() or len(it["text"]) > 500:
            raise ValueError("Invalid test text")
    if sorted(it["category"] for it in items) != sorted(CATEGORIES):
        raise ValueError("Expected each category once")
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--languages", default=",".join(LANGUAGES), help="Comma-separated language codes")
    ap.add_argument("--render", action="store_true", help="Synthesize one punctuation line per language")
    args = ap.parse_args()
    langs = args.languages.split(",")
    for lang in langs:
        if lang not in LANGUAGES:
            raise SystemExit(f"Unsupported language: {lang}")
    db = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {
        "generator": MODEL,
        "note": "Machine-generated test lines. Review with a native speaker before judging TTS naturalness.",
        "languages": {}, "calls": []}
    from sarvamai import SarvamAI
    client = None

    def get_client():
        nonlocal client
        if client is None:
            key = os.environ.get("SARVAM")
            if not key:
                raise SystemExit("Set SARVAM first.")
            client = SarvamAI(api_subscription_key=key, timeout=90)
        return client

    for lang in langs:
        if lang in db["languages"] and db["languages"][lang].get("tests"):
            continue
        language = LANGUAGES[lang][0]
        c = get_client()
        call = {"kind": "chat", "language": lang, "ts": datetime.now(timezone.utc).isoformat(), "ok": False}
        db["calls"].append(call)
        t0 = time.perf_counter()
        try:
            r = c.chat.completions(
                model=MODEL,
                messages=[{"role": "user", "content": PROMPT.format(language=language)}],
                reasoning_effort=None, temperature=0.6, max_tokens=1200,
                request_options={"max_retries": 0})
            content = r.choices[0].message.content
            call["request_id"] = getattr(r, "id", None)
            usage = getattr(r, "usage", None)
            if usage is not None:
                call["usage"] = {k: getattr(usage, k, None) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
            call["api_ok"] = True
            items = parse(content)
            tests = []
            for i, it in enumerate(items, 1):
                tests.append({"id": f"{lang[:2]}_{i}_{it['category']}", "category": it["category"],
                              "text": scrub(it["text"]), "check": scrub(it.get("check", "")), "audio": None})
            db["languages"][lang] = {"speaker": LANGUAGES[lang][1], "tests": tests}
            call["ok"] = True
        except Exception as e:
            call["error"] = scrub(f"{type(e).__name__}: {e}")[:500]
            print(lang, "ERROR", call["error"])
        call["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        save(db)

    if args.render:
        model = os.environ.get("SARVAM_TTS_MODEL")
        if not model:
            raise SystemExit("Set SARVAM_TTS_MODEL to render audio.")
        for lang in langs:
            group = db["languages"].get(lang)
            if not group:
                continue
            test = next(t for t in group["tests"] if t["category"] == "punctuation")
            if test.get("audio"):
                continue
            call = {"kind": "tts", "language": lang, "test": test["id"], "chars": len(test["text"]),
                    "ts": datetime.now(timezone.utc).isoformat(), "ok": False}
            db["calls"].append(call)
            try:
                r = get_client().text_to_speech.convert(
                    text=test["text"], language_code=lang, model=model, speaker=group["speaker"],
                    speech_sample_rate=22050, output_audio_codec="wav", request_options={"max_retries": 0})
                wav = OUT / (test["id"] + ".wav")
                mp3 = OUT / (test["id"] + ".mp3")
                wav.write_bytes(base64.b64decode(r.audios[0]))
                try:
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
                                    "-map_metadata", "-1", "-codec:a", "libmp3lame", "-b:a", "64k", str(mp3)], check=True)
                finally:
                    wav.unlink(missing_ok=True)
                test["audio"] = mp3.name
                test["tts_warnings"] = [scrub(w) for w in (getattr(r, "warnings", None) or [])]
                test["tts_request_id"] = getattr(r, "request_id", None)
                call["ok"] = True
            except Exception as e:
                call["error"] = scrub(f"{type(e).__name__}: {e}")[:500]
                print(lang, "TTS ERROR", call["error"])
            save(db)

    for lang in langs:
        for t in db["languages"].get(lang, {}).get("tests", []):
            print(t["id"], t["text"], "|", t.get("audio") or "not rendered")


if __name__ == "__main__":
    main()
