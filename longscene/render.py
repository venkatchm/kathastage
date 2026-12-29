"""Render the translated long scenes with Sarvam's latest TTS model, native voices. Cached per clip."""
import base64, json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP))
import app as studio
import stress_suite as ss

AUDIO = HERE / "audio"
AUDIO.mkdir(exist_ok=True)
ss.AUDIO = AUDIO
ss.OUT = HERE / "runs.json"  # never write to the app lab_results.json
LOG = HERE / "runs.json"
db = json.loads(LOG.read_text()) if LOG.exists() else {"calls": {"tts_attempts": 0, "tts_ok": 0, "tts_errors": 0, "stt_attempts": 0, "stt_ok": 0, "stt_errors": 0}, "errors": [], "clips": {}, "stt": {}}

def save():
    LOG.write_text(json.dumps(db, ensure_ascii=False, indent=1))

def jobs(takes=(1,)):
    S = json.loads((HERE / "scripts.json").read_text())["scripts"]
    out = []
    for lang, s in S.items():
        for t in takes:
            for i, c in enumerate(s["chunks"], 1):
                cid = f"L_{lang[:2]}_chunk{i}" + ("" if t == 1 else f"_take{t}")
                out.append({"id": cid, "language_code": lang, "speaker": s["speaker"], "chunk": i, "take": t, "text": c})
    return out

def main():
    takes = tuple(int(x) for x in sys.argv[1].split(",")) if len(sys.argv) > 1 else (1,)
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    for j in jobs(takes):
        if only and j["id"] not in only:
            continue
        ss.tts(db, j)
        save()
    print(json.dumps(db["calls"]))

if __name__ == "__main__":
    main()
