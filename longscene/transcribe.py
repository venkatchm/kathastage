"""Transcribe STT parts with saaras:v4 (evaluation only). Cached."""
import json, sys, time
import os
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app as studio

LOG = HERE / "runs.json"
db = json.loads(LOG.read_text())
manifest = json.loads((HERE / "stt_parts.json").read_text())
from sarvamai import SarvamAI
c = None

def lang_of(stem):
    if stem.startswith("s3_"):
        return "en-IN"
    return {"ta": "ta-IN", "te": "te-IN", "kn": "kn-IN"}[stem.split("_")[1]]

for stem, parts in manifest.items():
    for p in parts:
        sid = p["file"][:-4]
        if sid in db["stt"] and db["stt"][sid].get("transcript") is not None:
            continue
        part = HERE / "stt_parts" / p["file"]
        if not part.exists():
            print("Skipping missing audio:", part.name)
            continue
        data = part.read_bytes()
        if c is None:
            c = SarvamAI(api_subscription_key=os.environ["SARVAM"], timeout=90)
        db["calls"]["stt_attempts"] += 1
        t0 = time.perf_counter()
        try:
            r = c.speech_to_text.transcribe(file=(p["file"], data, "audio/wav"), model="saaras:v4", mode="transcribe",
                                            language_code=lang_of(stem), with_timestamps=True, request_options={"max_retries": 0})
            db["calls"]["stt_ok"] += 1
            ts = getattr(r, "timestamps", None)
            db["stt"][sid] = {"clip": stem, "start": p["start"], "end": p["end"], "transcript": r.transcript,
                              "request_id": getattr(r, "request_id", None),
                              "timestamps": ts.dict() if hasattr(ts, "dict") else (ts.model_dump() if hasattr(ts, "model_dump") else ts),
                              "latency_ms": int((time.perf_counter() - t0) * 1000)}
        except Exception as e:
            db["calls"]["stt_errors"] += 1
            db["errors"].append({"kind": "stt", "ref": sid, "detail": str(getattr(e, "body", e))[:400]})
            print("ERR", sid, str(getattr(e, "body", e))[:200])
        LOG.write_text(json.dumps(db, ensure_ascii=False, indent=1))
print(json.dumps(db["calls"]), "stt records", len(db["stt"]))
