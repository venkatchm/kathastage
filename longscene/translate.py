"""Translate the English suite-3 monologue into Tamil, Telugu and Kannada with Mayura, sentence by sentence, keeping tags in place.
Also back-translates each translated sentence to English for checking. Caches results so reruns cost nothing."""
import json, os, re, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP))
import app as studio
from stress_prompts import MONOLOGUE

CACHE = HERE / "translations.json"
db = json.loads(CACHE.read_text()) if CACHE.exists() else {"calls": {"translate_attempts": 0, "translate_ok": 0, "translate_errors": 0}, "sentences": [], "langs": {}}

TAG = re.compile(r"</?[a-z]+>|\[[A-Z]+\]")

def sentences(text):
    # split after . ! ? keeping following spaces; tags stay attached to their sentence
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p.strip()]

def client():
    from sarvamai import SarvamAI
    return SarvamAI(api_subscription_key=os.environ["SARVAM"], timeout=90)

def translate(c, text, src, tgt):
    db["calls"]["translate_attempts"] += 1
    try:
        r = c.text.translate(input=text, source_language_code=src, target_language_code=tgt, model="mayura:v1",
                             mode="modern-colloquial", request_options={"max_retries": 0})
        db["calls"]["translate_ok"] += 1
        return r.translated_text
    except Exception as e:
        db["calls"]["translate_errors"] += 1
        print("ERR", tgt, type(e).__name__, str(e)[:200])
        return None

def split_tags(s):
    """Return list of (leading_tags, body) pieces: tags at start stay; inline tags split the sentence."""
    out, pos = [], 0
    pieces = []
    cur_tags = ""
    i = 0
    tokens = re.split(r"(</?[a-z]+>|\[[A-Z]+\])", s)
    # group: tags preceding text attach to that text
    pending = ""
    for t in tokens:
        if not t:
            continue
        if TAG.fullmatch(t):
            pending += t + " "
        else:
            pieces.append((pending.strip(), t.strip()))
            pending = ""
    trailing = pending.strip()
    return pieces, trailing

def main():
    c = client()
    sents = sentences(MONOLOGUE["text"])
    if not db["sentences"]:
        db["sentences"] = sents
    assert db["sentences"] == sents
    for lang in ["ta-IN", "te-IN", "kn-IN"]:
        L = db["langs"].setdefault(lang, {"fwd": {}, "back": {}})
        for i, s in enumerate(sents):
            key = str(i)
            if key in L["fwd"] and L["fwd"][key] is not None:
                continue
            pieces, trailing = split_tags(s)
            outs = []
            for tags, body in pieces:
                tr = translate(c, body, "en-IN", lang)
                outs.append((tags + " " if tags else "") + (tr or ""))
            res = " ".join(outs) + ((" " + trailing) if trailing else "")
            L["fwd"][key] = res if all(o.strip() for o in outs) else None
            CACHE.write_text(json.dumps(db, ensure_ascii=False, indent=1))
        for i, s in enumerate(sents):
            key = str(i)
            if key in L["back"] and L["back"][key] is not None:
                continue
            t = L["fwd"].get(key)
            if not t:
                continue
            body = TAG.sub(" ", t)
            body = re.sub(r"\s+", " ", body).strip()
            L["back"][key] = translate(c, body, lang, "en-IN")
            CACHE.write_text(json.dumps(db, ensure_ascii=False, indent=1))
    print(json.dumps(db["calls"]))

if __name__ == "__main__":
    main()
