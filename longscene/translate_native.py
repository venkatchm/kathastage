"""Native-script translation of the suite-3 monologue with sarvam-translate:v1 (Mayura output_script=fully-native fails for Tamil).
Back-translation to English with the same model, for checking. Cached."""
import json, re, sys
import os
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app as studio
from translate import sentences, split_tags, TAG
from stress_prompts import MONOLOGUE

CACHE = HERE / "translations_native.json"
db = json.loads(CACHE.read_text()) if CACHE.exists() else {"calls": {"translate_attempts": 0, "translate_ok": 0, "translate_errors": 0}, "errors": [], "langs": {}}

def translate(c, text, src, tgt):
    db["calls"]["translate_attempts"] += 1
    try:
        r = c.text.translate(input=text, source_language_code=src, target_language_code=tgt, model="sarvam-translate:v1", request_options={"max_retries": 0})
        db["calls"]["translate_ok"] += 1
        return r.translated_text
    except Exception as e:
        db["calls"]["translate_errors"] += 1
        db["errors"].append(str(getattr(e, "body", e))[:300])
        return None

def main():
    from sarvamai import SarvamAI
    c = SarvamAI(api_subscription_key=os.environ["SARVAM"], timeout=90)
    sents = sentences(MONOLOGUE["text"])
    for lang in ["ta-IN", "te-IN", "kn-IN"]:
        L = db["langs"].setdefault(lang, {"fwd": {}, "back": {}})
        for i, s in enumerate(sents):
            key = str(i)
            if L["fwd"].get(key):
                continue
            pieces, trailing = split_tags(s)
            outs = []
            for tags, body in pieces:
                tr = translate(c, body, "en-IN", lang)
                outs.append(((tags + " ") if tags else "") + (tr or ""))
            L["fwd"][key] = (" ".join(outs) + ((" " + trailing) if trailing else "")) if all(o.strip() for o in outs) else None
            CACHE.write_text(json.dumps(db, ensure_ascii=False, indent=1))
        for i in range(len(sents)):
            key = str(i)
            if L["back"].get(key) or not L["fwd"].get(key):
                continue
            body = re.sub(r"\s+", " ", TAG.sub(" ", L["fwd"][key])).strip()
            L["back"][key] = translate(c, body, lang, "en-IN")
            CACHE.write_text(json.dumps(db, ensure_ascii=False, indent=1))
    print(json.dumps(db["calls"]), db["errors"][:3])

if __name__ == "__main__":
    main()
